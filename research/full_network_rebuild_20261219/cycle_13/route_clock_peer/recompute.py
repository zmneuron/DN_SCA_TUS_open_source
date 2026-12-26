"""Read fixed blobs and compare synthetic inputs only. No project Python imports."""
import ast, csv, hashlib, io, json, math, os, struct, subprocess, sys, zipfile
from fractions import Fraction as F
from pathlib import Path
import numpy as np

BASE=Path('/root/work/DN_SCA_TUS_full_network_rebuild')
OUT=Path(__file__).resolve().parent
REV='3d945b3928fa2b995f8cb4d877cf72c10fa6e84f'
SRC='src/dn_sca_tus/full_network/'
ROOT='research/full_network_rebuild_20261219/'
GRID='cycle_13/route_grid_01'
DELAY='cycle_13/route_delay_01'
LEG='cycle_02/lat_v2'
EARLY=ROOT+'cycle_04/routes_01/protocol.json'
GRIDPY='scripts/research/audit_network_route_grid.py'
HISTPY='scripts/research/audit_network_route_history.py'
SOURCE=[SRC+x for x in ['runner.py','route_controls.py','motor.py','tus.py','backend/neural.py',
                        'backend/neural_kernel.c','backend/neural_parameters.json']]+[HISTPY,GRIDPY,EARLY]
