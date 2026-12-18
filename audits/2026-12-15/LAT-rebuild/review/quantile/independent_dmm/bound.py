"""Worst possible average of medians. All sample allocations hypothetical."""
import numpy as np
from scipy.optimize import isotonic_regression

N=(33,65)
M=(12,16)
MEANS=(.427,.599)
SD=(.054,.170)
CAPS=('balanced',5,6,8,10,'free')
def envelope(n,m,cap,lo=1):
    # Entries are minimum numbers of ranks needed to accumulate doubled reward.
    if cap=='balanced':
        lo,hi=n//m,(n+m-1)//m
    else:
        hi=n-m+1 if cap=='free' else cap
    cost=np.full((n+1,2*m+1),1000000,dtype=int)
    cost[0,0]=0
    for i in range(m):
        nxt=np.full_like(cost,1000000)
        for k in range(lo,hi+1):
            rewards=[(0,0),(2,k//2+1)]
            if k%2==0:
                rewards.append((1,k//2))
            for h,delta in rewards:
                part=nxt[k:,h:]
                np.minimum(part,cost[:-k,:cost.shape[1]-h]+delta,out=part)
        cost=nxt
    # Ignored units can always be appended after required prefix observations.
    assert cost[n,-1]<=n
    r=np.array([max(np.flatnonzero(cost[n,:]<=j)) for j in range(n+1)])
    return np.diff(r)/(2*m)
def moment_factor(w):
    desc=isotonic_regression(w,increasing=False).x
    return np.linalg.norm(desc-1/len(w))*np.sqrt(len(w)-1)
def coarse(cap,lo=1):
    ans=[]
    for i in range(2):
        w=envelope(N[i],M[i],cap,lo)
        fac=moment_factor(w)
        sgn=1 if i==0 else -1
        ans.append(MEANS[i]+sgn*(.0005+(SD[i]+.0005)*fac))
    return [*ans,ans[1]-ans[0]]
