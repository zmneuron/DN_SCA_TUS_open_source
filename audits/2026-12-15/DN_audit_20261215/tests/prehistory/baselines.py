"""A12. Only pre-dispatch data construct predictions. Existing scored outcomes are known to the reviewer."""
import sys, json, itertools, csv, math, statistics
from pathlib import Path
import numpy as np
A=Path(__file__).resolve().parents[2]; S=A/'snapshot/spindle_length';N=S/'nominal_target/record'
out=Path(sys.argv[1]);out.mkdir(exist_ok=False,parents=True)
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(name,data):
    with (out/(name+'.csv')).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def cfg(path):return json.loads(path.read_text())
if not __debug__:raise RuntimeError('use assertions')
protocol=cfg(S/'data/task_protocol.json');config=cfg(S/'native_config.json')
body=cfg(S/'parent_source/parent_source/inherited/inputs/model/body_parameters.json')['values']
p=protocol['rung_pitch_mm'];v=protocol['nominal_speed_mm_s']/1000; stride=config['natural_stride_arc_mm']
r=p*config['rotating_rung_count']/(2*math.pi);c=-500*body['fore_hind_spacing_m']
def axis(w,k):return c+r*math.sin((w+p*k-c)/r)
cond=list(itertools.product(['base','fine'],[18041,18042]))
# Construct and persist all four forecasts before comparing them to the scored endpoints.
pred={}; history={}; details=[]
for row in rows(S/'results/batch/trials.csv'):
    key=row['grid'],int(row['seed']);t0=float(row['td0_t_ms'])
    with np.load(S/row['raw_folder']/'exact_contacts.npz') as z:
        assert list(z['fields'][:4])==['confirm_ms','rung','LF_x_mm','wheel_mm']
        events=z['confirmations'][:,:4]
    prior=events[events[:,0]<=t0][-4:]
    assert len(prior)==4 and prior[-1,0]==t0 and np.all(np.diff(prior[:,0])>0)
    if key in history:assert np.array_equal(history[key],prior)
    history[key]=prior
assert set(history)==set(cond)
for g,s in cond:
    t,k,x,w=history[g,s].T
    q=float(np.median(k*p+w));xbar=float(np.median(x))
    for method,lat in [('B1',stride/v),('B2',float(np.median(np.diff(t))))]:
        w1=w[-1]-v*lat; rod=math.floor((q-w1)/p+.5)
        adv=rod-int(k[-1]);goal=int(k[-1])+protocol['target_stride_rungs']
        ep=xbar-axis(w1,goal)
        pred[g,s,method]=(rod,adv,ep,lat)
        details.append(dict(grid=g,seed=s,method=method,last4=' '.join(str(int(z)) for z in k),
               intervals_ms=' '.join(str(z) for z in np.diff(t)),habitual_x_mm=xbar,habitual_arc_mm=q,td0=t[-1],w0=w[-1],start=int(k[-1]),goal=goal,
               forecast_wheel=w1,forecast_rod=rod,forecast_advance=adv,forecast_error=ep,forecast_latency=lat,within_horizon=lat<=1000))
save('predictions',details)
def bouts(trace):
    # Uses the observer flags independently checked by tests/main/landing.py.
    t=trace[:,0];label=np.where(trace[:,8]>0,trace[:,7],-100000)
    runs=np.r_[0,np.flatnonzero(np.diff(label)!=0)+1,len(t)]
    waiting=False
    for lo,hi in zip(runs[:-1],runs[1:]):
        duration=t[hi-1]-t[lo]
        if label[lo]==-100000:
            if duration>=8:waiting=True
        elif waiting and duration>=2:
            ind=int(np.searchsorted(t,t[lo]+2))
            assert ind<hi
            yield int(label[lo]),ind,float(t[lo]-t[0]),float(t[ind]-t[0]),float(duration),hi==len(t)
            waiting=False
scores=[];episodes=[];events=[]
for row in rows((Path(sys.argv[2]) if len(sys.argv)>2 else A/'tests/main/results')/'landing.csv'):
    arm,g,s,a=row['arm'],row['grid'],int(row['seed']),float(row['cmd'])
    key=dict(arm=arm,grid=g,seed=s,cmd=a)
    f=N/f'{g}_{s}'/f'{arm}_{a:+g}'/'trace.npz'
    with np.load(f) as data:
        u=data['values']; assert list(data['fields'][:9])==['t_ms','encoder_mm','encoder_mm_s','paw_x_mm','paw_z_mm','LF_vertical_N','LF_shear_N','nearest_rung','loaded']
    assert u[0,0]==history[g,s][-1,0] and u[-1,0]-u[0,0]==1000
    records=list(bouts(u));rods=[d[0] for d in records]
    first,j,touch,lat,duration,cens=records[0];goal=int(row['target'])
    error=u[j,3]-axis(u[j,1],goal)
    assert first==int(row['first']) and abs(lat-float(row['lat']))<1e-8 and abs(error-float(row['err']))<1e-8
    for i,(rod,idx,lo,when,dwell,end) in enumerate(records):
        events.append(dict(**key,seq=i+1,rung=rod,touch_ms=lo,confirm_ms=when,duration_lower_ms=dwell,right_censored=end,goal=goal,reached=rod==goal))
    episodes.append(dict(**key,start=int(row['start']),goal=goal,first=first,hit=first==goal,first_lower_ms=duration,censored=cens,
         under10ms=duration<10 and not cens,any_goal=goal in rods,later_goal_after_miss=first!=goal and goal in rods[1:],
         repeat_first=first in rods[1:],any_repeat=len(rods)!=len(set(rods)),n=len(rods),sequence=' '.join(map(str,rods))))
    for method in ('B1','B2'):
        rod,ad,ep,t=pred[g,s,method]
        same=rod==first and t<=1000;de=ep-error;dt=t-lat
        scores.append(dict(**key,method=method,predicted=rod,forecast_advance=ad,observed=first,same=same,
                de=de,dt=dt,err_pass=abs(de)<=1,time_pass=abs(dt)<=10,joint=same and abs(de)<=1 and abs(dt)<=10))
assert len(episodes)==24 and len(scores)==48
save('event_series',events);save('episodes',episodes);save('scores',scores)
for arm in ('native','nominal'):
    a=[z for z in episodes if z['arm']==arm]
    print(arm,len(a),'duration range',min(z['first_lower_ms'] for z in a),max(z['first_lower_ms'] for z in a),'n events',min(z['n'] for z in a),max(z['n'] for z in a))
    print({k:sum(q[k] for q in a) for k in ('censored','under10ms','hit','any_goal','later_goal_after_miss','repeat_first','any_repeat')})
    for method in ('B1','B2'):
        b=[z for z in scores if z['arm']==arm and z['method']==method]
        print(arm,method,{k:sum(q[k] for q in b) for k in ('same','err_pass','time_pass','joint')},{k:statistics.median(abs(q[k]) for q in b) for k in ('de','dt')})