DIGESTS={GRID:'117e1b92f28ce3595d7f71c428f927a06607e3148981531cc6ab5dcb25b3a5b4',
         DELAY:'c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382',
         LEG:'2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def check(ok,*msg):
    if not ok: raise ValueError(msg)
def git(*args):
    return subprocess.check_output(['git',*args],cwd=BASE)
def save(filename,d):
    (OUT/filename).write_text(json.dumps(d,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n')
def table(filename,rows):
    with (OUT/filename).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def literals(b,names):
    return {a.targets[0].id:ast.literal_eval(a.value) for a in ast.parse(b).body if isinstance(a,ast.Assign)
            and isinstance(a.targets[0],ast.Name) and a.targets[0].id in names}
files={}
def read(p,expected=None):
    b=git('cat-file','blob',REV+':'+p)
    rec={'sha256':sha(b),'bytes':len(b)}
    files[p]=rec
    if expected is not None: check(rec==expected,p,'archive index mismatch',rec,expected)
    return b
check(git('rev-parse','--verify',REV+'^{commit}').decode().strip()==REV,'commit')
indices={}
for name,code in DIGESTS.items():
    b=read(ROOT+name+'/sha256.json')
    check(sha(b)==code,'index',name)
    indices[name]=json.loads(b)
def archived(name,p):
    return read(ROOT+name+'/'+p,indices[name][p])
design=json.loads(archived(GRID,'design.json'))
history=json.loads(archived(DELAY,'configuration.json'))
src={p:read(p) for p in SOURCE}
for d in [design,history]:
    for p in SOURCE:
        if p==GRIDPY and d is history: continue
        check(d['source_sha256'][p]==sha(src[p]),'recorded source',p)
    check((d['seed'],d['mode'],d['prefix_ms'])==(20261219,'MP',2000),'fixture')
check(design['stop_ms']==2180 and (history['start_ms'],history['duration_ms'],history['solver'])==
    (2120.5,2180,'euler'),'clock config')
check(literals(src[GRIDPY],('METHODS','STEPS','ARMS'))==dict(
    METHODS=('euler','exponential_midpoint'),STEPS=(100,50,25),ARMS=('sham','direct','mf')),'grid literals')
check(literals(src[HISTPY],('DURATION','START','SEED'))==dict(DURATION=180,START=120.5,SEED=20261219),'history literals')
check(literals(src[SRC+'tus.py'],['REFERENCE_MS'])==dict(REFERENCE_MS=0.5),'reference')
route_cfg={'direct':['direct_lcn','Lat_E_L',1,'A'],'mf':['sensory_auditory','MF_L',1,'A'],'sham':['sham',None,0,None]}
check(all(history['cases'][k]==v for k,v in route_cfg.items()),'history targets')
early=json.loads(src[EARLY])['cases']['direct']
check(early==['direct_lcn','Lat_E_L',500,1e-5,480],early)
backend=literals(src[SRC+'backend/neural.py'],['POPULATIONS','PORTS','MEMBRANE_SOLVERS'])
check(backend['PORTS'][0]=='EX' and backend['MEMBRANE_SOLVERS']==('euler','exponential_midpoint'),'backend')
par=json.loads(src[SRC+'backend/neural_parameters.json'])
gids={None:np.array([],dtype='<i4')}
pos=0
for pop in backend['POPULATIONS']:
    n=par['populations'][pop][0]
    gids[pop]=np.arange(pos,pos+n,dtype='<i4')
    pos+=n
check(pos==2576,'GID mapping')
paths={**par['scaffold_paths'],**par['new_paths']}
lags={k:int(F(str(v[4]))*1000) for k,v in paths.items()}
refs={g:int(F(str(par['populations'][g][6]))*1000) for g in backend['POPULATIONS'] if g not in ('Ia','Skin')}
for k,t in lags.items(): check(t==F(str(paths[k][4]))*1000 and t%100==0,k,'delay')
for k,t in refs.items(): check(t==F(str(par['populations'][k][6]))*1000 and t%100==0,k,'refractory')
def zero_digest(n):
    return sha(bytes(n*29*8))
prf=F('12.5')
duty=F('0.75')
period=1_000_000/prf
width=period*duty
check((period,width)==(80000,60000),'gate')
on=2_020_000
stop=2_160_000
pulses=[(k,min(k+int(width),stop)) for k in range(on,stop,int(period))]
nominal=F(str(early[2]))*F(str(early[3]))
def synthetic(arm,h):
    # Right-edge impulse sequence from a physical interval partition, without the project's cumulative clock.
    if arm=='sham': return np.array([],dtype='<i4'),0.0
    check(all(a%h==b%h==0 for a,b in pulses),'grid alignment')
    ticks=np.concatenate([np.arange(a//h+1,b//h+1,dtype='<i4') for a,b in pulses])
    return ticks,float(nominal*h/500)
def tick_hash(ticks,w):
    return hashlib.sha256(b''.join(struct.pack('<qd',int(t),w) for t in ticks))
def equal_fields(d,expected,label):
    for k,v in expected.items():
        check(k in d and d[k]==v,label,k,d.get(k,'missing'),v)
def expected_source(s,h,a):
    if s!='euler': return None
    if h==100: return DELAY+'/100_'+a
    if a=='sham': return LEG+f'/intact_rest_20261219_{h/1000}_5000.npz'
    return None
rows=[]
identity=None
digests={}
commands={}
legacy_metadata={}
loaded=0
for r in design['rows']:
    s,h,a=r['solver'],r['step_us'],r['arm']
    tag=f'{s}_{h:03d}_{a}'
    check((s,h,a) not in digests and r['tag']==tag and r['source']==expected_source(s,h,a),tag,'design')
    route,target,mult,recipe=route_cfg[a]
    active=a!='sham'
    group=GRID if r['source'] is None else (DELAY if h==100 else LEG)
    sub=tag if group==GRID else r['source'][len(group)+1:]
    old=group==LEG
    if old:
        wrapper=json.loads(archived(group,sub[:-4]+'.json'))
        equal_fields(wrapper,dict(key='intact',driven=False),tag)
        rec=wrapper['receipt']
        with zipfile.ZipFile(io.BytesIO(archived(group,sub))) as z:
            check(not any(x.startswith('call_') for x in z.namelist()),'unexpected call log',tag)
        legacy_metadata[tag]={'source_sha256':wrapper['source_sha256'],'native_call_arrays':False,
                              'membrane_solver_in_receipt':rec.get('numerics',{}).get('membrane_solver')}
    else:
        rec=json.loads(archived(group,sub+'/receipt.json'))
    duration=5000 if old else 2180
    equal_fields(rec,dict(seed=20261219,mode='MP',dt_ms=h/1000,exchange_ms=.5,duration_ms=duration,
                 tus_route=route,condition='D_TUS' if active else 'D_sham',tus_gain_nS_per_pa=1e-5*mult,
                 external_input_sha256=zero_digest(duration*2),dynamic_backend_cells=2576),tag)
    equal_fields(rec['overrides'],dict(pathways={},intrinsic={}),tag)
    graph={k:rec['graph'][k] for k in ('structure_seed','effective_cells_sha256','effective_synapses_sha256','topology_sha256')}
    if identity is None: identity=graph
    check(identity==graph and graph['structure_seed']==20261219,'graph',tag)
    d=rec['exposure_delivery']
    e=(dict(route=route,target_population=target,pressure_pa=500,carrier_frequency_khz=480,
            pulse_repetition_hz=float(prf),duty_cycle=float(duty),onset_ms=on/1000,stop_ms=stop/1000)
            if active else None)
    ticks,w=synthetic(a,h)
    ids=gids[target]
    n=len(ticks)*len(ids)
    moment_us=F(int(ticks.sum())*h,len(ticks)) if active else None
    timehash=tick_hash(ticks,w)
    spatial=sha(struct.pack('<dq',h/1000,len(ids))+ids.tobytes()+timehash.digest())
    equal_fields(d,dict(exposure=e,route=route,target_population=target,reference_ms=.5,
                  gain_nS_per_pa=mult*1e-5,active_blocks=240*mult,on_ms=120*mult,
                  pending_events_per_cell=0,pending_peak_nS_per_cell=0,
                  scheduled_events_per_cell=len(ticks),scheduled_peak_sum_nS_per_cell=1.2*mult,
                  integrated_peak_sum_nS_per_cell=1.2*mult,tick_peak_sha256=timehash.hexdigest(),
                  arrival_convention='right_edge_first_response_next_step'),tag)
    call_digest=None
    if not old:
        check(rec['numerics']['membrane_solver']==s and rec['waveform_drive'] is None,'solver or waveform',tag)
        equal_fields(rec['command_clock'],dict(sampling='constant_zero',provider_calls=0,dt_ms=h/1000,
                    held_steps=500//h,ticks=2_180_000//h,expanded_sha256=zero_digest(2_180_000//h),
                    native_start_window_tick=2_120_500//h,native_end_tick=2_180_000//h),tag)
        equal_fields(d,dict(native_injection_count=n,native_queue_verified=True,completed_blocks=4360,
                            gate_onsets=2*mult,scheduled_target_count=len(ids),
                            integrated_events_per_cell=len(ticks),scheduled_gids_sha256=sha(ids.tobytes()),
                            scheduled_spatial_tick_peak_sha256=spatial,
                            continuous_time_centroid_ms=2090 if active else None,
                            scheduled_peak_centroid_ms=float(moment_us/1000) if active else None,
                            integrated_peak_centroid_ms=float(moment_us/1000) if active else None,
                            first_arrival_tick=int(ticks[0]) if active else None,
                            last_arrival_tick=int(ticks[-1]) if active else None),tag)
        dig=hashlib.sha256()
        with np.load(io.BytesIO(archived(group,sub+'/raw.npz')),allow_pickle=False) as z:
            for key,dt,pattern in [('serial','<i8',lambda:np.arange(1,n+1,dtype='<i8')),
                ('gid','<i4',lambda:np.tile(ids,len(ticks))),
                ('tick','<i4',lambda:np.repeat(ticks,len(ids))),
                ('port','<i4',lambda:np.zeros(n,dtype='<i4')),
                ('peak','<f8',lambda:np.full(n,w,dtype='<f8'))]:
                actual=z['call_'+key]
                check(actual.shape==(n,) and actual.dtype.str==dt and actual.tobytes()==pattern().tobytes(),tag,key)
                dig.update(actual.tobytes())
                if key=='tick' and active: times=actual[::len(ids)].astype(np.int64)*h
                if key=='peak' and active: weights=actual[::len(ids)]
            if active:
                check(math.fsum(weights)==1.2 and int(times[60000//h]-times[0])==80000,tag,'per-cell')
                commands[s,h,a]=(times.copy(),weights.copy())
        call_digest=dig.hexdigest()
        loaded+=n
    digests[s,h,a]=call_digest
    rows.append(dict(tag=tag,source=group+'/'+sub,solver_as_designed=s,solver_receipt='' if old else s,step_us=h,
        arm=a,route=route,target=target,gid_first=int(ids[0]) if active else None,gid_last=int(ids[-1]) if active else None,
        n_targets=len(ids),tau_ex_ms=par['populations'][target][8] if active else None,exchange_us=500,
        prf_Hz=float(prf) if active else None,duty=float(duty) if active else None,gate_on_us=120000*mult,
        first_us=on+h if active else None,first_possible_membrane_step_end_us=on+2*h if active else None,
        first_conductance_sample_for_update_us=on+h+(h if s=='euler' else h/2) if active else None,
        last_us=stop if active else None,centroid_us=float(moment_us) if active else None,
        pulses=2*mult,events_per_target=len(ticks),peak_per_event_nS=w if active else None,
        peak_sum_nS_per_target=1.2 if active else None,all_target_peak_sum_nS=float(nominal*h*n/500),
        native_calls_verified=n if not old else None,call_columns_sha256=call_digest,
        evidence='receipt_only' if old else 'native_checked_arguments',source_duration_ms=duration))
expected={(s,h,a) for s in backend['MEMBRANE_SOLVERS'] for h in (100,50,25) for a in route_cfg}
check(set(digests)==expected and len(rows)==18 and loaded==5460000,'complete grid')
pairs=[]
for h in (100,50,25):
    for a in route_cfg:
        one=digests['euler',h,a]
        two=digests['exponential_midpoint',h,a]
        check(two is not None and (one==two if one is not None else a=='sham' and h!=100),'solver pair',h,a)
        pairs.append(dict(step_us=h,arm=a,both_native=one is not None,
                          identical_call_columns=one==two if one is not None else None))
    for s in backend['MEMBRANE_SOLVERS']:
        t1,w1=commands[s,h,'direct']
        t2,w2=commands[s,h,'mf']
        check(np.array_equal(t1,t2) and np.array_equal(w1,w2),'route schedule',s,h)
# Synthetic control. Take the 100-us native schedule, keep all absolute times and weights unchanged
# at finer integration clocks. Coarsening each finer schedule reconstructs that same 100-us train.
coarsening=[]
for a in ('direct','mf'):
    for coarse,fine in ((100,50),(100,25),(50,25)):
        tc,wc=commands['euler',coarse,a]
        tf,wf=commands['euler',fine,a]
        ratio=coarse//fine
        check(np.all(tc%fine==0) and np.array_equal(tf.reshape(-1,ratio)[:,-1],tc) and
              np.array_equal(wf.reshape(-1,ratio).sum(axis=1),wc),'rebinned total',a,coarse,fine)
        shift=np.repeat(tc,ratio)-tf
        check(shift.min()==0 and shift.max()==coarse-fine and np.mean(shift)==(coarse-fine)/2,'centroid')
        coarsening.append(dict(arm=a,coarse_us=coarse,fine_us=fine,matched_block_sums=True,
             coarse_rightward_mean_us=float(np.mean(shift)),coarse_rightward_max_us=int(shift.max()),
             fraction_finer_weight_before_coarse_edge=float(np.mean(shift>0)),
             coarse_events_per_target=len(tc),fine_events_per_target=len(tf)))
# Evaluate the isolated EX alpha kernel directly. This uses neither network states nor membrane integration.
def alpha(times_us,weights,tau_ms,t_us):
    return math.fsum(w*age*math.exp(1-age) for t,w in zip(times_us,weights) if t<t_us
                     for age in [(t_us-int(t))/(1000*tau_ms)])
witness=[]
boundary=[]
for a in ('direct','mf'):
    tau=par['populations'][route_cfg[a][1]][8]
    reference=commands['euler',100,a]
    for h in (100,50,25):
        native=commands['euler',h,a]
        start=2_120_500
        end=2_180_000
        times,weights=native
        selected=(times>=start)&(times<end)
        count=int(np.count_nonzero(selected))
        expected_right=F(39500+h,100000)
        check(count==39500//h+1 and math.fsum(weights[selected])==float(expected_right)
              and math.fsum(weights[(times>start)&(times<=end)])==0.395,
              'observation boundary',a,h)
        check(math.fsum(weights[times<=on+100])==.001,'common first-bin sum',a,h)
        boundary.append(dict(arm=a,grid_us=h,window_left_inclusive_us=start,window_right_exclusive_us=end,
                             arrivals_per_target=count,arrival_peak_sum_nS=float(expected_right),
                             gate_overlap_equivalent_peak_nS=.395,arrival_excess_nS=h/100000,
                             contribution_at_left_from_preceding_interval_nS=float(weights[times==start][0]),
                             events_at_or_before_2020_100ms=int(np.sum(times<=on+100)),
                             peak_sum_through_2020_100ms_nS=.001))
        t0=on+100
        g=alpha(*native,tau,t0)
        locked=alpha(*reference,tau,t0)
        check(locked==0 and (g==0 if h==100 else g>0),'same-time witness',a,h)
        t1=on+200
        common_200=alpha(*reference,tau,t1)
        right=alpha(*reference,tau,t1)
        mid=alpha(*reference,tau,t1-h/2)
        # Infinite-tail Riemann sums of an isolated unit alpha impulse, divided by its exact area e*tau.
        x=h/(1000*tau)
        r=math.exp(-x)
        right_ratio=(x/(-math.expm1(-x)))**2*r
        mid_ratio=(x/(-math.expm1(-x)))**2*math.exp(-x/2)*(1+r)/2
        check(mid<right and 0<right_ratio<1<mid_ratio,'sample phase',a,h)
        witness.append(dict(arm=a,tau_ms=tau,grid_us=h,
            native_alpha_2020_100ms_nS=g,locked100_alpha_2020_100ms_nS=locked,
            native_alpha_2020_200ms_nS=alpha(*native,tau,t1),
            locked100_alpha_2020_200ms_nS=common_200,
            locked100_last_interval_midpoint_us=t1-h/2,locked100_midpoint_nS=mid,
            locked100_right_edge_nS=right,isolated_right_sample_area_bias_pct=100*(right_ratio-1),
            isolated_midpoint_area_bias_pct=100*(mid_ratio-1),
            exact_infinite_tail_area_nS_ms_per_target=math.e*1.2*tau))
# Distinguish correct totals with a different schedule from equality of the full commands.
negatives=[]
for a in ('direct','mf'):
    t,w=commands['euler',25,a]
    altered=t.copy()
    altered[0]+=25
    check(w.sum()>0 and np.any(altered!=t) and np.array_equal((altered+99)//100,(t+99)//100)
          and alpha(altered,w,par['populations'][route_cfg[a][1]][8],on+100)
             != alpha(t,w,par['populations'][route_cfg[a][1]][8],on+100),'negative control')
    negatives.append({'arm':a,'synthetic_only':True,'mutation':'move first 25-us event to the second arrival',
       'all_100us_bin_sums_preserved':True,'exact_schedule_mismatch_detected':True,'alpha_at_2020_100ms_changed':True})
table('window_inputs.csv',boundary)
table('grid.csv',rows)
table('coarsening.csv',coarsening)
table('alpha_witness.csv',witness)
save('source_manifest.json',dict(commit=REV,repo=str(BASE),inputs=files,
     python=sys.version.split()[0],numpy=np.__version__,threads={k:os.getenv(k) for k in
     ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS')},
     archived_commands=[history['command'],design['command']],source_match_count=[len(SOURCE)-1,len(SOURCE)]))
save('checks.json',dict(grid_rows=len(rows),active_calls_verified=loaded,
      active_packages=len(commands),empty_sham_packages=sum(x['native_calls_verified']==0 for x in rows),
      historical_sham=legacy_metadata,graph_identity=identity,
      solver_pairs=pairs,synthetic_negative_controls=negatives,
      delay_count=len(lags),delay_us=sorted(set(lags.values())),refractory_count=len(refs),refractory_us=sorted(set(refs.values())),
      all_delays_and_refractory_exact_on_all_grids=True,
      pulses_us=pulses,external_commands_zero_hash_match=18,source_blobs=len(files),network_runs=0))
print(f'PASS {REV} | {len(files)} blobs | grid {len(rows)} | checked calls {loaded} | 4 empty native sham | 2 receipt-only sham')
print('PASS identical ordered inputs for 6/6 active solver pairs and 1/1 sham solver pair with logs')
print('PASS 6 rebinnings and two synthetic negative controls, zero network simulations')
