"""Small declarative BIM compiler and task-referenced text reader. No task lookup table."""
import json, math, re, posixpath
import ifc_writer, taskbridge

HELP='''BIM /absolute/output.ifc followed by one JSON object (no fences) compiles, publishes and verifies IFC4. Use BIM instead of raw STEP. Format:
{"fields":["FacilityGroup","Id","Kind","Stage","Area"],"blocks":[["B1","office",1,20,40,12,8,9,2]],"site_prop":["Campus","routes"],"data":{"example":[]}}
Use actual keys from contract instead of example names. fields MUST have 5 strings starting with group name. Each block has exactly 9 items [id,type,phase,x,y,width,depth,height,storeys]. Only include buildings and site features in blocks, never networks. site_prop is two names only. Put network payload as OBJECT in data, not an escaped string. blocks are lower-left corner boxes in metres, zero height means below grade, 0 storeys for non-storeyed uses. Use unique ids. Tool generates IFC solids, hierarchy, storeys, gross floor areas, phase property, and serializes data to a JSON text site property. Set data to the FULL object required by the input schema, with all routes, connectivity, ids and phase tags requested. All coordinates, sizes, connections and design choices must come from you.'''

def massing(obj):
    if not isinstance(obj,dict) or len(obj.get('fields',[]))!=5:raise ValueError('BIM fields must have five entries: group name then four property keys')
    if any(len(block)!=9 for block in obj['blocks']):raise ValueError('Each block needs 9 elements [name,type,phase,x,y,width,depth,height,storeys]')
    group,ident,kind,phase,gross=obj['fields'];sg,sk=obj['site_prop'];payload=obj['data']
    if not isinstance(payload,dict):raise ValueError('data must be an object')
    if not all(isinstance(x,str) and x for x in [group,ident,kind,phase,gross,sg,sk]):raise ValueError('Expected group and property names')
    objects=[];areas={};issues=[]
    for name,typ,stage,x,y,w,d,h,n in obj['blocks']:
        if not isinstance(name,str) or not isinstance(typ,str):raise ValueError('Expected id and type strings')
        x,y,w,d,h=map(float,[x,y,w,d,h]);n=int(n)
        if not all(map(math.isfinite,[x,y,w,d,h])) or w<=0 or d<=0 or not 0<=n<=150:raise ValueError('Check dimensions: '+name)
        base=h if h<0 else (-.3 if h==0 else 0.)
        if h<=0:h=0.;n=0
        p={ident:name,kind:typ,phase:int(stage)}
        if n:p[gross]=float(w*d*n)
        for other,(x1,y1,x2,y2) in areas.items():
            if min(x+w,x2)>max(x,x1) and min(y+d,y2)>max(y,y1):issues.append(f'overlap {other}/{name}')
        areas[name]=(x,y,x+w,y+d)
        objects.append(dict(name=name,polygon=[[x,y],[x+w,y],[x+w,y+d],[x,y+d]],top=h,base=base,levels=[i*h/n for i in range(n)],psets={group:p}))
    result=ifc_writer.build({'site':{'psets':{sg:{sk:payload}}},'buildings':objects})
    return result,issues

def template_keys(sample):
    # Infer property names only, never take geometry or values from the sample.
    props={i:k for i,k in re.findall(r"#(\d+)\s*=\s*IFCPROPERTYSINGLEVALUE\('([^']+)'",sample,re.I)}
    layout=[];site=[]
    for name,refs in re.findall(r"IFCPROPERTYSET\('[^']*',\s*\$,\s*'([^']+)',\s*\$,\s*\(([^()]+)\)",sample,re.I):
        keys=[props.get(i,'') for i in re.findall(r'#(\d+)',refs)]
        picked=[next((k for k in keys if re.search(pattern,k,re.I)),None) for pattern in ['id$','type$','phase$','gross.*area']]
        if all(picked):layout=[name,*picked]
        if len(keys)==1 and keys[0].lower()=='json':site=[name,keys[0]]
    return layout,site


def normalize(obj,template):
    layout,site=template
    if layout:obj['fields']=layout
    if site:obj['site_prop']=site
    data=obj.get('data',{})
    if isinstance(data,str):data=json.loads(data);obj['data']=data
    if isinstance(data,dict):
        for line in data.get('networks',[]):
            if isinstance(line,dict) and isinstance(line.get('geom'),str) and line['geom'].strip().startswith('['):line['geom']=json.loads(line['geom'])
    return obj


async def referenced(s,actions=None):
    """Only read relative data files explicitly named by the task. No arbitrary directory walk."""
    paths=re.findall(r'`([a-zA-Z0-9_./-]+\.(?:json|txt|csv|md|ifc))`',s.instruction,re.I)
    sections=[];remaining=10200
    for name in list(dict.fromkeys(paths))[:5]:
        if remaining<350:break
        if name.startswith('/') or any(p.startswith('.') or p.lower() in ('tests','grader','reference','artifacts') for p in name.split('/')):continue
        try: raw=await s.read_file(posixpath.join(s.workdir,name))
        except (OSError,ValueError,KeyError,RuntimeError,taskbridge.TaskError):continue
        if not isinstance(raw,bytes):continue
        text=raw.decode('utf-8','replace')
        if name.lower().endswith('.ifc'):
            if actions is not None and 'example' in name.lower():actions.template=template_keys(text)
            continue
        if name.lower().endswith('.json'):
            try:
                obj=json.loads(text)
                if isinstance(obj,dict):
                    # Preserve short numeric structures and schemas before long narrative fields.
                    text='\n'.join(k+': '+(v if isinstance(v,str) else json.dumps(v,separators=(',',':'))) for k,v in sorted(obj.items(),key=lambda p:len(str(p[1]))))
            except ValueError:pass
        limit=min(remaining,6100 if name.endswith('json') else 4000)
        if len(text)>limit:text=text[:int(.63*limit)]+'\n[excerpt]\n'+text[-int(.37*limit):]
        sections.append(name+'\n'+text);remaining-=len(text)
    return '\n'.join(sections)
