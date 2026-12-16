"""Generic screening model: water-cooled ElectricEIR, variable speed counterflow tower, steady weather bins. Project data must be supplied by caller. Approximation, not a certified EnergyPlus implementation."""
import math,json,re
import numpy as np

def idfs(p):
    text=re.sub('!.*','',p.read_text(errors='replace'));objects={}
    for obj in text.split(';'):
        row=[a.strip() for a in obj.split(',')]
        if len(row)>2:objects[row[0].lower(),row[1].lower()]=row[2:]
    return objects

def clip(x,a,b):return max(a,min(x,b))
def machine(p,load,cws,n):
    def bi(c):
        x=clip((p['chw_f']-32)/1.8,c[6],c[7]);y=clip((cws-32)/1.8,c[8],c[9]);return c[0]+c[1]*x+c[2]*x*x+c[3]*y+c[4]*y*y+c[5]*x*y
    a,b,c=p['curves'];cap=n*p['cap_kw']*bi(a);duty=load*3.516852842;plr=duty/cap;low,high,opt,unload=p['plr'];cycling=min(1,plr/low);frac=max(unload,plr);z=clip(frac,c[3],c[4]);kw=cap/p['cop']*bi(b)*(c[0]+c[1]*z+c[2]*z*z)*cycling
    q=(max(frac*cap*cycling,duty)+kw*p['motor_loss'])*3412.141633
    return cap/3.516852842,kw,q,plr

