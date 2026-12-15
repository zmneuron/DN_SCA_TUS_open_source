"""A1 V0-V2, standalone offline analysis. No imports from project."""
from pathlib import Path
import csv,sys,hashlib,json,itertools,math,statistics as st
import numpy as np
A=Path(__file__).resolve().parents[2]
S=A/'snapshot/spindle_length'
N=S/'nominal_target/record'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results'
out.mkdir(parents=True,exist_ok=True)
def rd(p):return json.loads(p.read_text())
def export(name,rows):
    with (out/(name+'.csv')).open('w',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
def flat(obj):
    if hasattr(obj,'item'):return obj.item()
    raise TypeError(str(obj))
def fingerprint(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()
def runlength(x):
    cuts=np.r_[0,1+np.nonzero(x[:-1]!=x[1:])[0],len(x)]
    return list(zip(cuts[:-1],cuts[1:]))
def support(t,loaded,rod,dwell,empty):
    # Separate contiguous unloading runs and contiguous same-rod support runs.
    off=next((b for a,b in runlength(loaded) if not loaded[a] and t[b-1]-t[a]>=empty),len(t))
    label=np.where(loaded,rod,-9999)
    for a,b in runlength(label):
        if a>=off and loaded[a] and t[b-1]-t[a]>=dwell:
            return int(a),int(np.searchsorted(t,t[a]+dwell))
    return None
def readtrace(f):
    with np.load(f/'trace.npz',allow_pickle=False) as z:
        return dict(zip(z['fields'].tolist(),z['values'].T))
def check(x,y):
    if not np.isclose(float(x),float(y),atol=1.e-8,rtol=0):raise ValueError((x,y))
if not __debug__:raise RuntimeError('Disable -O')
manifests=[]
for ref in [N/'raw_manifest.json',S/'results/batch/raw_manifest.json']:
    for rel,h in rd(ref).items():
        p=S/rel
        obs=fingerprint(p) if p.is_file() else 'MISSING'
        manifests.append(dict(manifest=str(ref.relative_to(S)),file=rel,expected=h,actual=obs,match=h==obs))
export('manifests',manifests)
print('Files checked',len(manifests),'failures',sum(not r['match'] for r in manifests))
task=rd(S/'data/task_protocol.json')
body=rd(S/'parent_source/parent_source/inherited/inputs/model/body_parameters.json')['values']
config=rd(N/'resolved_config.json')['model']
setup=rd(S/'data/apparatus.json')['observed']
pitch=setup['pitch_mm']; count=setup['rungs']; R=pitch*count/(2*math.pi)
shift=-body['fore_hind_spacing_m']*500
def axis(wheel,k):
    angle=(wheel+k*pitch-shift)/R
    return shift+R*np.sin(angle),R*np.cos(angle)-R*np.cos(shift/R)
def contact(x):
    # 48 numbered identities near the top on each frame, choose pad-to-axis distance.
    w=x['encoder_mm']; xmid=x['paw_x_mm']; zmid=x['paw_z_mm']
    rod=np.empty(len(w),int); dz=np.zeros(len(w)); best=np.full(len(w),np.inf)
    center=np.floor(-w/pitch+.5).astype(int)
    for step in range(-count//2,count//2):
        k=center+step; X,Z=axis(w,k)
        d=np.maximum(0.,abs(X-xmid)-1000*body['pad_half_flat_m'])**2+(Z-zmid)**2
        ix=d<best; rod[ix]=k[ix]; dz[ix]=zmid[ix]-Z[ix]; best[ix]=d[ix]
    pos=x['LF_vertical_N']>=body['load_threshold_N']
    return rod,pos&(dz>=0),pos,dz
arms=['native','nominal'];grids=['base','fine'];seeds=[18041,18042];amps=[0,-1.5,1.5]
truth=list(csv.DictReader((N/'trials.csv').open()))
idx={(r['arm'],r['grid'],int(r['seed']),float(r['amplitude_mm'])):r for r in truth}
assert len(idx)==len(truth)==24 and task['target_stride_rungs']==config['score_advance']==2
raw={};pairs={}; start={}; rawcue=[]
for key in itertools.product(arms,grids,seeds,amps):
    arm,g,s,a=key
    f=N/f'{g}_{s}'/f'{arm}_{a:+g}';x=readtrace(f)
    t=x['t_ms'];dt=t[1]-t[0]
    assert np.isfinite(np.array(list(x.values()))).all() and np.all(np.diff(t)==dt)
    assert t[-1]-t[0]==task['outcome_horizon_ms']
    if (g,s) not in start:start[g,s]=[v[0] for v in x.values()]
    assert start[g,s]==[v[0] for v in x.values()]
    w=x['encoder_mm']; rod,loaded,force,dz=contact(x)
    assert np.array_equal(x['nearest_rung'],rod) and np.array_equal(x['loaded'],loaded)
    j0=int(rod[0]); goal=j0+task['target_stride_rungs']; X,Z=axis(w,goal)
    event=support(t,loaded,rod,task['minimum_load_dwell_ms'],task['minimum_unloaded_ms'])
    force_event=support(t,force,rod,task['minimum_load_dwell_ms'],task['minimum_unloaded_ms'])
    if not event:
        (out/'timeout.txt').open('a').write(str(key)+'\n')
        raise RuntimeError('Observed a timeout not reported in the all-loaded archive')
    i,j=event; check(t[j]-t[i],2); latency=t[j]-t[0];err=x['paw_x_mm'][j]-X[j]
    q=idx[key]; expected=(int(q['start_rung']),int(q['target']),int(q['first_rung']),q['hit']=='True',q['reloaded']=='True')
    assert (j0,goal,rod[j],rod[j]==goal,True)==expected
    for value,name in [(latency,'latency_ms'),(err,'error_mm'),(t[0],'td0_ms'),(x['paw_x_mm'][j]-x['paw_x_mm'][0],'foot_displacement_mm'),(X[j]-X[0],'target_displacement_mm')]:check(value,q[name])
    with np.load(f/'target_input.npz') as z:b=z['values']
    h=np.searchsorted(t,b[:,1])
    lag=b[:,0]-b[:,1]
    assert (lag==config['delay_ms']).all() and (t[h]==b[:,1]).all()
    np.testing.assert_allclose(w[h],b[:,2],atol=1e-10,rtol=0)
    est=w[0]-task['nominal_speed_mm_s']*(b[:,1]-t[0])/1000.
    np.testing.assert_allclose(est,b[:,3],atol=1e-10,rtol=0)
    assert np.array_equal(b[:,4],b[:,2 if arm=='native' else 3])
    rawcue.append(dict(arm=arm,grid=g,seed=s,cmd=a,n=len(b),source_lag_min_ms=min(lag),source_lag_max_ms=max(lag),max_reference_discrepancy_mm=np.max(abs(b[:,3]-b[:,2])),selected_physical=bool(np.array_equal(b[:,2],b[:,4])),selected_nominal=bool(np.array_equal(b[:,3],b[:,4]))))
    if not a:sham=(x,X,j,b)
    dw=w-sham[0]['encoder_mm'];changed=np.nonzero(dw)[0];assert bool(len(changed))==bool(a)
    if a:check(t[changed[0]],q['first_motion_ms'])
    first=int(rod[j])
    meta=dict(arm=arm,grid=g,seed=s,cmd=a)
    raw[key]=dict(**meta,n=len(t),td0=t[0],start=j0,target=goal,first=first,adv=first-j0,hit=first==goal,err=err,lat=latency,reach0=X[0]-x['paw_x_mm'][0],reach_at_confirm=X[j]-x['paw_x_mm'][0],abs_mm=abs(err),first_touch=t[i]-t[0],ms_from_motion=t[j]-t[changed[0]] if a else None,below_samples=int(sum(force&~loaded)),force_changes=force_event!=event,threshold_only_ms=t[force_event[1]]-t[0],threshold_only_rod=int(rod[force_event[1]]),height_at_force_mm=dz[force_event[1]],max_abs_enc_delta=np.max(abs(dw)),signed_peak_delta=dw[np.argmax(abs(dw))],enc_at_confirmation_delta=dw[j],enc_at_end_delta=dw[-1],d_first_encoder=dw[changed[0]] if a else None)
    if not a:continue
    base=raw[arm,g,s,0]
    fixed=sham[0]['paw_x_mm'][sham[2]]-X[sham[2]]
    de=err-base['err'];dl=latency-base['lat'];dr=first-base['first']
    pair=lambda e:dr==0 and abs(e)<=1 and abs(dl)<=10
    diff=np.flatnonzero(b[:,5]!=sham[3][:,5])
    pairs[key]=dict(**meta,sham=base['first'],real=first,delta_rung=dr,sham_hit=base['hit'],real_hit=first==goal,delta_hit=int(first==goal)-int(base['hit']),delta_e=de,delta_t=dl,geom_pred=fixed,geom_resid=err-fixed,joint_sham=pair(de),joint_geom=pair(err-fixed),phase_first_ms=b[diff[0],0]-t[0] if len(diff) else None)
export('landing',list(raw.values()));export('pairs',list(pairs.values()));export('cue',rawcue)
clocks=[];effect=[];summary={}
for arm in arms:
    r=[v for v in raw.values() if v['arm']==arm];p=[v for v in pairs.values() if v['arm']==arm]
    for s,a in itertools.product(seeds,amps):
        x,y=[raw[arm,g,s,a] for g in grids];de=y['err']-x['err'];dl=y['lat']-x['lat']
        same=x['start']==y['start'] and x['first']==y['first'];rel=x['adv']==y['adv']
        clocks.append(dict(arm=arm,seed=s,cmd=a,td0_fine_minus_base=y['td0']-x['td0'],same_rod=same,same_stride=rel,de=de,dt=dl,strict=same and abs(de)<=1 and abs(dl)<=10,relative=rel and abs(de)<=1 and abs(dl)<=10))
        if not a:continue
        x,y=[pairs[arm,g,s,a] for g in grids]
        dr=y['delta_rung']-x['delta_rung'];de=y['delta_e']-x['delta_e'];dl=y['delta_t']-x['delta_t']
        effect.append(dict(arm=arm,seed=s,cmd=a,ddr=dr,dde=de,ddt=dl,joint=dr==0 and abs(de)<=1 and abs(dl)<=10,same_e_sign=np.sign(x['delta_e'])==np.sign(y['delta_e']),same_t_sign=np.sign(x['delta_t'])==np.sign(y['delta_t'])))
    summary[arm]=dict(n=len(r),hits=sum(v['hit'] for v in r),dist_by_clock={g:st.median(v['abs_mm'] for v in r if v['grid']==g) for g in grids},real_hits=sum(v['real_hit'] for v in p),sham_copied_hits=sum(v['sham_hit'] for v in p),same_as_sham=sum(v['delta_rung']==0 for v in p),joint_sham=sum(v['joint_sham'] for v in p),joint_geom=sum(v['joint_geom'] for v in p),med_abs_resid_sham_mm=st.median(abs(v['delta_e']) for v in p),med_abs_resid_geom_mm=st.median(abs(v['geom_resid']) for v in p),med_abs_latency_ms=st.median(abs(v['delta_t']) for v in p),full_clock=sum(v['strict'] for v in clocks if v['arm']==arm),relative_clock=sum(v['relative'] for v in clocks if v['arm']==arm),effects_clock=sum(v['joint'] for v in effect if v['arm']==arm),cue_blocks=sum(v['n'] for v in rawcue if v['arm']==arm),n_samples=sum(v['n'] for v in r))
export('clocks',clocks);export('effects',effect)
print(json.dumps(summary,default=flat,indent=2))
(out/'summary.json').write_text(json.dumps(summary,default=flat,indent=2)+'\n')
