from probe import rule, clamp, exact, Q, save, neural
from itertools import groupby,product
from collections import Counter
from pathlib import Path
from math import sqrt,nextafter,inf,isfinite
import sys,csv

branches=('retained_span','total_below','max_consecutive','both_flanks')
reason={'unstable or contaminated pre-window baseline':'baseline',
'unresolved adjacent threshold runs':'gap','right-censored event at measurement boundary':'censored'}
def oracle(trace,r,hz):
    b=sorted(map(exact,trace[:r.baseline_samples]))
    med=(b[(len(b)-1)//2]+b[len(b)//2])/2
    t=exact(r.threshold_pA)
    if any(abs(x-med)>=t for x in b): return dict.fromkeys(branches,'baseline'),None
    v=list(map(exact,trace[len(b):]))
    y=[x-med for x in v]
    hot=[r.polarity*x>=t for x in y]
    runs=[]
    for key,group in groupby(range(len(v)),key=hot.__getitem__):
        seq=list(group)
        if key and seq[-1]+1<len(v): runs.append((seq[0],seq[-1]+1))
    keep=[(a,z) for a,z in runs if z-a>=r.min_width_samples]
    discarded=[dict(start_index=a,stop_index=z) for a,z in runs if z-a<r.min_width_samples]
    gaps=[]
    for (_,z),(a,_) in zip(keep,keep[1:]):
        gap=hot[z:a]
        totals=[len(list(g)) for h,g in groupby(gap) if not h]
        gaps.append((len(gap),sum(totals),max(totals),min(totals[0],totals[-1])))
    status={name:'gap' if any(g[k]<r.min_gap_samples for g in gaps) else 'censored' if hot[-1] else 'accepted'
           for k,name in enumerate(branches)}
    if status[branches[0]]!='accepted': return status,None
    dt=1000/exact(hz)
    events=[]
    for a,z in keep:
        run=y[a:z]
        oriented=[r.polarity*x for x in run]
        p=a+oriented.index(max(oriented))
        s=sum(run)
        events.append(dict(start_index=a,stop_index=z,first_peak_index=p,start_ms=a*dt,stop_ms=z*dt,peak_pA=y[p],
                           sample_sum_pA=s,signed_pA_ms=s*dt,absolute_pC=abs(s)/exact(hz)))
    count=len(events)
    cv=None
    if count>=3:
        intervals=[b-a for (a,_),(b,_) in zip(keep,keep[1:])]
        m=Q(sum(intervals),len(intervals))
        cv=sqrt(sum((x-m)**2 for x in intervals)/(len(intervals)-1))/float(m)
    f=dict(event_rate=count*exact(hz)/len(v),mean_abs_peak=sum(abs(x['peak_pA']) for x in events)/count if count else None,
           mean_abs_charge=sum(x['absolute_pC'] for x in events)/count if count else None,iei_cv=cv)
    return status,dict(events=events,features=f,discarded_short=discarded,event_count=count,baseline_pA=med,baseline_samples=len(b),
        analysis_samples=len(v),duration_ms=len(v)*dt,signed_total_raw_pA_ms=sum(v)*dt,
        signed_total_centered_pA_ms=sum(y)*dt,full_event_area_verified=False,anatomical_origin=None)
def compare(expected,actual,path=''):
    dif=[]
    if type(expected)==dict:
        for k,v in expected.items():
            dif+=compare(v,actual[k],path+'.'+k)
    elif type(expected)==list:
        if len(expected)!=len(actual): dif.append(path+'.length')
        for j,(a,b) in enumerate(zip(expected,actual)): dif+=compare(a,b,path+str(j))
    elif expected is None or type(expected) in (bool,int):
        if type(actual)!=type(expected) or actual!=expected: dif.append(path)
    elif not isfinite(actual) or abs(float(expected)-actual)>1e-10:
        dif.append(path)
    return dif
def probe_one(trace,r,hz):
    flags,ref=oracle(trace,r,hz)
    try:
        observed=clamp.detect(trace,r,hz)
        actual='accepted'
    except ValueError as exc:
        observed=None
        actual=reason[str(exc)]
    mismatch=['status'] if flags['retained_span']!=actual else compare(ref,observed) if observed else []
    return dict(trace=trace,polarity=r.polarity,width=r.min_width_samples,gap=r.min_gap_samples,hz=hz,expected=flags,actual=actual,
                mismatches=mismatch,audit=observed)
def named():
    variants={
        'reference':[10,11,0,0,0,13,13,0], 'below':[9.99,9.99,0], 'singleton':[10,0], 'width_eq':[10,10,0],
        'gap_lt':[10,10,0,0,10,10,0],'gap_eq':[10,10,0,0,0,10,10,0], 'gap_island':[10,10,0,11,0,10,10,0],
        'gap_two_one':[10,10,0,0,11,0,10,10,0], 'gap_three_one':[10,10,0,0,0,11,0,10,10,0],
        'gap_three_three':[10,10,0,0,0,11,0,0,0,10,10,0], 'gap_multiple':[10,10,0,11,0,11,0,10,10,0],
        'opposite':[-15,-16,0], 'biphasic':[10,11,5,-20,-10,0], 'censored_short':[0,10],
        'censored_full':[0,10,11], 'silent':[0,0,0], 'iei':[10,11]+[0]*3+[15,11]+[0]*6+[10,10,0],
        'width_short_tail':[12,12,0,0,11,0], 'peak_tie':[10,12,12,0]}
    for sign in (1,-1):
        r=rule(sign)
        for k,data in variants.items():
            arr=[0]*4+[x*sign for x in data]
            yield f'{k}_{sign}',probe_one(arr,r,2000.)
        for center in (Q('6.45'),Q('-6.45')):
            base=[float(center+Q(i,100)) for i in [-15,-5,5,25]]
            arr=[float(center+x*sign) for x in variants['reference']]
            yield f'offset_{sign}_{center}',probe_one(base+arr,r,2000.)
            cut=float(center+sign*10)
            for side in (-1,0,1):
                x=nextafter(cut,sign*inf*side) if side else cut
                yield f'edge_{sign}_{center}_{side}',probe_one(base+[x,x,float(center)],r,2000.)
        for voltage in (10,-10,nextafter(10,0)):
            yield f'contamination_{sign}_{voltage}',probe_one([0.,0.,0.,voltage,0.,0.],r,2000.)
        for hz in (1000.,2000.,4000.,44100.):
            yield f'rate_{sign}_{hz}',probe_one([0]*4+[sign*x for x in variants['reference']],r,hz)
def main(dest):
    cases=dict(named())
    save(dest/'named.json',cases)
    totals,alts=Counter(),Counter()
    mismatch=[]
    errors=[k for k,v in cases.items() if v['mismatches']]
    with (dest/'enumeration.csv').open('w') as fh:
        w=csv.writer(fh,lineterminator='\n')
        w.writerow(['polarity','width','gap','binary_prefix','extra_zero','implementation',*branches,'event_count','short_count','disagreement'])
        for sign,width,gap in product([-1,1],[1,2,3],[1,2,3,4]):
            r=rule(sign,width,gap)
            for length in range(1,9):
                for bits in product([0,1],repeat=length):
                    for closed in (False,True):
                        arr=[0]*4+[b*sign*10 for b in bits]+[0]*closed
                        x=probe_one(arr,r,2000.)
                        if x['mismatches']: mismatch.append(x)
                        flags=x['expected']
                        counts=['',''] if not x['audit'] else [x['audit']['event_count'],len(x['audit']['discarded_short'])]
                        totals[x['actual']]+=1
                        for k in branches:
                            if (flags[k]=='accepted')!=(x['actual']=='accepted'): alts[k]+=1
                        w.writerow([sign,width,gap,''.join(map(str,bits)),int(closed),x['actual'],*flags.values(),*counts,'|'.join(x['mismatches'])])
    assert not neural._library.cache_info().currsize
    out=dict(mismatches=mismatch,enumerated=sum(totals.values()),status=dict(totals),different_acceptance={k:alts[k] for k in branches},
             named=len(cases),named_mismatches=errors,backend_calls=neural._library.cache_info().misses)
    save(dest/'morphology.json',out)
    print(out if not mismatch else len(mismatch))
    return int(bool(errors or mismatch))
if __name__=='__main__':sys.exit(main(Path(sys.argv[1]).resolve()))
