"""Align a rectangular site's access edge and power side before axis-aligned search."""
import math,copy
from solver import optimize

def move_view(view,fn):
    v=copy.deepcopy(view);s=v['site']
    s['parcel']=[fn(p) for p in s['parcel']]
    for key in ['utility_entries','receptors']:
        for e in s[key]: e['point']=fn(e['point'])
    for e in s['exclusions']:e['polygon']=[fn(p) for p in e['polygon']]
    return v

def frame(view):
    s=view['site'];p=s['parcel']; idx,=s['frontage_edge'];a,b=p[idx],p[(idx+1)%len(p)]
    w=math.dist(a,b)
    if w<=0: raise ValueError('degenerate frontage')
    u=[(j-i)/w for i,j in zip(a,b)];n=[-u[1],u[0]]
    def proj(x,v):return sum((j-i)*d for i,j,d in zip(a,x,v))
    if sum(proj(x,n) for x in p)<0:n=[-y for y in n]
    feed=next(e['point'] for e in s['utility_entries'] if e['kind']=='power')
    if abs(proj(feed,u)-w/2)<1e-6:raise ValueError('ambiguous power side')
    if proj(feed,u)<w/2:a=b;u=[-y for y in u]
    def forward(x):return [round(proj(x,v),8) for v in [u,n]]
    def back(x):return [round(a[i]+u[i]*x[0]+n[i]*x[1],8) for i in range(2)]
    canon=move_view(view,forward);corners=canon['site']['parcel'];h=max(y for x,y in corners)
    if h<=0 or {tuple(x) for x in corners}!={(0,0),(round(w,8),0),(0,h),(round(w,8),h)}:raise ValueError('nonrectangular parcel')
    return canon,back

def world(spec,fn):
    data=copy.deepcopy(spec['data']);buildings=[]
    for name,kind,stage,x,y,w,h,z,n in spec['blocks']:
        group,k1,k2,k3,k4=spec['fields'];props={k1:name,k2:kind,k3:stage}
        if n:props[k4]=float(w*h*n)
        poly=[fn(t) for t in [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]]
        buildings.append(dict(name=name,polygon=poly,base=0 if z else -.3,top=z,levels=[i*z/n for i in range(n)],psets={group:props}))
    for route in data['networks']:route['geom']=[fn(q) for q in route['geom']]
    g,k=spec['site_prop'];return {'site':{'psets':{g:{k:data}}},'buildings':buildings}

def solve(spec,view,rules,first=False):
    v,back=frame(view); stats={};ans=optimize(spec,v,rules,first,stats)
    return (world(ans,back) if ans else None), stats
