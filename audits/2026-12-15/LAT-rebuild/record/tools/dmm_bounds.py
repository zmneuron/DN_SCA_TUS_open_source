"""Conservative direction certificates, not estimates. Compatible with unknown animal clusters."""
import numpy as np
from scipy.optimize import minimize, isotonic_regression
from scipy.stats import t
from pathlib import Path
import pandas as pd
from fig3_read import extract,PRINT,LEVELS
import sys,itertools
CASES={'balanced':None,'2-5':(2,5),'1-5':(1,5),'1-6':(1,6),'1-7':(1,7),'1-8':(1,8),'1-10':(1,10),'free':(1,65)}
def cost(n,N,low,high,max_single=None):
    # Minimal cost in ranks below a cut to capture s/2 mouse medians at or before this cut.
    # With 2h+1 records need h+1; with 2h, half at h then full at h+1.
    f=np.full((n+1,2*N+1),9999.,dtype=float)
    f[0,0]=0
    for _ in range(N):
        g=np.full_like(f,9999)
        limit = 2 if max_single is not None and _ >= max_single else low
        for m in range(max(low,limit),min(n,high)+1):
            for move,r in [(0,0),(2,m//2+1)]+([(1,m//2)] if m%2==0 else []):
                np.minimum(g[m:,move:],f[:-m,:g.shape[1]-move]+r,out=g[m:,move:])
        f=g
    assert f[n,2*N]<9999
    return f[n]
def envelope(n,N,mm):
    lo,hi,*single=mm or (n//N,(n+N-1)//N)
    a=cost(n,N,lo,hi,*single)
    prefix=np.max(np.where(np.arange(n+1)[:,None]>=a,np.arange(2*N+1),0),axis=1)/(2*N)
    w=isotonic_regression(np.diff(prefix),increasing=False).x
    assert np.all(np.cumsum(w)+1e-12>=prefix[1:]) and np.isclose(np.sum(w),1)
    return w
def certify(g,mm,q,tol):
    n,N,mu,s,_=PRINT[g]
    sign=-1 if g=='WT' else 1
    w=envelope(n,N,mm)
    lo=np.zeros(n)
    hi=np.full(n,np.inf)
    for p,v in zip(LEVELS,q):
        # Quantile between type 6 and 7 positions (1-based). Ranks possibly skipped are unconstrained.
        a,b=sorted(((n+1)*p,(n-1)*p+1))
        lo[int(np.ceil(b))-1:]=np.maximum(lo[int(np.ceil(b))-1:],v-tol)
        hi[:int(np.floor(a))]=np.minimum(hi[:int(np.floor(a))],v+tol)
    if sign<0:lo,hi=-hi[::-1],-lo[::-1]
    lo=(lo-sign*mu)/s;hi=(hi-sign*mu)/s
    delta=.0005/s
    bound2=(n-1)*(1+delta)**2+n*delta**2
    def dual(z):
        a,b=z
        x=np.clip(-(w+b)/(2*a),lo,hi)
        lower=(w+b)@x+a*(x@x-bound2)-abs(b)*n*delta
        return -lower,-np.array([x@x-bound2,np.sum(x)-np.sign(b)*n*delta])
    # Any dual evaluation is a valid lower bound; lack of optimum only makes it weaker.
    r=minimize(dual,[.01,-1/n],bounds=[(1e-8,1),(-1,1)],jac=True,method='L-BFGS-B',tol=1e-12)
    val=sign*mu-s*dual(r.x)[0]-1e-9
    return val,dict(alpha=r.x[0],beta=r.x[1],w=','.join(map(str,w)),optimizer_success=r.success)
def rate():
    def run(meana,meanb,sa,sb,na,nb,welch):
        a,b=sa**2/na,sb**2/nb
        dof=na+nb-2
        if welch:
            se=np.sqrt(a+b)
            dof=(a+b)**2/(a*a/(na-1)+b*b/(nb-1))
        else:se=np.sqrt(((na-1)*sa**2+(nb-1)*sb**2)/dof*(1/na+1/nb))
        return (meana-meanb)/se,dof,t.sf((meana-meanb)/se,dof)*2
    data=[]
    for na,nb in [(33,65),(12,16)]:
        for welch in [False,True]:
            inp=np.array([74.1,64.7,19.8,19.8])
            v,df,p=run(*inp,na,nb,welch)
            q=[run(*(inp+r),na,nb,welch)[2] for r in map(np.array,itertools.product([-.05,.05],repeat=4))]
            # Also a conservative outer bound: df in [min(na-1,nb-1),na+nb-2].
            lowt=min(run(*(inp+r),na,nb,welch)[0] for r in map(np.array,itertools.product([-.05,.05],repeat=4)))
            maxp=2*t.sf(lowt,min(na-1,nb-1) if welch else na+nb-2)
            data.append(dict(nWT=na,nSCA3=nb,method='welch' if welch else 'pooled',t=v,df=df,p=p,corner_min=min(q),corner_max=max(q),outer_max=maxp))
    return pd.DataFrame(data)
if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=False)
    ticks,scale,q=extract('results/public/dmm1/original.jpeg')
    data=[]
    for c,mm in CASES.items():
        for pix in [3,4]:
            d=dict(case=c,tolerance_px=pix)
            for g in PRINT:
                r,m=certify(g,mm,np.polyval(scale,q[g]),-scale[0]*pix)
                d[g]=r
                d.update({g+'_'+key:v for key,v in m.items()})
            d['B_lower']=d['SCA3']+d['WT']
            data.append(d)
    df=pd.DataFrame(data)
    df.to_csv(out/'directions.csv',index=False)
    print(df[['case','tolerance_px','WT','SCA3','B_lower']].to_string(index=False))
    p=rate()
    print(p.to_string(index=False))
    p.to_csv(out/'rates.csv',index=False)
