"""A1 V3 reread two archived motor input factorials and pathway contrasts."""
from pathlib import Path
import numpy as np,sys,math,csv,itertools,collections
A=Path(__file__).resolve().parents[2];S=A/'snapshot/spindle_length'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def rows(file):
    with file.open() as f:return list(csv.DictReader(f))
def export(name,data):
    with (out/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,data[0]);w.writeheader();w.writerows(data)
def score(path,goal,origin):
    with np.load(path) as z:a=z['values']
    # Archived time, encoder, horizontal and vertical paw, force and nearest rung.
    t,w,_,x,z,F,_,rod,loaded=a[:,:9].T;dt=t[1]-t[0];assert np.all(np.diff(t)==dt)
    r=792/math.tau;K=16.5
    ang=lambda m:(w+K*(m+1))/r
    support=(F>=.002)&(z>=r*(np.cos(ang(rod))-math.cos(K/r)))
    assert np.array_equal(support,loaded)
    n=int(8/dt)+1;m=int(2/dt)+1
    off=np.where(np.convolve((~support).astype(int),np.ones(n),'valid')==n)[0][0]+n
    for start in np.flatnonzero(support):
        if start>=off and start+m<=len(t) and all(support[start:start+m]) and all(rod[start:start+m]==rod[start]):
            j=start+m-1
            return (int(rod[j]),x[j]+K-r*math.sin(ang(goal)[j]),t[j]-origin)
    raise ValueError(str(path))
def joint(x,y):return x[0]==y[0] and abs(x[1]-y[1])<=1 and abs(x[2]-y[2])<=10
def check(u,v):assert np.allclose(u,v,atol=1e-8,rtol=0),(u,v)
def expected(r):return int(r['first_rung']),float(r['error_mm']),float(r['latency_ms'])
M=S/'nominal_replay';W=S/'wheel_motor/record';P=S/'positive_pathway/record'
d={};nframe=0;nidentity=0
for row in rows(M/'review/replays.csv'):
    p=M/'record'/row['file']
    g,s,a,c=row['grid'],int(row['seed']),float(row['command_mm']),row['donor']
    res=score(p,int(row['target']),float(row['t0_ms']))
    check(res,expected(row))
    d[g,s,a,c,row['mesh']]=res
    if c in ('d000','d111') and row['mesh']=='original':
        arm='native' if c=='d000' else 'nominal'
        f=S/'nominal_target/record'/f'{g}_{s}'/f'{arm}_{a:+g}'/'trace.npz'
        with np.load(f) as x,np.load(p) as y:
            assert np.array_equal(x['values'],y['values'][:,:13]);nframe+=len(x['values']);nidentity+=1
keys=[k[:-1] for k in d if k[-1]=='original']
print('Motor raw records, matches, same-input frames, local passes, n pairs',len(d),nidentity,nframe,sum(joint(d[k+('original',)],d[k+('refined',)]) for k in keys),len(keys))
mat=[]
for row in rows(M/'split_record/matrix.csv'):
    p=M/row['archive']
    res=score(p,int(row['target']),float(row['motion_ms']));check(res,expected(row))
    mat.append(dict(mesh=row['mesh'],donor=row['donor'],rod=res[0],e=res[1],t=res[2],archive=row['archive']))
export('motor_matrix',mat)
wheel={}
for row in rows(W/'branches.csv'):
    g,s,a,b=row['grid'],int(row['seed']),float(row['wheel_mm']),float(row['motor_from_mm'])
    tick='refined' if float(row['physics_ms'])==.03125 else 'original'
    res=score(W/row['signal'],int(row['target']),float(row['td0_ms']))
    check(res,[int(row['first_rung']),float(row['error_mm']),float(row['td1_ms'])-float(row['td0_ms'])])
    wheel[g,s,a,b,tick]=res
wtable=[]
for g,s,a in itertools.product(['base','fine'],[18041,18042],[-1.5,1.5]):
    base,wo,mo,full=[wheel[g,s,x,y,'original'] for x,y in [(0,0),(a,0),(0,a),(a,a)]]
    wtable.append(dict(grid=g,seed=s,cmd=a,sham=base[0],wheel=wo[0],motor=mo[0],both=full[0],wheel_dt=wo[2]-base[2],motor_dt=mo[2]-base[2],both_dt=full[2]-base[2],interaction_t=full[2]+base[2]-wo[2]-mo[2],wheel_same=wo[0]==full[0],wheel_joint=joint(wo,full),motor_same=mo[0]==full[0],motor_joint=joint(mo,full)))
export('wheel_fact',wtable)
print('Wheel',len(wheel),sum(joint(v,wheel[k[:-1]+('refined',)]) for k,v in wheel.items() if k[-1]=='original'),{k:sum(x[k] for x in wtable) for k in ('wheel_same','wheel_joint','motor_same','motor_joint')})
ab={}
for r in rows(P/'trials.csv'):
    ab[r['grid'],r['seed'],r['arm'],float(r['amplitude_mm'])]=[int(r['actual_rung']),float(r['error_mm']),float(r['latency_ms'])]
abtab=[]
for (g,s,arm,cmd),x in ab.items():
    if cmd==0:continue
    y=ab[g,s,arm,0];u=ab[g,s,'native',cmd];v=ab[g,s,'native',0]
    d1=x[1]-y[1]-(u[1]-v[1]); d2=x[2]-y[2]-(u[2]-v[2])
    same=x[0]==u[0] and y[0]==v[0]
    abtab.append(dict(grid=g,seed=s,arm=arm,real=x[0],sham=y[0],native_real=u[0],native_sham=v[0],time_real=x[2],time_sham=y[2],dde=d1,ddt=d2,same_rods=same,joint=same and abs(d1)<=1 and abs(d2)<=10))
export('ablation',abtab)
for arm in sorted(set(x['arm'] for x in abtab)):
    sub=[x for x in abtab if x['arm']==arm]
    print(arm,len(sub),sum(x['same_rods'] for x in sub),sum(x['joint'] for x in sub))
for folder in [P,S/'cycle_timing/record']:
    for k in ['coincidence','phase']:
        subset=[r for r in rows(folder/'paired_timing.csv') if r['contrast']==k]
        print(folder.parent.name,k,sum(r['eligible_for_placement']=='True' for r in subset),len(subset))
