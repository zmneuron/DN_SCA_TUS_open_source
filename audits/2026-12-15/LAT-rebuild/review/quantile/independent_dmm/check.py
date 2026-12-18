"""Recalculate synthetic candidate properties directly. No optimizer needed."""
from math import comb, sqrt
import csv,json
from pathlib import Path
import numpy as np
from scipy.stats import mannwhitneyu,shapiro,t,ttest_ind
from bound import N,M,MEANS,SD,CAPS,coarse
from construct import Q,METHODS,fmt
def table(name,header,rows):
    with open(name+'.tsv','w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(header.split())
        w.writerows(rows)
def exact_u(a,b,u):
    # DP counts sequences of WT/SCA labels with U<=u, using integer arithmetic.
    prev=[[1]+[0]*u for j in range(b+1)]
    for i in range(1,a+1):
        cur=[[1]+[0]*u]
        for j in range(1,b+1):
            cur.append([cur[j-1][k]+(prev[j][k-j] if k>=j else 0) for k in range(u+1)])
        prev=cur
    return 2*sum(prev[b])/comb(a+b,a)
def F_tests(a,b):
    # Welch df as a function of the ratio of the two variance terms;
    # its only interior extremum is a maximum. Use outer df bounds.
    lo,hi=19.75,19.85
    scale=sqrt(1/a+1/b)
    def df(x,y):
        r=x*x/a
        s=y*y/b
        return (r+s)**2/(r*r/(a-1)+s*s/(b-1))
    for tag,fmin,fmid,fmax in [('Student',a+b-2,a+b-2,a+b-2),('Welch',min(df(lo,hi),df(hi,lo)),df(1,1),a+b-2)]:
        p0,p1,p2=[2*t.sf(d/(s*scale),f) for d,s,f in [(9.5,lo,fmax),(9.4,19.8,fmid),(9.3,hi,fmin)]]
        assert p2<.03585 or p0>.03595
        yield (a,b,tag,p0,p1,p2)
def check():
    v=json.loads(Path('math_only.json').read_text())
    rows=[]; qrows=[]
    for key in ['E_WT','E_SCA','F_WT','F_SCA']:
        x=np.asarray(v[key])
        n,m,mu,sd,q,pixel=fmt(int('SCA' in key),key[0])
        assert len(x)==n and min(x)>0 and min(np.diff(x))>0
        assert abs(np.mean(x)-mu)<1e-8 and abs(np.std(x,ddof=1)-sd)<1e-8
        sw=shapiro(x)
        assert (sw.pvalue<.05)==key.startswith('E')
        rows.append((key,n,np.mean(x),np.std(x,ddof=1),sw.statistic,sw.pvalue))
        for meth in METHODS:
            qx=np.quantile(x,Q,method=meth)
            err=max(abs(qx-q))/pixel
            assert err<.251
            qrows.append((key,meth,*qx,err))
    table('moments','panel_group n mean sd Shapiro_W Shapiro_P',rows)
    table('quantiles','panel_group definition q10 q25 q50 q75 q90 max_error_px',qrows)
    x,y=v['E_WT'],v['E_SCA']
    assert len(set(x+y))==sum(N)
    u=sum(a>b for a in x for b in y)
    exact=exact_u(*N,u)
    mw=[]
    for method,corr in [('exact',False),('asymptotic',False),('asymptotic',True)]:
        p=mannwhitneyu(x,y,method=method,use_continuity=corr)
        assert p.statistic==u and p.pvalue<1e-4
        if method=='exact': assert abs(p.pvalue-exact)<1e-17
        mw.append((method,corr,u,p.pvalue,p.pvalue/2))
    table('mann_whitney','method correction U_WT two_sided_P one_sided_WT_less_P',mw)
    cases=[]
    for name in ('negative_ranks','positive_ranks'):
        averages=[]
        for i,values in enumerate((x,y)):
            groups=v[name][i]
            assert len(groups)==M[i] and sorted(sum(groups,[]))==list(range(1,N[i]+1))
            assert sorted(map(len,groups))==[[1]*6+[2]+[5]*5,[1]*3+[2]+[5]*12][i]
            averages.append(np.mean([np.median(np.array(values)[np.array(g)-1]) for g in groups]))
        d=averages[1]-averages[0]
        assert (d>0)==name.startswith('positive')
        cases.append((name,*averages,d))
    table('directions','assignment WT SCA3 difference',cases)
    trows=[*F_tests(*N),*F_tests(*M)]
    assert abs(ttest_ind(v['F_WT'],v['F_SCA']).pvalue-trows[0][4])<1e-10
    table('t_tests','n_WT n_SCA3 test p_lower_outer p_center p_upper_outer',trows)
    rows=[]
    for cap in CAPS:
        for lo in ((1,) if cap=='balanced' else (1,2)):
            rows.append((cap,lo if cap!='balanced' else '2/4',*coarse(cap,lo)))
    table('bounds','max_count min_count WT_upper SCA3_lower difference_lower',rows)
    for i,k in enumerate((24,48)):
        n=N[i]
        d=.0005+(SD[i]+.0005)*sqrt((n-1)*(n-k)/(n*k))
        assert abs(coarse('balanced')[i]-(MEANS[i]+d*(-1)**i))<1e-12
    print('Independent checks passed. Figure F numeric P inconsistency confirmed.')
if __name__=='__main__': check()
