"""Counterexample with identical in-window drive. Scalar alpha arithmetic only."""
import csv, math, pathlib, sys
from itertools import accumulate
from fractions import Fraction as Q
base=pathlib.Path(sys.argv[1])
with (base/'gates.csv').open() as f:gates=list(csv.DictReader(f))
with (base/'targets.csv').open() as f:constants=sorted({float(t['tau_ex_ms']) for t in csv.DictReader(f)})
rows=[]
for step in ['0.1','0.05','0.025']:
    dt=Q(step); start=Q('120.5')/dt; end=Q(180)/dt
    assert start.denominator==end.denominator==1
    lo=int(start); hi=int(end)
    schedules={}
    for row in (r for r in gates if r['grid_ms']==step):
        period=int(Q(row['period_ms'])/dt); width=int(Q(row['width_ms'])/dt)
        first=int(Q(20)/dt); last=int(Q(160)/dt)
        ticks=[t for t in range(1,hi+1) if first<=t-1<last and (t-1-first)%period<width]
        assert len(ticks)==int(row['positive_bins']) and ticks[-1]<hi
        schedules[row['recipe']]=ticks
    a,b=schedules['A'],schedules['B']
    now=[t for t in a if t>=lo]
    assert [t for t in b if t>=lo]==now and set(a)!=set(b)
    before=[t for t in a if t<lo],[t for t in b if t<lo]
    assert len(before[0])==len(before[1])
    for tau in constants:
        h=float(dt)
        pure=[math.e*(age*h/tau)*math.exp(-age*h/tau)*h*(h/120) for age in range(1,hi+1)]
        # Reverse sums for each singleton alpha response, independent of review.py.
        tail=list(accumulate(reversed(pure),initial=0.0))[::-1]
        def area(events):
            return math.fsum(tail[max(0,lo-t)]-tail[hi-t] for t in events)
        A,B=area(a),area(b)
        histA,histB=map(area,before)
        same=area(now)
        assert max(abs(A-histA-same),abs(B-histB-same),abs((B-A)-(histB-histA)))<1e-10
        if tau==1: assert abs(B-A)>1e-3
        rows.append(dict(grid_ms=step,tau_ms=tau,start_ms='120.5',stop_ms=180,both_first_tick=now[0],both_last_tick=now[-1],
            both_positive_bins=len(now),both_peak_sum=dt*len(now)/120,both_pre_window_peak_sum=dt*len(before[0])/120,
            identical_tick_lists=True,within_both=same,before_A=histA,before_B=histB,total_A=A,total_B=B,
            B_minus_A=B-A,history_difference=histB-histA))
with open(sys.argv[2],'x',newline='') as f:
    out=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
    out.writeheader();out.writerows(rows)
print('completed',len(rows),'schedules verified, joint within-window contribution, two earlier alpha histories')
