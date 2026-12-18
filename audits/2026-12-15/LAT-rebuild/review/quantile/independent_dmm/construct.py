"""Construct and check purely mathematical witnesses. Not recorded data."""
import json
import numpy as np
from scipy.optimize import minimize, LinearConstraint
from scipy.stats import norm, shapiro
from bound import N,M,MEANS,SD
readings=json.load(open('reading.json'))
Q=[.1,.25,.5,.75,.9]
METHODS=['inverted_cdf','averaged_inverted_cdf','closest_observation','interpolated_inverted_cdf','hazen','weibull','linear','median_unbiased','normal_unbiased']
def fmt(i,p):
    name=p+'_'+['WT','SCA'][i]
    return (N[i], M[i], MEANS[i] if p=='E' else [74.1,64.7][i], SD[i] if p=='E' else 19.8, np.array(readings[name]['q']), abs(readings[name]['slope']))
def allocation(i,sizes,reverse=False):
    n,m=N[i],M[i]
    assert len(sizes)==m and sum(sizes)==n
    ranks=np.arange(n)
    if (i==0)!=reverse: ranks=ranks[::-1]
    groups=[]
    a,b=0,n
    for k in sizes:
        c=k//2+1
        groups.append(np.r_[ranks[a:a+c],ranks[b-(k-c):b]])
        a+=c
        b-=k-c
    assert a==b
    return groups
def weight(i,sizes,reverse=False):
    z=np.zeros(N[i])
    m=M[i]
    for group in allocation(i,sizes,reverse):
        k=len(group)
        idx=np.sort(group)[(k-1)//2:k//2+1]
        z[idx]=1/(m*len(idx))
    return z
def extreme(i,panel,sizes=None,tol=.25,steps=.0001,methods=METHODS,perturb=0):
    n,m,mu,sd,q,pixel=fmt(i,panel)
    grid=np.arange(n)
    mats=np.vstack([np.maximum(0,1-np.abs(np.quantile(grid,Q,method=s)[:,None]-grid[None,:])) for s in methods])
    mat,idx=np.unique(mats,axis=0,return_index=True)
    target=((np.tile(q,len(methods))-mu)/sd)[idx]
    constraints=[LinearConstraint(np.ones((1,n)),0,0),
                 LinearConstraint(np.diff(np.eye(n),axis=0),steps,np.inf),
                 LinearConstraint(mat,target-tol*pixel/sd,target+tol*pixel/sd),
                 {'type':'eq','fun':lambda z:(z@z)/(n-1)-1, 'jac':lambda z:2*z/(n-1)}]
    base=norm.ppf((np.arange(n)+.5)/n)
    base=base/base.std(ddof=1)
    if sizes is None:
        fun=lambda z: ((z-base)@(z-base))/2
        jac=lambda z: z-base
    else:
        w=weight(i,sizes)*(-1 if i==0 else 1)
        fun=lambda z: w@z+perturb*((z-base)@(z-base))/2
        jac=lambda z: w+perturb*(z-base)
    res=minimize(fun,base,jac=jac,bounds=[((1e-4-mu)/sd,None)]*n,method='SLSQP',
                 constraints=constraints,options=dict(maxiter=300,ftol=1e-12))
    x=mu+sd*res.x
    errors=np.array([np.max(abs(np.quantile(x,Q,method=s)-q))/pixel for s in METHODS])
    valid=bool(res.success and np.isclose(x.mean(),mu) and np.isclose(x.std(ddof=1),sd))
    return x,(valid,res.message,res.nit,errors,shapiro(x).pvalue)

if __name__=='__main__':
    from pathlib import Path
    sizes=([1]*6+[2]+[5]*5,[1]*3+[2]+[5]*12)
    out={'notice':'MATHEMATICAL WITNESSES ONLY. F excludes numeric printed P. No cross-panel pairing or raw data.'}
    for p in ('E','F'):
        for i in range(2):
            x,diag=extreme(i,p,sizes[i] if p=='E' else None)
            print(p,i,diag)
            assert diag[0] and max(diag[3])<.251
            out[p+'_'+['WT','SCA'][i]]=x.round(10).tolist()
    for rev in (False,True):
        out['positive_ranks' if rev else 'negative_ranks']=[[(group+1).tolist() for group in allocation(i,sizes[i],rev)] for i in range(2)]
    Path('math_only.json').write_text(json.dumps(out,indent=1)+'\n')
