"""Project-neutral engineering kernels. Every scalar signature includes units; no expressions or paths executed."""
import math,json,re,itertools,thermal
# Canonical dimensions: length, mass, time, temperature, currency. Absolute temperatures are not differences.
UNITS={'1':('ratio',1),'%':('ratio',.01),'m':('L',1),'mm':('L',.001),'ft':('L',.3048),'in':('L',.0254),'m2':('area',1),'ft2':('area',.09290304),'mph':('speed',.44704),'m/s':('speed',1),'ksi':('pressure',6894757.293168),'Pa':('pressure',1),'psf':('pressure',47.88025898),'kg/s':('flow',1),'J/kg/K':('cp',1),'kJ/kg/K':('cp',1000),'dK':('delta',1),'dF':('delta',5/9),'W':('power',1),'kW':('power',1000),'MW':('power',1e6),'kWh':('energy',1),'h':('time',1),'USD':('money',1),'yr':('years',1),'kip/in':('stiffness',1),'lb':('force',1),'kip':('force',1000),'gpm':('volume_rate',1),'m3/s':('volume_rate',15850.323141),'hp':('power',745.699872)}

def positive(*x):
    if any(v<=0 for v in x):raise ValueError('expected positive values')

def heat(mass,cp,delta):
    positive(mass,cp);return {'power':mass*cp*delta}
def pump(flow,head,hydraulic,motor):
    positive(flow,head,hydraulic,motor)
    if max(hydraulic,motor)>1:raise ValueError('efficiency > 1')
    return {'input':flow*head*.7457/(3960*hydraulic*motor)}
def pv(annual,discount,growth,start,end):
    if not (start.is_integer() and end.is_integer() and 0<=start<end<=200 and min(discount,growth)>-1):raise ValueError('end must exceed start; integer years & rates > -1')
    return {'present':annual*sum(((1+growth)/(1+discount))**j for j in range(int(start)+1,int(end)+1))}
def annual_series(annual,discount,growth,first_year,last_year):
    return pv(annual,discount,growth,first_year-1,last_year)

def balance(base,added):return {'remaining':base-added}
def solids(x,y,w,d,u,v,a,b):
    positive(w,d,a,b);dx=max(x-u-a,u-x-w);dy=max(y-v-b,v-y-d)
    return {'clearance':math.hypot(max(0,dx),max(0,dy)),'overlap':max(0,min(x+w,u+a)-max(x,u))*max(0,min(y+d,v+b)-max(y,v))}
def wind(speed,z,site,kzt,kd):
    positive(speed,z,kzt,kd)
    if abs(site)>60000:raise ValueError('implausible elevation')
    ke=math.exp(-.0000362*site);kz=2.01*(max(15,z)/900)**(2/9.5)
    return {'pressure':.00256*kz*kzt*kd*ke*speed**2,'ke':ke,'kz':kz}
def cantilever(width,thick,height,E,G):
    positive(width,thick,height,E,G);return {'k':1/(height**3/(3*E*thick*width**3/12)+1.2*height/(G*thick*width))}
def patch(pressure,coefficient,width,bottom,top,support):
    positive(width,top-bottom,support);load=pressure*coefficient*width*(top-bottom);roof=load*(bottom+top)/(2*support)
    return {'roof':roof,'base':load-roof}
# Argument order is preserved by Python dictionaries.
OPS={
 'water_rise':(thermal.capacity_water,dict(heat='W',flow='gpm'),dict(rise='dK')),
 'variable_head':(thermal.variable_head,dict(flow='gpm',reference='gpm',static='ft',friction='ft'),dict(head='ft')),
 'makeup':(thermal.makeup,dict(evap='gpm',drift='gpm',cycles='1'),dict(blowdown='gpm',makeup='gpm')),
 'heat':(heat,dict(mass='kg/s',cp='J/kg/K',delta='dK'),dict(power='W')),
 'pump_water':(pump,dict(flow='gpm',head='ft',hydraulic='1',motor='1'),dict(input='kW')),
 'escalating_pv':(annual_series,dict(annual='USD',discount='1',growth='1',first_year='yr',last_year='yr'),dict(present='USD')),
 'remaining_power':(balance,dict(base='kW',added='kW'),dict(remaining='kW')),
 'rectangle_gap':(solids,{k:'ft' for k in 'xywduvab'},dict(clearance='ft',overlap='ft2')),
 'wind_C':(wind,dict(speed='mph',z='ft',site='ft',kzt='1',kd='1'),dict(pressure='psf',ke='1',kz='1')),
 'pier':(cantilever,dict(width='in',thick='in',height='in',E='ksi',G='ksi'),dict(k='kip/in')),
 'patch':(patch,dict(pressure='psf',coefficient='1',width='ft',bottom='ft',top='ft',support='ft'),dict(roof='lb',base='lb'))}

