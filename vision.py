"""Research reader for ruled schedules and color-coded floor plans. No hidden inputs or tests."""
from pathlib import Path
from collections import Counter
import csv,math,json,itertools,re,sys
from grid import clusters,parts,ocr
from scipy.ndimage import label,find_objects
from PIL import Image
import numpy as np

def columns(im,xs,ys,i,chars=None):
    a=np.array(im.crop((xs[i]+2,ys[1]+2,xs[i+1]-1,ys[-1]-1)))
    for y in ys[2:-1]:a[y-ys[1]-3:y-ys[1]]=255
    groups=[ocr(Image.fromarray(a),j,6,chars).splitlines() for j in [3,4,5]]
    good=[g for g in groups if len(g)==len(ys)-2]
    if not good:raise ValueError('no aligned column '+str(i))
    return [list(items) for items in zip(*good)]

def classify_bays(line,series):
    t=line.replace(' ','').replace('—','-').replace('–','-')
    t=re.sub(r'(\d+)-+600',r'\1VOID',t);t=re.sub(r'(?<!\d)600','VOID',t);t=re.sub(r'([CN])[12]?(?=-|$)',r'\g<1>1',t)
    seq=[]
    for term in filter(bool,t.split('-')):
        m=re.fullmatch(r'(\d*)(C1|N1|CU|CA|SP|VOID)',term)
        if not m:return None
        count=int(m.group(1) or '1')
        if not 1<=count<=60:return None
        kind=m.group(2)
        if kind in ('C1','N1'):kind=kind[0]+str(series)
        seq.extend([kind]*count)
    return seq

def schedule(path):
    im=Image.open(path).convert('L');groups=parts(im);xs,ys=max(groups,key=lambda g:(len(g[1])-2)*(g[0][-1]-g[0][0]));heads=[ocr(im.crop((l+2,ys[0]+2,r-1,ys[1]-1))).replace('\n',' ') for l,r in zip(xs,xs[1:])]
    def col(name,chars=None):return columns(im,xs,ys,next(i for i,h in enumerate(heads) if name in h),chars)
    n=col('QTY','0123456789');seq=col('SEQU','CUNASP0123456789-');face=col('FRONT');tags=col('TAGS');width=col('DEPTH','0123456789');height=col('HEIGHT','0123456789')
    def vote(items):return Counter(items).most_common(1)[0][0]
    records=[]
    for i,variants in enumerate(seq):
        qty=int(vote(n[i]));series=Counter(re.findall(r'[CN]([12])','-'.join(variants))).most_common(1)[0][0];options=[classify_bays(v,series) for v in variants];votes=Counter(tuple(o) for o in options if o and sum(k[0] in 'CN' and k[1].isdigit() for k in o)==qty);best,count=votes.most_common(1)[0] if votes else ([],0)
        tag=vote(tags[i]);end=re.search(r'([A-Z])(\d\d)$',tag);match=bool(end and int(end[2])==qty)
        records.append(dict(row=chr(65+i),qty=qty,bays=list(best),agreement=count,tag_check=match,faces=vote(face[i]),depth_mm=int(vote(width[i])),height_mm=int(vote(height[i])),row_px=[ys[1+i],ys[2+i]],tokens=variants))
    return dict(headers=heads,cell_x_px=xs,rows=records,quantity=sum(i['qty'] for i in records),sequence_verified=sum(i['qty'] for i in records if i['agreement']),tags_consistent=sum(i['tag_check'] for i in records))

