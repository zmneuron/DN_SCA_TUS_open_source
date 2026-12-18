"""Second round, read only external CSVs. No use of the main audit's functions."""
from collections import Counter,defaultdict
from decimal import Decimal as D, getcontext
from fractions import Fraction
from functools import lru_cache
from math import ceil,floor
from pathlib import Path
import csv
import numpy as np
from scipy.stats import shapiro,mannwhitneyu
from bound import N,M,MEANS,SD,envelope
from construct import Q,METHODS,fmt
from check import exact_u,table
getcontext().prec=44
BASE=Path('../../../results')
def rows(path):
    with (BASE/path).open() as f: return list(csv.DictReader(f))
def csv1(name):
    return rows('synthetic/dmm1/'+name+'.csv')
MARKS=rows('public/dmm1/marks.csv')
GROUPS=['WT','SCA3']
@lru_cache(None)
def dp_shapes(i,low,high):
    # Enumerate unordered size compositions directly. For each one use
    # exact total number r of ranks and infer possible maximum weight.
    n,m=N[i],M[i]
    def counts(k,left,rem):
        if k>high:
            if left==0 and rem==0: yield ()
            return
        for num in range(left+1):
            if (k+1)*(left-num)<=rem-num*k<=high*(left-num):
                for tail in counts(k+1,left-num,rem-num*k):
                    yield (k,)*num+tail
    # Cache the maximum table at each common prefix of sizes.
    @lru_cache(None)
    def solve(shape):
        if not shape:return np.zeros(1,int)
        w=solve(shape[:-1]); k=shape[-1]
        out=np.zeros(len(w)+k,int)
        for j in range(k+1):
            r=(j>=(k+1)//2)+(j>=k//2+1)
            out[j:j+len(w)]=np.maximum(out[j:j+len(w)],w+r)
        return out
    best={}; seen=Counter()
    for shape in counts(low,m,n):
        j=shape.count(1)
        seen[j]+=1
        best[j]=np.maximum(best.get(j,0),solve(shape))
    return best,seen
def check_vectors():
    vs=defaultdict(list); med=defaultdict(dict)
    for z in csv1('synthetic_vectors'):vs[z['synthetic_code']].append(z)
    for z in csv1('synthetic_medians'):med[z['synthetic_code']][int(z['mouse'])]=z
    values={}; means={}; pxstats={}; summary=[]
    for d in csv1('diagnostics'):
        key=d['code']; g=d['group']; i=GROUPS.index(g); v=vs[key]
        x=np.array([float(z['cv']) for z in v])
        assert len(x)==N[i] and min(np.diff(x))>0 and min(x)>0
        assert [int(z['rank']) for z in v]==list(range(1,N[i]+1))
        assert abs(x.mean()-MEANS[i])<1e-10 and abs(x.std(ddof=1)-SD[i])<1e-10
        assert abs(shapiro(x).pvalue-float(d['SW']))<1e-10
        shape=list(map(int,d['shape'].split()))
        assert len(shape)==M[i] and sum(shape)==N[i] and shape.count(1)==int(d['singletons'])
        cap=d['case']
        if cap=='balanced':assert max(shape)-min(shape)<=1
        elif cap!='free':
            lo,hi=map(int,cap.split('-'))
            assert lo<=min(shape)<=max(shape)<=hi
        av=[]
        for side in 'AB':
            groups=defaultdict(list)
            for z in v:groups[int(z['assign_'+side])].append(float(z['cv']))
            assert sorted(groups)==list(range(1,M[i]+1))
            ms=[]
            for mouse,c in enumerate(shape,1):
                y=sorted(groups[mouse])
                assert len(y)==c==int(med[key][mouse]['count'])
                m=(y[(c-1)//2]+y[c//2])/2
                assert abs(m-float(med[key][mouse]['median_'+side]))<1e-12
                ms.append(m)
            av.append(sum(ms)/len(ms))
            assert abs(av[-1]-float(d['mean_animal_median_'+side]))<1e-12
        vmarks=[z for z in MARKS if z['group']==g]
        q=np.array([float(z['visual']) for z in vmarks]); px=float(vmarks[0]['halfwidth3px'])/3
        own,ownpx=fmt(i,'E')[-2:]
        qx=np.vstack([np.quantile(x,Q,method=meth) for meth in METHODS])
        ep=np.max(np.abs(qx-q),axis=1)/px
        op=np.max(np.abs(qx-own),axis=1)/ownpx
        assert max(ep[5:7])<(0.650001 if d['scenario']=='tight' else 2.900001)
        pxstats[key]=max(ep[5:7]),max(ep),max(op[5:7]),max(op)
        summary.append((key,len(x),len(shape),*av,shapiro(x).pvalue,*pxstats[key]))
        values[key]=x; means[key]=np.array(av)
    table('cross_vectors','code n N mean_A mean_B sw_p main_px67 main_px_all9 other_px67 other_px_all9',summary)
    output=[]
    for f in csv1('feasibility'):
        a,b=f['code_WT'],f['code_SCA3']
        x,y=values[a],values[b]
        assert len(set(np.r_[x,y]))==sum(N)
        u=int(np.sum(x[:,None]>y))
        assert u==float(f['U_WT'])
        p=calc_exact(u)
        assert abs(p-float(f['p_exact']))<max(p,1e-30)*1e-10
        p2=mannwhitneyu(x,y,method='asymptotic').pvalue
        p3=mannwhitneyu(x,y,method='asymptotic',use_continuity=False).pvalue
        assert abs(p2-float(f['p_approx']))<1e-12
        sw=max(shapiro(x).pvalue,shapiro(y).pvalue)
        ds=means[b]-means[a]
        ok=bool(ds[0]<0<ds[1] and max(p,p2,p3)<1e-4)
        assert ok==(f['opposite']=='True')
        assert max(abs(ds-np.array([float(f['delta_A']),float(f['delta_B'])])))<1e-12
        output.append((a,b,u,p,p2,p3,sw,*ds,ok))
    table('cross_pairs','WT_code SCA_code U_WT exact asymptotic_cc asymptotic max_sw_P D_A D_B both',output)
    print('Verified',len(summary),'vectors and',len(output),'pairs. Maximum Shapiro P for bidirectional cases',max(r[6] for r in output if r[-1]))
@lru_cache(None)
def calc_exact(u):return exact_u(*N,u)
def decimal_lower(row,i):
    group=GROUPS[i]
    a,b=[D(row[group+'_'+col]) for col in ('alpha','beta')]
    assert a>0
    w=[D(z) for z in row[group+'_w'].split(',')]
    n,m=N[i],M[i]
    cap=row['case']; max_singles=m
    if cap=='balanced':
        prefix=np.cumsum(envelope(n,m,cap))
    elif cap in ('1-5','2-5'):
        low,high=map(int,cap.split('-'))
        best,seen=dp_shapes(i,low,high)
        prefix=np.maximum.reduce(list(best.values()))[1:]/(2*m)
    else:
        h='free' if cap=='free' else int(cap.split('-')[1])
        prefix=np.cumsum(envelope(n,m,h))
    assert abs(sum(w)-1)<D('1e-14')
    assert min(np.cumsum(list(map(float,w)))-prefix)>-1e-13
    # At most 1e-13 prefix error, all CV below mu + sqrt(n-1) * max(sd) < 2.
    marks=[z for z in MARKS if z['group']==group]
    s=D(str(SD[i])); mu=D(str(MEANS[i])); radius=D('.0005')
    rad2=(n-1)*(s+radius)**2+n*radius**2
    sign=1 if i==1 else -1
    # Evaluate dual directly in CV units. Convert alpha,beta from normalized coordinates.
    alpha=a/s
    total=sign*mu-alpha*rad2-abs(b)*n*radius
    for j,weight in enumerate(w):
        rank=1+j if sign>0 else n-j
        low,high=D(0),D(2)
        for z in marks:
            p=Fraction(z['p']); q=D(z['visual'])
            width=D(z['halfwidth3px'])*D(row['tolerance_px'])/3
            left,right=sorted((p*(n+1),1+p*(n-1)))
            if rank<=floor(left): high=min(high,q+width)
            if rank>=ceil(right): low=max(low,q-width)
        lower,upper=sorted((sign*(low-mu),sign*(high-mu)))
        h=weight+b
        x=min(upper,max(lower,-h/(2*alpha)))
        total+=x*(h+alpha*x)
    # A stored candidate lower than the validated value is conservative.
    assert total-D(row[group])>D('0.00000000099'),(row['case'],group,total,row[group])
    return total
def directions():
    out=[]
    for r in rows('public/dmm2/directions.csv'):
        v=[decimal_lower(r,i) for i in range(2)]
        d=sum(v)
        margin=d-D(r['B_lower'])
        assert margin>D('0.0000000019')
        out.append((r['case'],r['tolerance_px'],*v,d,r['B_lower'],margin))
    table('cross_bounds','case px negative_WT SCA3 sum reported protection',out)
    for i in range(2):
        print(GROUPS[i],'2–5, partitions',dp_shapes(i,2,5)[1],'1–5, partitions by singletons',dp_shapes(i,1,5)[1])
if __name__=='__main__':
    check_vectors()
    directions()
