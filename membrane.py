"""Linear, orthotropic, axis-aligned membrane with bars, nodal springs and boundary tractions. Geometry in feet, forces in kips, displacement outputs in inches."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

def element(ex,ey,g):
    k=np.zeros((8,8));xc=np.array([-1,1,1,-1]);yc=np.array([-1,-1,1,1]);D=np.diag([ex,ey,g]);B=np.zeros((3,8))
    for a in (-3**-.5,3**-.5):
        for b in (-3**-.5,3**-.5):
            dx=xc*(1+b*yc)*.5;dy=yc*(1+a*xc)*.5
            B[0,::2]=B[2,1::2]=dx;B[1,1::2]=B[2,::2]=dy
            k+=B.T@D@B*.25
    return k

def solve(cells,h,bars,springs,lines,cases):
    # cells: (grid i,j,zone,EAx,EAy,Ghat), bars: (id,a,b,EA), lines: {name:(a,b,inward normal)}
    if h<=0 or not 0<len(cells)<=20000 or not 0<len(cases)<=48:raise ValueError('invalid mesh or case count')
    keys=sorted({(i+di,j+dj) for i,j,*_ in cells for di,dj in ((0,0),(1,0),(1,1),(0,1))},key=lambda p:(p[1],p[0]));at={k:i for i,k in enumerate(keys)};xy=np.array(keys,dtype=float)*h;N=len(keys);nd=2*N
    I=[];J=[];V=[];cache={};corn=[];area=np.zeros(N)
    for i,j,z,*d in cells:
        nodes=[at[i,j],at[i+1,j],at[i+1,j+1],at[i,j+1]];corn.append(nodes);area[nodes]+=h*h/4
        k=tuple(d)
        if k not in cache:cache[k]=element(*d)
        di=(np.array(nodes)[:,None]*2+[0,1]).ravel();I.append(np.repeat(di,8));J.append(np.tile(di,8));V.append(cache[k].ravel())
    def along(a,b):
        axis=int(a[0]==b[0]);length=abs(a[axis]-b[axis]);m=round(length/h)
        if m<1 or abs(m*h-length)>1e-6 or a[1-axis]!=b[1-axis]:raise ValueError('nonaligned line')
        return axis,np.array([at[tuple(np.rint(q/h).astype(int))] for q in np.linspace(a,b,m+1)])
    bar_index={}
    for name,a,b,ea in bars:
        axis,ids=along(a,b);ids=ids*2+axis;r=ids[:-1];s=ids[1:];I.append(np.r_[r,r,s,s]);J.append(np.r_[r,s,r,s]);V.append(np.repeat(np.array([1,-1,-1,1])*ea/h,len(r)));bar_index[name]=(ids,ea)
    def nearest(p):
        key=tuple(np.rint(np.array(p)/h).astype(int))
        return at[key] if key in at else np.argmin(np.sum((xy-p)**2,axis=1))
    sp=np.array([2*nearest(p)+ax for p,ax,k in springs]);stiff=np.array([k*12 for p,ax,k in springs]);I.append(sp);J.append(sp);V.append(stiff)
    K=coo_matrix((np.concatenate(V),(np.concatenate(I),np.concatenate(J))),shape=(nd,nd)).tocsc()
    F=np.zeros((N,2,len(cases)));center=np.average(xy,axis=0,weights=area);rad=xy-center;polar=area@(rad**2).sum(1);rot=np.c_[-rad[:,1],rad[:,0]]*area[:,None]/polar
    for name,(a,b,norm) in lines.items():
        axis,ids=along(a,b);weights=np.ones(len(ids))*h;weights[[0,-1]]*=.5
        F[ids]+=weights[:,None,None]*np.array(norm)[None,:,None]*np.array([c['loads'].get(name,0) for c in cases])[None,None,:]
    F+=rot[:,:,None]*np.array([c.get('moment',0.) for c in cases]);F=F.reshape(nd,-1)
    u=splu(K).solve(F);res=float(np.max(abs(K@u-F)))
    if not np.isfinite(u).all() or res>1e-5:raise ValueError('unbalanced solution')
    r=u[sp]*stiff[:,None];bar={name:np.diff(u[ix],axis=0)*ea/h for name,(ix,ea) in bar_index.items()}
    cu=u.reshape(N,2,-1)[np.array(corn)]
    gamma=(-cu[:,0,0]-cu[:,1,0]+cu[:,2,0]+cu[:,3,0]-cu[:,0,1]+cu[:,1,1]+cu[:,2,1]-cu[:,3,1])/(2*h)
    shear=gamma*np.array([c[-1] for c in cells])[:,None]*1000
    drift=np.array([np.max(abs(u[ax::2]-np.average(u[sp[sp%2==ax]],axis=0,weights=stiff[sp%2==ax])),axis=0)*12 for ax in range(2)])
    err=np.max(abs(F.reshape(N,2,-1).sum(0)-np.array([r[sp%2==a].sum(0) for a in range(2)])))
    if err>1e-5:raise ValueError('reaction imbalance')
    return dict(nodes=N,centers=xy[np.array(corn)].mean(1),shear=shear,bar=bar,drift=drift,reactions=r,spring_motion=u[sp]*12,displacements=u*12,residual=res,balance=float(err))

def summary(d):
    r=solve(**d)
    return dict(nodes=r['nodes'],max_abs_plf=np.max(abs(r['shear']),axis=0).tolist(),max_bar_kip={k:np.max(abs(v),axis=0).tolist() for k,v in r['bar'].items()},drift_in=r['drift'].tolist(),residual=r['residual'],balance=r['balance'])