def chamber(a):
    dark=(a[:,:,0]<78);hs=clusters(dark.mean(1)>.265);vs=clusters(dark.mean(0)>.245);h,w=dark.shape
    candidates=[]
    for l,r in itertools.combinations(vs,2):
        for t,b in itertools.combinations(hs,2):
            if not (.25*w<r-l<.60*w and .28*h<b-t<.70*h):continue
            continuity=[dark[max(0,y-1):y+2,l:r].max(0).mean() for y in [t,b]]+[dark[t:b,x-1:x+2].max(1).mean() for x in [l,r]]
            if min(continuity)>.81:candidates.append((sum(continuity),l,t,r,b,None))
            elif min(continuity[1:3])>.83 and min(continuity[0],continuity[3])>.46:
                for cut in clusters((a[:,:,0]<165).mean(0)>.185):
                    if not l+.15*(r-l)<cut<r-.1*(r-l):continue
                    ink=dark[t:b,cut-1:cut+2].max(1);edges=np.where(dark[t+20:b-20,cut:r].mean(1)>.86)[0]
                    if not len(edges):continue
                    y=round(float(np.median(edges)))+t+20
                    if ink[:y-t].mean()>.84 and dark[t-1:t+2,l:cut].max(0).mean()>.85 and dark[y:b,r-1:r+2].max(1).mean()>.85:candidates.append((4.05,l,t,r,b,(cut,y)))
    if not candidates:raise ValueError('No confident room boundary')
    _,l,t,r,b,notch=max(candidates,key=lambda z:z[0])
    def grid(prof):
        n=len(prof);w=np.clip(255-prof,0,50);w=w-w.mean();names=range(max(10,n//25),min(100,n//9));sc=[(abs(np.dot(w,np.exp(2j*math.pi*np.arange(n)*k/n))),k) for k in names];return max(sc)[1]
    w=grid(a[t:b,l:r,0].mean(0));h=grid(a[t:b,l:r,0].mean(1));return (l,t,r,b),w,h,notch

def components(mask):
    for y,x in find_objects(label(mask,np.ones((3,3)))[0]):
        a=x.stop-x.start;b=y.stop-y.start
        if min(a,b)<6:continue
        yield (x.start,y.start,a,b,int(mask[y,x].sum()))

def plan(path,tile):
    a=np.array(Image.open(path).convert('RGB'),dtype='int16');(L,T,R,B),cols,rows,notch=chamber(a);rgb=a[T:B,L:R];r,g,b=rgb.transpose(2,0,1);sx=cols*tile/(R-L);sy=rows*tile/(B-T)
    found=[]
    def add(k,x,y,w,h,conf='component'):
        found.append(dict(symbol=k,pixel=[round(float(L+x+w/2),2),round(float(T+y+h/2),2)],mm=[round((x+w/2-.5)*sx),round((B-T-y-h/2+.5)*sy)],size_px=[int(w),int(h)],evidence=conf))
    for x,y,w,h,n in components((b-r>12)&(b-r<33)&(r<125)&(abs(g-r)<16)):
        if .6<w*sx/tile<1.4 and .6<h*sy/tile<1.4 and n/w/h>.73:add('column',x,y,w,h)
    red=(r-g>70)&(r-b>55)
    for x,y,w,h,n in components(red):
        if 7<=w<=12 and 7<=h<=12:add('in_aisle' if n>=56 else 'ceiling',x,y,w,h)
        elif 12<=w<=20 and 12<=h<=20 and n>85:
            # Resolve adjacent disks by splitting in two with principal-axis projection; label by density.
            yy,xx=np.nonzero(red[y:y+h,x:x+w]);coords=np.c_[xx,yy];u=np.linalg.eigh(np.cov(coords.T))[1][:,-1];z=coords@u;mid=z.mean()
            for _ in range(4):mid=(z[z<mid].mean()+z[z>=mid].mean())/2
            for half in (coords[z<mid],coords[z>=mid]):
                center=half.mean(0);add('in_aisle' if len(half)>=56 else 'ceiling',x+center[0]-4,y+center[1]-4,9,9,'split, review')
    for x,y,w,h,n in components((g-r>17)&(b-r>7)):
        if .7<w*sx/tile<1.35 and h>=12:add('row_cooling',x,y+h-32,w,32,'leader-end estimate' if h<30 else 'leader and block')
        if 1.7<w*sx/tile<2.3 and h>=18:add('perimeter_cooling',x,y,w,h)
    for x,y,w,h,n in components((r-b>55)&(g-b>15)):
        if 1.1<w*sx/tile<1.65 and 1.1<h*sy/tile<1.9 and n>120:add('power_unit',x,y,w,h)
    return dict(sheet=path.stem,border=[L,T,R,B],notch_px=notch,tiles=[cols,rows],size_mm=[cols*tile,rows*tile],symbols=found,counts=dict(Counter(o['symbol'] for o in found)))

def run(folder,dest):
    dest.mkdir(exist_ok=True,parents=True);items={}
    im=Image.open(folder/'plan.png').convert('L');notes=ocr(im.crop((150,612,1300,1000)),3,3)
    tile=int(re.search(r'TILE GRID (\d+) MM',notes,re.I)[1]);hot=int(re.search(r'HOT (\d{3,4})',notes)[1])
    section=ocr(Image.open(folder/'section.png').convert('L'),2,11)
    standoff=float(re.search(r'DEFLECTOR PLANE,?\s+([\d.]+) BELOW',section)[1]);head=float(re.search(r'HEAD\s*\+\s*(\d+)',section)[1])
    for k in ('cooling','fire','power'):
        result=plan(folder/(k+'.png'),tile);items[k]=result
    table=schedule(folder/'racks.png')
    data=dict(plans=items,schedule=table,tile=tile,hot=hot,stand=standoff,head=head)
    (dest/'readings.json').write_text(json.dumps(data,indent=2))

