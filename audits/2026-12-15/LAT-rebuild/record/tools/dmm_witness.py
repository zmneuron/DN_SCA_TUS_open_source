"""Synthetic ordered vectors satisfying printed Fig.3E summaries. No individual data reconstructed."""
import sys
from pathlib import Path
from itertools import product
import numpy as np
from scipy.optimize import minimize, LinearConstraint, NonlinearConstraint
from scipy.stats import shapiro, mannwhitneyu
import pandas as pd
from fig3_read import LEVELS,PRINT,extract
from dmm_bounds import CASES
def ranks(n,method):
    return np.stack([
        np.interp(np.quantile(np.arange(n),p,method=method),np.arange(n),np.eye(n)[:,j]) for j in range(n) for p in LEVELS
    ]).reshape(n,5).T
def groups(n,N,case):
    low,high=CASES[case] or (n//N,(n+N-1)//N)
    # enumerate count-compositions with maximum number of singletons, then maximise sum inverse ranks

    def visit(i,k,left):
        if k==0:
            if left==0:yield ()
            return
        if i>high or left<k*i or left>k*high:return
        if i==high:
            yield (i,)*k
            return
        for take in reversed(range(k+1)):
            for tail in visit(i+1,k-take,left-take*i):
                yield (i,)*take+tail
    if case=='free':return [tuple([1]*(N-1)+[n-N+1])]
    def score(ms):return sum(1/(v//2+1) for v in ms)
    opts={}
    for m in visit(low,N,n):
        k=m.count(1)
        if k not in opts or score(m)>score(opts[k]):opts[k]=m
    return [opts[j] for j in sorted(opts)]
def layout(ms,n,sign):
    # Assign low ranks up to and including median(s), and extreme upper ranks for the remainder.
    mapp=np.empty(n,dtype=int)
    left=0;right=n
    for i,m in enumerate(ms):
        k=m//2+1
        mapp[left:left+k]=i
        mapp[right-m+k:right]=i
        left+=k;right-=m-k
    assert left==right
    return mapp if sign==1 else mapp[::-1]
def coeff(ms,n,sign):
    a=layout(ms,n,sign)
    b=np.zeros(n)
    for i,m in enumerate(ms):
        j=np.flatnonzero(a==i)
        assert len(j)==m
        for t in [(m-1)//2,m//2]:b[j[t]]+=.5/len(ms)
    return b
def score(x,assignment):
    return np.mean([np.median(x[assignment==i]) for i in set(assignment)])
def synth(g,Q,slope,ms,gap,tol):
    n,N,mu,sd,_=PRINT[g]
    direction=1 if g=='SCA3' else -1
    v=np.interp((np.arange(n)+.5)/n,[0,*LEVELS,1],[mu-2*sd,*Q,mu+2.75*sd])
    z=(v-v.mean())/v.std(ddof=1)
    f=direction*coeff(ms,n,direction)
    mat=np.vstack([ranks(n,'weibull'),ranks(n,'linear')])
    upper=(np.tile(Q,2)-mu+slope*tol)/sd
    lower=(np.tile(Q,2)-mu-slope*tol)/sd
    # Monotone ordered CV; no ties. Numerical margin inside the graphical band.
    constraints=[LinearConstraint(np.ones(n),0,0),LinearConstraint(np.diff(np.eye(n),axis=0),gap/sd,np.inf),
                 LinearConstraint(mat,lower,upper),
                 NonlinearConstraint(lambda t:t@t,n-1,n-1,jac=lambda t:2*t)]
    best=minimize(lambda t:f@t,z,jac=lambda t:f,bounds=[((.001-mu)/sd,None)]*n,
                  constraints=constraints,method='SLSQP',options={'maxiter':500,'ftol':1e-11})
    return best.x*sd+mu,best
def verify(x,g,Q,slope):
    n,N,mu,sd,_=PRINT[g]
    assert len(x)==n and np.all(np.diff(x)>0) and min(x)>0
    assert abs(x.mean()-mu)<1e-10 and abs(x.std(ddof=1)-sd)<1e-10
    err={}
    for m in ['linear','weibull','hazen','inverted_cdf','averaged_inverted_cdf','closest_observation','interpolated_inverted_cdf','normal_unbiased','median_unbiased']:
        err[m]=np.max(abs(np.quantile(x,LEVELS,method=m)-Q))/slope
    assert max(err['linear'],err['weibull'])<=3
    return err
def main(dst):
    dst.mkdir(exist_ok=False)
    _,s,q=extract('results/public/dmm1/original.jpeg')
    q={g:np.polyval(s,u) for g,u in q.items()}
    summary=[];errors=[];pers=[];rows=[];verdict=[];fail=[]
    for tag,gap,tol in [('tight',.0002,.65),('wide',.0005,2.9)]:
        for case in CASES:
            possible={}
            for g,(n,N,*_) in PRINT.items():
                for ms in groups(n,N,case):
                    # Investigate singleton counts only in the 1–5 case.
                    if case!='1-5' and ms!=groups(n,N,case)[-1]:continue
                    sign=1 if g=='SCA3' else -1
                    j=ms.count(1)
                    code=f'{tag}_{case}_{g}_{j}'
                    x,z=synth(g,q[g],-s[0],ms,gap,tol)
                    if not z.success:
                        fail.append(dict(code=code,why=str(z.message),objective=z.fun))
                        continue
                    err=verify(x,g,q[g],-s[0])
                    errors.append(dict(code=code,**err))
                    A=layout(ms,n,sign)
                    B=layout(ms,n,-sign)
                    m1,m2=score(x,A),score(x,B)
                    sw=shapiro(x).pvalue
                    summary.append(dict(code=code,scenario=tag,case=case,group=g,singletons=j,
                          shape=' '.join(map(str,ms)),mean=x.mean(),sd=x.std(ddof=1),n=n,N=N,SW=sw,
                          mean_animal_median_A=m1,mean_animal_median_B=m2,largest_pixel_error_type67=max(err['linear'],err['weibull'])))
                    for i in range(n):rows.append(dict(synthetic_code=code,rank=i+1,cv=x[i],assign_A=A[i]+1,assign_B=B[i]+1))
                    for i,m in enumerate(ms):
                        assert sum(A==i)==m and sum(B==i)==m
                        pers.append(dict(synthetic_code=code,mouse=i+1,count=m,median_A=np.median(x[A==i]),median_B=np.median(x[B==i])))
                    possible[g,j]=(x,code,m1,m2,sw)
            for (_,h),(_,d) in product([k for k in possible if k[0]=='WT'],[k for k in possible if k[0]=='SCA3']):
                x,code1,a1,b1,sw1=possible['WT',h]
                y,code2,a2,b2,sw2=possible['SCA3',d]
                exact=mannwhitneyu(x,y,method='exact')
                approx=mannwhitneyu(x,y,method='asymptotic')
                ok=(a2<a1 and b2>b1 and exact.pvalue<1e-4 and approx.pvalue<1e-4)
                verdict.append(dict(scenario=tag,case=case,WT=h,SCA3=d,code_WT=code1,code_SCA3=code2,
                    U_WT=exact.statistic,p_exact=exact.pvalue,p_approx=approx.pvalue,SW_WT=sw1,SW_SCA3=sw2,
                    delta_A=a2-a1,delta_B=b2-b1,opposite=ok))
    for name,dat in [('synthetic_vectors',rows),('synthetic_medians',pers),('diagnostics',summary),('percentiles_pixel_error',errors),('feasibility',verdict),('failed',fail)]:
        pd.DataFrame(dat).to_csv(dst/(name+'.csv'),index=False)
    print('failure',len(fail),'of',len(fail)+len(summary))
    print(pd.DataFrame(verdict).groupby(['scenario','case'],sort=False).tail(1).to_string(index=False))
if __name__=='__main__':main(Path(sys.argv[1]))
