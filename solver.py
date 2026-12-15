"""Parametric rectangular campus search in an access-aligned frame.
Single trunk with branch, screened mechanical yard and staged service. Inputs are
project geometry and policy extracted at runtime; no saved layouts or labels.
"""
import math,copy
from shapely.geometry import box,Polygon,LineString,Point
from shapely.ops import unary_union,nearest_points

def optimize(draft,view,rules,first=False,stats=None):
    site=view['site']; q=rules;area=Polygon(site['parcel']); xmin,ymin,xmax,ymax=area.bounds
    power=Point(next(u['point'] for u in site['utility_entries'] if u['kind']=='power')); s=q['setback'];radius=q['road_width']/2;reach=q['access'];sep=q['separation']
    blocked=unary_union([Polygon(e['polygon']).buffer(e['buffer_m']) for e in site['exclusions']]);yard=area.buffer(-s)
    receptors=[Point(p['point']) for p in site['receptors']]
    program={(p['type'],p['phase']):p for p in view['program']};catalog={}
    for ident,typ,phase,*_ in draft['blocks']:catalog[ident]=program[typ,phase]
    if len(catalog)!=len(program):raise ValueError('ambiguous program roles')
    def by(t):return next(k for k,v in catalog.items() if v['type']==t)
    bus,hot,cool,basin,screen=map(by,[q['bus'],q['hazard'],q['plant'],q['basin'],q['screen']]);loads=sorted((i for i,r in catalog.items() if r['type'] in q['loads']),key=lambda i:catalog[i]['phase'])
    def dims(key,ratio):
        a=catalog[key]['min_area_m2'];ratio=min(ratio,catalog[key].get('aspect_max',ratio));w=math.ceil(math.sqrt(a*ratio));return w,math.ceil(a/w)
    def rect(x,y,w,d):return box(x,y,x+w,y+d)
    def fits(bodies,street):
        for k,r in bodies.items():
            if not (area if k in (screen,basin) else yard).covers(r) or r.intersects(blocked) or r.distance(street)<=radius:return False
            if k not in (screen,basin) and r.distance(street)>reach:return False
            if any(r.intersects(v) for j,v in bodies.items() if j!=k):return False
            if k not in (screen,basin,hot) and hot in bodies and r.distance(bodies[hot])<sep:return False
        return True
    def screened(b):
        for p in receptors:
            noise=0
            for k,r in b.items():
                if 'sound_power_db' not in catalog[k]:continue
                path=LineString([p,r.centroid]);shield=path.intersects(b[screen]);
                if k==hot and not shield:return False
                amp=catalog[k]['sound_power_db']-20*math.log10(path.length)-11-(q['loss'] if shield else 0)
                noise+=10**(amp/10)
            if 10*math.log10(noise)>q['max_noise']:return False
        return True
    # Search through-going straight access spines, ranking by clearance.
    xs=[]
    for x in range(int(xmin+s),int(xmax-s)):
        lane=LineString([(x,ymin),(x,ymax)])
        if lane.distance(blocked)>radius:xs.append((lane.distance(blocked),x))
    best=float('inf');result=None;attempts=0;feasible=0
    for _,x in sorted(xs,reverse=True)[:4]:
        for y in range(int(ymax-s-reach),int(ymin+(ymax-ymin)*.60),-2):
            ew=xmax-s;street=LineString([(x,ymin),(x,y),(ew,y)])
            if street.distance(blocked)<=radius:continue
            for gap in [reach-1, reach-3, reach*.67]:
                for factor in [1,1.45,.8,1.8]:
                    attempts+=1
                    w,h=dims(hot,factor);b={hot:rect(ew-w,y+gap,w,h)}
                    u,v=dims(cool,1.3);b[cool]=rect(ew-w-sep-u-1,y+gap,u,v)
                    # Substation: extend toward the entrance to minimize feeder spans.
                    left=x+radius+4;right=ew-w-2
                    if right<=left:continue
                    depth=math.ceil(catalog[bus]['min_area_m2']/(right-left))
                    b[bus]=rect(left,y-gap-depth,right-left,depth)
                    if not fits(b,street):continue
                    # Put a tall barrier in the service strip between the noise sources and the branch.
                    start=x-reach+2;end=ew;depth=max(math.ceil(catalog[screen]['min_area_m2']/(end-start)),4)
                    b[screen]=rect(start,y+gap-depth-1,end-start,depth)
                    if not fits(b,street):continue
                    for idx,k in enumerate(loads):
                        w,h=dims(k,1.8);side=x-(radius+3 if idx==0 else reach-1)-w
                        options=range(int(ymax-s-h),int(ymin+s)-1,-1) if idx==0 else range(int(ymin+s),int(ymax-s-h)+1)
                        for yy in options:
                            if (idx==0 and yy+h>y/2) or (idx>0 and yy<y/2):continue
                            r=rect(side,yy,w,h)
                            if not r.intersects(blocked) and all(not r.intersects(other) for other in b.values()) and yard.covers(r):b[k]=r;break
                    if len(b)!=len(catalog)-1 or not fits(b,street) or not screened(b):continue
                    impervious=sum(r.area for k,r in b.items() if k!=screen)+q['road_width']*street.length
                    side=math.ceil(math.sqrt(max(catalog[basin]['min_area_m2'],q['retention']*impervious*1.15)))
                    b[basin]=rect(xmin+s/2,ymin+s/2,side,side)
                    if not fits(b,street):continue
                    routes=[];edges=[];mv1=0;mv=0
                    for source,sink,kind,phase in [('Utility',bus,'utility_feed',1)]+[(bus,k,'power_feed',catalog[k]['phase']) for k in loads]:
                        a,c=nearest_points(b.get(source,power),b[sink]);line=LineString([a,c]);key='feed'+str(len(routes));mv+=line.length
                        if phase==1:mv1+=line.length
                        routes.append(dict(id=key,type='mv_power',phase=phase,geom=[list(a.coords[0]),list(c.coords[0])]))
                        edges.append(dict(u=source,v=sink,via=key,type=kind))
                    if any(LineString(route['geom']).crosses(poly) for route in routes for key,poly in b.items() if catalog[key]['phase']!=route['phase']):continue
                    roadcost=view['objective']['weights']['road_length']*street.length
                    if roadcost+mv1>q['phase1_cap'] or roadcost+mv>q['full_cap']:continue
                    feasible+=1
                    if roadcost+mv>=best:continue
                    best=roadcost+mv;result=copy.deepcopy(draft);rows=[]
                    for k,p in catalog.items():
                        x0,y0,x1,y1=b[k].bounds;n=math.ceil(p.get('min_gfa_m2',0)/b[k].area);height=0 if k==basin else q['height_max'] if k==screen else (4*n if n else 5)
                        rows.append([k,p['type'],p['phase'],x0,y0,x1-x0,y1-y0,height,n])
                    routes.append(dict(id='main',type='road',width_m=q['road_width'],phase=1,geom=[list(t) for t in street.coords]));result.update(blocks=rows,data=dict(networks=routes,graph=dict(nodes=list(b)+['Utility'],edges=edges)))
                    if first:
                        if stats is not None: stats.update(attempts=attempts,passes=feasible,cost=best)
                        return result
    if stats is not None: stats.update(attempts=attempts,passes=feasible,cost=best if result else None)
    return result
