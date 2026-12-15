"""Independent readout from copied double-precision trajectories, no model imports."""
import csv
import json
import sys
import hashlib
import itertools
import traceback
import datetime
import math
from pathlib import Path
import numpy as np

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text())

def save_csv(path, rows):
    with open(path,'x',newline='') as stream:
        out=csv.DictWriter(stream,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)

root=Path('inputs')
record=root/'nominal_target/record'
out=Path(sys.argv[1])
out.mkdir()
start=datetime.datetime.now(datetime.timezone.utc).isoformat()
manifest=record/'raw_manifest.json'
assert sha(manifest)==read(record/'run.json')['output_sha256'][str(manifest.relative_to(root))]
hashes=read(manifest)
radius=16.5*48/(2*math.pi)
apex=-16.5
z0=-radius*math.cos(apex/radius)

def axis(w,n):
    theta=(w+n*16.5-apex)/radius
    return apex+radius*np.sin(theta),z0+radius*np.cos(theta)

def run(grid,seed,arm,amp):
    d=record/f'{grid}_{seed}'/f'{arm}_{amp:+g}'
    for n in ('trial.json','trace.npz'):
        assert sha(d/n)==hashes[str((d/n).relative_to(root))]
    r=read(d/'trial.json')
    assert (r['grid'], r['seed'],r['arm'],r['amplitude_mm'])==(grid,seed,arm,amp)
    assert sha(d/'trace.npz')==r['raw_sha256']['trace.npz']
    with np.load(d/'trace.npz',allow_pickle=False) as archive:
        raw=archive['values']
        v=dict(zip(archive['fields'],raw.T))
    t,w,x,z,force=(v[k] for k in ['t_ms','encoder_mm','paw_x_mm','paw_z_mm','LF_vertical_N'])
    dt={'base':.25,'fine':.125}[grid]
    assert np.all(np.isfinite(raw)) and np.all(np.diff(t)==dt) and t[-1]-t[0]==1000
    assert t[0]==r['td0']['confirm_ms'] and dt==r['exchange_ms']
    near=np.rint((radius*np.arctan2(x-apex,z-z0)+apex-w)/16.5).astype(int)
    rods=near[:,None]+np.arange(-2,3)
    rx,rz=axis(w[:,None],rods)
    d2=np.maximum(np.abs(rx-x[:, None])-2.5,0)**2 + (rz-z[:,None])**2
    idx=(np.arange(len(t)),np.argmin(d2,axis=1))
    rung=rods[idx]
    loaded=(force>=.002)&(z>=rz[idx])
    a0=int(rung[0])
    goal=a0+2
    off,streak,armed=0,0,False
    spans=[]
    for i in range(1,len(t)):
        if not loaded[i]:
            off+=1
            armed=armed or (off-1)*dt>=8
            continue
        off=0
        if not armed: continue
        if not spans or spans[-1][1]!=i-1 or rung[i-1]!=rung[i]:
            spans.append([i,i])
        else:
            spans[-1][1]=i
    def first(dwell):
        return next(((a,b) for a,b in spans if t[b]-t[a]>=dwell),None)
    pair=first(2)
    assert pair is not None, 'Missing first registered support'
    a,b=pair
    conf=a+round(2/dt)
    xgoal=float(axis(w[conf],goal)[0])
    err=float(x[conf]-xgoal)
    hit=bool(rung[a]==goal)
    registered=r['td1']
    ok=(loaded[0] and a0==r['td0']['rung'] and goal==r['target'] and registered is not None
        and t[a]==registered['touch_ms'] and t[conf]==registered['confirm_ms']
        and int(rung[a])==registered['rung'] and hit==(registered['rung']==r['target'])
        and abs(err-r['error_mm'])<=1e-9)
    m8=first(8)
    g8=int(rung[m8[0]]) if m8 else None
    short=t[b]-t[a]<8
    censored=(b==len(t)-1 and short) or (m8 is None and spans and spans[-1][1]==len(t)-1)
    old=delta=None
    if arm=='native':
        trial=root/'task'/grid/f'x64_s{seed}_MP_{amp:+g}mm_49s'
        assert sha(trial/'metrics.json')==read(trial/'run.json')['raw_sha256']['metrics.json']
        old=float(read(trial/'metrics.json')['landing_error_mm'])
        assert math.isfinite(old)
        delta=old-err
    return dict(grid=grid,seed=seed,arm=arm,amp=amp,frames=len(t),rung_mismatch=int((rung!=v['nearest_rung']).sum()),
        load_mismatch=int((loaded!=v['loaded']).sum()),endpoint_ok=bool(ok),start=a0,target=goal,first=int(rung[a]),
        hit=hit,latency_ms=float(t[conf]-t[0]),error_mm=err,abs_diff_archive_mm=abs(err-r['error_mm']),
        first_span_ms=float(t[b]-t[a]),right_censored=bool(censored),min_first_2ms_mN=float(np.min(force[a:conf+1]))*1000,
        mean_first_2ms_mN=float(np.mean(force[a:conf+1]))*1000,max_first_2ms_mN=float(np.max(force[a:conf+1]))*1000,
        short_first=bool(short),next_8ms=g8,hit8=(g8==goal) if m8 else None,
        latency8_ms=float(t[m8[0]]+8-t[0]) if m8 else None,old_metric_mm=old,old_minus_current_mm=delta)