def approach(c,wb,rng,ratio):
    t=clip((wb-32)/1.8,c[0],c[1]);r=rng/1.8
    return 1.8*sum(a*t**(i%3)*r**((i//3)%3)*ratio**(i//9) for i,a in enumerate(c[9:]))

def thermal(p,model,cells,flow,wb,yp):
    wr=flow/(model['nom']*cells);lo=wb;hi=wb+yp[5]*1.8
    def residual(t):
        _,_,heat,_=machine(p,p['design_tons'],t,p['machines']);return t-wb-approach(yp,wb,heat/(500*flow),wr)
    if residual(lo)>0 or residual(hi)<0:raise ValueError('No bracket')
    for _ in range(30):
        t=(lo+hi)/2
        if residual(t)>0:hi=t
        else:lo=t
    t=(lo+hi)/2;tons,kw,heat,plr=machine(p,p['design_tons'],t,p['machines']);rng=heat/(500*flow)
    ok=(p['minF']<=t<=p['maxF'] and tons>=p['design_tons'] and plr<=p['plr'][1] and yp[2]<=rng/1.8<=yp[3] and yp[4]<=(t-wb)/1.8<=yp[5] and yp[6]<=wr<=yp[7] and wr<=yp[8])
    return dict(cws=t,cwr=t+rng,range=rng,ratio=wr,cap_tons=tons,kW=kw,heat=heat,ok=ok,residual=abs(residual(t)))

def sat(t,p):
    k=t+273.15
    ps=np.exp(-5800.2206/k+1.3914993-.048640239*k+4.1764768e-5*k**2-1.4452093e-8*k**3+6.5459673*np.log(k))
    return .62198*ps/(p-ps)

def water_use(dry,wet,P,m,active,air,heat,drift_frac,design,cycles):
    d=(dry-32)/1.8;w=(wet-32)/1.8;ws=sat(w,P)
    wi=np.maximum(.00001,((2501-2.381*w)*ws-(d-w))/(2501+1.805*d-4.186*w));density=P/(287.*(d+273.15)*(1+1.6077687*wi))
    mass=air*m['cfm']*.00047194745*active*density
    h=lambda t:1004.84*t+sat(t,P)*(2500940+1858.95*t)
    hout=h(w)+heat/3.412141633/mass
    # Invert saturated enthalpy using dense interpolation over the operating range.
    grid=np.linspace(-25.,85.,11001);hg=h(grid);t=np.interp(hout,hg,grid,left=np.nan,right=np.nan);wo=sat(t,P)
    avg=np.maximum(4,(d+t)/2);rho=1000*(1-(avg+288.9414)/(508929.2*(avg+68.12963))*(avg-3.9863)**2)
    evap=np.maximum(0,mass*(wo/(1+wo)-wi/(1+wi))/rho*15850.32314)
    drift=design*active*drift_frac*air;blow=np.maximum(0,evap/np.maximum(cycles-1,1)-drift)
    return evap,drift,blow,evap+drift+blow

def scenarios(p,m,yp,bins,plant,wx,configs,drift):
    # Columns represent weather bins, plus a final nonannual peak water state.
    hours=np.array([r['hours'] for r in bins]+[0]);wet=np.array([r['wet_F'] for r in bins]+[wx['design_wb_f']]);dry=np.array([r['dry_F'] for r in bins]+[p['curve'][-1][0]]);load=np.array([r[plant+'_tons'] for r in bins]+[p['design_tons']]);n=p['machines']
    col=lambda k:np.array([r[k] for r in configs],float)[:,None]
    cells=col('cells');flow=col('flow_gpm');setpt=np.maximum(col('floor_F'),wet+col('offset_F'));w=np.clip((wet-32)/1.8,*yp[:2]);x=(p['chw_f']-32)/1.8
    def bi(c,y):
        a=clip(x,c[6],c[7]);b=np.clip(y,c[8],c[9]);return c[0]+c[1]*a+c[2]*a*a+c[3]*b+c[4]*b*b+c[5]*a*b
    a,b,c=p['curves'];low,hi,_,unload=p['plr'];demand=load*3.516852842
    def evaluate(t,held=0):
        y=(t-32)/1.8;single=p['cap_kw']*bi(a,y);on=np.maximum(held,np.clip(np.ceil(demand/single),1,n));cap=on*single;plr=demand/cap;frac=np.maximum(unload,plr);z=np.clip(frac,c[3],c[4]);cycling=np.minimum(1,plr/low)
        kw=cap/p['cop']*bi(b,y)*(c[0]+c[1]*z+c[2]*z*z)*cycling;heat=(np.maximum(frac*cap*cycling,demand)+kw*p['motor_loss'])*3412.141633
        water=flow*on/n;active=np.clip(np.floor(water/max(m['min'],yp[6]*m['nom'])+1e-9),1,cells);wr=water/active/m['nom'];rng=heat/500/water
        return on,active,wr,rng,heat,kw,plr,water
    # YorkCalc is quadratic in each of range, wet bulb and liquid/gas ratio.
    coeff=np.array(yp[9:]).reshape(3,3,3);poly=[[v[0]+w*(v[1]+w*v[2]) for v in group] for group in coeff]
    def app(r,lg):
        t=r/1.8;g=[z[0]+t*(z[1]+t*z[2]) for z in poly];return 1.8*(g[0]+lg*(g[1]+lg*g[2]))
    t=setpt.copy()
    for _ in range(24):
        on,ac,wr,rng,heat,ch,plr,water=evaluate(t);new=np.maximum(setpt,wet+app(rng,wr))
        if np.max(abs(new-t))<1e-6:break
        t=new
    on,ac,wr,rng,heat,ch,plr,water=evaluate(t);res=abs(t-np.maximum(setpt,wet+app(rng,wr)))
    # A discontinuity in staging can cause a period-two temperature cycle.
    # If the lower stage cannot carry load at its own full-fan solution, retain the next stage.
    switching=res>1e-4
    if switching.any():
        next_on=evaluate(np.maximum(setpt,wet+app(rng,wr)))[0]
        held=np.where(switching,np.maximum(on,next_on),0)
        for _ in range(16):
            on,ac,wr,rng,heat,ch,plr,water=evaluate(t,held);new=np.maximum(setpt,wet+app(rng,wr))
            if np.max(abs(new-t))<1e-6:break
            t=new
        on,ac,wr,rng,heat,ch,plr,water=evaluate(t,held);res=abs(t-np.maximum(setpt,wet+app(rng,wr)))
    def potential(afr):
        # Range at fixed inlet temperature, clamped to the correlation's range limits.
        l=np.full_like(t,yp[2]*1.8);h=np.full_like(t,yp[3]*1.8)
        for _ in range(23):
            mid=(l+h)/2;too_high=mid+app(mid,wr/afr)>t+rng-wet;h=np.where(too_high,mid,h);l=np.where(too_high,l,mid)
        return (l+h)/2
    full=potential(1);mini=potential(m['min_air']);free=full*m['free_air'];spinning=rng>free;cycle=(rng<mini)&spinning
    l=np.full_like(t,m['min_air']);h=np.ones_like(t)
    for _ in range(24):
        mid=(l+h)/2;warm=wet+app(rng,wr/mid)>t;h=np.where(warm,h,mid);l=np.where(warm,mid,l)
    speed=(l+h)/2;duty=np.where(spinning,np.where(cycle,np.clip((rng-free)/np.maximum(mini-free,1e-9),0,1),1),0)
    speed=np.where(cycle,m['min_air'],speed);air=speed*duty+(1-duty)*m['free_air'];fan=ac*m['kw']*duty*speed**3
    pm=p['pump'];per=flow/n;head=pm['static_ft']+(pm['pipe_ft']+pm['condenser_ft'])*(per/pm['ref_gpm'])**2;pump=per*head/3960/pm['hydraulic_eff']*.7457/pm['motor_eff']*on;power=fan+pump+ch
    evap,loss,blow,make=water_use(dry,wet,wx['pressure_pa'],m,ac,air,heat,drift,flow/cells,col('cycles'))
    tbl=dict(ChillersOn=on,CellsOn=ac,CWFlow_gpm=water,AirFlowRatio=air,FanPLR=duty,Range_F=rng,CWS_F=t,CWR_F=t+rng,ChillerkW=ch,FankW=fan,PumpkW=pump,TotalkW=power,Makeup_gpm=make)
    valid=(wr>=yp[6]-1e-7)&(wr<=yp[7]+1e-7)&(water/ac>=m['min']-1e-7)&(water/ac<=m['max']+1e-7)&(rng>=yp[2]*1.8)&(rng<=yp[3]*1.8)&(t-wet>=yp[4]*1.8)&(t-wet<=yp[5]*1.8)&(wr/air<=yp[8]+1e-6)&(t<=p['maxF'])&(t>=p['minF'])&(plr<=1+1e-6)&(res<1e-4)&np.isfinite(make)
    for i,row in enumerate(configs):
        row['staging_holds']=int(switching[i,:-1].sum());row['hold_hours']=float(switching[i]@hours)
        row['invalid_bins']=int(np.sum(~valid[i,:-1]));row['peak_state_ok']=bool(valid[i,-1]);row['max_residual_F']=float(res[i].max());row['annual_kwh']=float(power[i]@hours);row['peak_kw']=float(power[i,:-1].max());row['makeup_kgal']=float(make[i]@hours*.06);row['blowdown_kgal']=float(blow[i]@hours*.06);row['peak_day_gal']=float(make[i,-1]*1440);row['discharge_gal_day']=float(blow[i,-1]*1440)
        row['mcc_margin_kw']=p['spare_kw']-row['peak_kw'];row['water_margin_kgal']=p['annual_kgal']-row['makeup_kgal'];row['screen_ok']=bool(valid[i].all() and row['mcc_margin_kw']>=0 and row['water_margin_kgal']>=0 and row['peak_day_gal']<=p['peak_gal_day'] and row['discharge_gal_day']<=p['sewer_gal_day'])
        row.update(annual_evap_kgal=float(evap[i]@hours*.06),annual_drift_kgal=float(loss[i]@hours*.06),annual_ch_kwh=float(ch[i]@hours),annual_fan_kwh=float(fan[i]@hours),annual_pump_kwh=float(pump[i]@hours))
    return tbl
