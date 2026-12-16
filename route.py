"""Offline underfloor network hypothesis. No task identifiers, grader or external calls.
Input: a reconciled local bill of materials, rack spans, equipment points and service elevations.
Tall column shadows below finished floor are NOT assumed. Preliminary, not a field design.
"""
from pathlib import Path
import json,math,itertools,sys
from collections import defaultdict
from shapely.geometry import LineString,Point
from shapely.ops import unary_union

def box(seg):
    x,y=seg['a'];u,v=seg['b'];z=seg['z'];w,h=seg['size'];dx=w/2 if x==u else 0;dy=w/2 if y==v else 0
    return [min(x,u)-dx,min(y,v)-dy,z-h/2,max(x,u)+dx,max(y,v)+dy,z+h/2]

def clearance(a,b):return max(max(b[i]-a[i+3],a[i]-b[i+3]) for i in range(3))

def apply(summary,readings,reach,separation,coverage):
    width,height=summary['room_mm'];sections=summary['sections_mm'];lo,hi=summary['vertical_bands_mm']['underfloor'];gap=separation
    tray,water,power=[sections[k][1] for k in ('tray','water','power')];space=hi-lo;spare=space-tray-power-gap
    if space<tray+water+power:raise ValueError('Insufficient room for non-overlapping tiers')
    # Place service tiers at opposite extremes, middle water tier in the remaining space.
    inset=min(20,max(0,spare/2));tiers={'tray':hi-inset-tray/2,'power':lo+inset+power/2,'water':(hi-tray+lo+power)/2}
    oh_low,oh_high=summary['vertical_bands_mm']['overhead']
    if oh_high-oh_low>water+40:tiers['water']=oh_low+water/2+20
    rows=summary['rows'];cool=[s['mm'] for s in readings['plans']['cooling']['symbols'] if s['symbol']=='perimeter_cooling'];runs=[];diagnostics={}
    for svc,z in tiers.items():
        required=[]
        # Each demand is (y, minimum eastward reach). Cover the >=80% row run; include a tolerance allowance.
        for row in rows:
            l=row['spans'][0][0];r=row['spans'][-1][-1];east=l+min(1,coverage+.05)*(r-l)
            if svc=='water':east=max(east,max(row['cooling_x'])+100)
            required.append((row['center_mm'],math.ceil(east)))
        if svc=='water':required.extend((round(y/150)*150,x) for x,y in cool)
        required.sort();ex,ey=summary['entry_mm']['cooling' if svc=='water' else 'power'];trunk=900
        # Enumerate consecutive interval partitions. One trunk serves every selected horizontal run.
        def groups(start,chosen):
            if start==len(required):yield chosen;return
            for j in range(start,len(required)):
                y1,y2=required[start][0],required[j][0]
                if y2-y1>2*(reach-100):break
                ymin=max(y2-reach+100,sections[svc][0]/2);ymax=min(y1+reach-100,height-sections[svc][0]/2)
                if ymin<=ymax:
                    east=max(x for y,x in required[start:j+1]);yy=max(ymin,min(ymax,ey))
                    if z>0:
                        obstacles=[(cy,300) for cx,cy in summary['columns_mm'] if cx<=east+300]
                        if svc=='water':obstacles.extend((unit['mm'][1],510) for unit in readings['plans']['power']['symbols'] if unit['symbol']=='power_unit' and unit['mm'][0]<east+500)
                        offsets=[yy,ymin,ymax]+[cy+sgn*(clear+sections[svc][0]/2+60) for cy,clear in obstacles for sgn in (-1,1)]
                        allowed=[yp for yp in offsets if ymin<=yp<=ymax and all(abs(yp-cy)>=clear+sections[svc][0]/2+50 for cy,clear in obstacles)]
                        if not allowed:continue
                        yy=min(allowed,key=lambda p:abs(p-ey))
                    yield from groups(j+1,chosen+[(yy,east)])
        def route(group):
            ys=sorted({ey,*[p[0] for p in group]});segs=[([ex,ey],[trunk,ey])]+[([trunk,a],[trunk,b]) for a,b in zip(ys,ys[1:])];
            for y in sorted(set(y for y,_ in group)):segs.append(([trunk,y],[max(x for yy,x in group if yy==y),y]))
            return segs
        combos=list(itertools.islice(groups(0,[]),5000));opts=[route(g) for g in combos];opts=[s for s in opts if min(math.dist(a,b) for a,b in s)>0];path=min(opts,key=lambda s:sum(math.dist(a,b) for a,b in s));edges=[]
        for a,b in path:
            # Preserve the design centerline graph in the report while terminating solid ends at the side of the header.
            item=dict(service=svc,z=z,a=a,b=b,size=sections[svc]);bounds=box(item)
            if a[1]==b[1]:
                if a[0]==trunk:bounds[0]+=sections[svc][0]/2
                if b[0]==trunk:bounds[3]-=sections[svc][0]/2
            item['box']=bounds;runs.append(item);edges.append(LineString([a,b]))
        graph=defaultdict(set)
        for a,b in path:graph[tuple(a)].add(tuple(b));graph[tuple(b)].add(tuple(a))
        seen=set();todo=[(ex,ey)]
        while todo:
            k=todo.pop()
            if k not in seen:seen.add(k);todo.extend(graph[k]-seen)
        assert len(seen)==len(graph)
        fractions=[]
        for row in rows:
            l=row['spans'][0][0];r=row['spans'][-1][-1];xintervals=[LineString([(max(l,a[0]),0),(min(r,b[0]),0)]) for a,b in path if a[1]==b[1] and abs(a[1]-row['center_mm'])<=reach and max(l,a[0])<min(r,b[0])];fractions.append(unary_union(xintervals).length/(r-l))
        diagnostics[svc]=dict(length_m=round(sum(e.length for e in edges)/1000,4),min_coverage=min(fractions),segments=len(edges),connected=True,partitions=len(opts))
        if svc=='water':
            points=cool+[[x,row['center_mm']] for row in rows for x in row['cooling_x']];diagnostics[svc]['max_cooler_distance_mm']=round(max(unary_union(edges).distance(Point(q)) for q in points),2)
    pairs=[(a,b,clearance(a['box'],b['box'])) for a,b in itertools.combinations(runs,2) if a['service']!=b['service']];separation=min(dist for a,b,dist in pairs if {a['service'],b['service']}=={'power','tray'})
    report=dict(tiers=tiers,services=diagnostics,tray_power_clearance_mm=separation,required_mm=gap,underfloor_band_mm=space,minimum_colocated_stack_mm=tray+power+gap,overhead_band_mm=round(summary['vertical_bands_mm']['overhead'][1]-summary['vertical_bands_mm']['overhead'][0],1),clashes_between_services=sum(dist< -2 for a,b,dist in pairs),clearance_ok=separation>=gap,inside_permitted_bands=all((lo<=s['box'][2] and s['box'][5]<=hi) or (oh_low<=s['box'][2] and s['box'][5]<=oh_high) for s in runs),same_service_penetrations=sum(clearance(a['box'],b['box'])< -2 for a,b in itertools.combinations(runs,2) if a['service']==b['service']),total_m=round(sum(v['length_m'] for v in diagnostics.values()),3))
    return runs,report