grids=['base','fine']
groups=[18041,18042]
arms=['native','nominal']
amps=[-1.5,0.,1.5]
rows={}
failed=[]
for case in itertools.product(grids,groups,arms,amps):
    try: rows[case]=run(*case)
    except Exception:
        failed.append(dict(case=case,error=traceback.format_exc()))
(out/'failures.json').write_text(json.dumps(failed,indent=2)+'\n')
if rows: save_csv(out/'endpoints.csv',list(rows.values()))
pairs=[]
for s,a,m in itertools.product(groups,arms,amps):
    if not all((g,s,a,m) in rows for g in grids): continue
    u,v=(rows[g,s,a,m] for g in grids)
    same=all(u[k]==v[k] for k in ('start','target','first'))
    dt=v['latency_ms']-u['latency_ms']
    de=v['error_mm']-u['error_mm']
    pairs.append(dict(arm=a,seed=s,amp=m,same=same,delta_ms=dt,delta_mm=de,passed=same and abs(dt)<=10 and abs(de)<=1))
if pairs: save_csv(out/'clock.csv',pairs)
summary=dict(prereg_sha=sha(Path('prereg.md')),script_sha=sha(Path(__file__)),start=start,Python=sys.version,numpy=np.__version__,
    inputs_sha=sha(Path('inputs.sha256')),failed_cases=len(failed),counts={})
for a in arms:
    group=[r for r in rows.values() if r['arm']==a]
    def stats(rs):
        return dict(n=len(rs),short=sum(r['short_first'] for r in rs),censored=sum(r['right_censored'] for r in rs),
             missing8=sum(r['next_8ms'] is None for r in rs),changed8=sum(r['next_8ms'] is not None and r['next_8ms']!=r['first'] for r in rs),
             hit2=sum(r['hit'] for r in rs),hit8=sum(bool(r['hit8']) for r in rs))
    summary['counts'][a]=dict(sham=stats([r for r in group if r['amp']==0]),real=stats([r for r in group if r['amp']!=0]),
        passed_clock=sum(p['passed'] for p in pairs if p['arm']==a))
rs=list(rows.values())
summary['frames']=sum(r['frames'] for r in rs)
summary['mismatches']={k:sum(r[k] for r in rs) for k in ['rung_mismatch','load_mismatch']}
summary['max_err_archive_mm']=max((r['abs_diff_archive_mm'] for r in rs), default=None)
summary['full_agreement']=not failed and len(rs)==24 and all(r['endpoint_ok'] for r in rs) and not any(summary['mismatches'].values()) and len(pairs)==12 and not any(p['passed'] for p in pairs)
diff=[abs(r['old_minus_current_mm']) for r in rs if r['arm']=='native']
summary['old_metrics']=dict(n=len(diff),over_1mm=sum(e>1 for e in diff),max_mm=max(diff,default=None))
summary['end']=datetime.datetime.now(datetime.timezone.utc).isoformat()
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