def syntax():
    rows=[k+' args '+json.dumps({v:['NUMBER',u] for v,u in args.items()},separators=(',',':'))+' returns '+str(outputs) for k,(_,args,outputs) in OPS.items()]
    return '''Return ONLY a JSON array. No commands or explanations. Each step={"id":"s","op":"operation_name","args":{"argument":[number,"unit"]},"source":"document and clause"}. Every literal must include its ORIGINAL units. Replace NUMBER with numeric literals. The compiler handles conversions. Allowed units: '''+', '.join(UNITS)+'''. Temperature changes dF or dK; percent uses %. Never manually convert. Never invent operations. A link is a STRING instead of a pair: e.g. if a pump_water step id is p then use "added":"@p.input" in remaining_power. Use the actual returned field name. Annual series uses inclusive first_year to last_year, payments in base dollars. wind_C uses Exposure C only, Ke based on benchmark. rectangle_gap uses lower-left corners and widths/depths. The printed signatures show target units; pass original compatible units.\n'''+'\n'.join(rows)

def parse_plan(raw):
    # Ignore a redundant action marker and prose AFTER the first complete JSON value. Never run text.
    raw=raw.strip().removeprefix('CALC').strip()
    if '```' in raw:
        blocks=re.findall(r'```(?:json)?\s*(.*?)\s*```',raw,re.S|re.I)
        if len(blocks)!=1 or raw.count('```')!=2:raise ValueError('ambiguous calculation blocks')
        raw=blocks[0].strip()
    obj=json.loads(raw)
    return obj.get('plan') if isinstance(obj,dict) else obj

def convert(x,unit):
    if not isinstance(x,(tuple,list)) or len(x)!=2 or isinstance(x[0],bool) or not isinstance(x[0],(int,float)) or not isinstance(x[1],str):raise ValueError('expected [number,unit]')
    v,u=x
    if unit=='1' and u in ('','dimensionless','unitless'):u='1'
    if u not in UNITS or UNITS[u][0]!=UNITS[unit][0]:raise ValueError('bad unit: expected '+unit+' or compatible')
    z=float(v)*UNITS[u][1]/UNITS[unit][1]
    if not math.isfinite(z) or abs(z)>1e16:raise ValueError('nonfinite or excessive input')
    return z

def compile_plan(steps):
    if not isinstance(steps,list) or not 1<=len(steps)<=48:raise ValueError('expected 1–48 steps')
    out={};by_id={};deps={};normalized={}
    for row in steps:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,31}',row['id']):raise ValueError('invalid step id')
        k=row['id'];op=row['op'];src=row.get('source')
        if not isinstance(src,str) or not src.strip() or len(src)>500:raise ValueError('missing or overlong source')
        if k in by_id or op not in OPS or set(row['args'])!=set(OPS[op][1]):raise ValueError('duplicate id, unknown op or wrong args: '+k)
        by_id[k]=row;deps[k]={v[1:].split('.')[0] for v in row['args'].values() if isinstance(v,str) and v.startswith('@')}
    while len(out)<len(by_id):
        ready=[k for k in by_id if k not in out and deps[k]<=out.keys()]
        if not ready:raise ValueError('unresolved dependency or cycle: solve jointly')
        for k in ready:
            row=by_id[k];fn,inputs,units=OPS[row['op']];args={}
            for arg,u in inputs.items():
                value=row['args'][arg]
                if isinstance(value,str) and value.startswith('@'):
                    before,key=value[1:].split('.',1);value=out[before][key]
                args[arg]=convert(value,u)
            values=fn(**args)
            if not all(math.isfinite(v) for v in values.values()):raise ValueError('invalid numerical output')
            out[k]={a:[v,units[a]] for a,v in values.items()};normalized[k]=args
    return {'inputs':normalized,'outputs':out,'order':list(out)}
