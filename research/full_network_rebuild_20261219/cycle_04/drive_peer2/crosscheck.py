"""Temporary engineering verification. Execute from extracted work/ with PYTHONPATH=.:src."""
import os,sys,json,csv,math,struct,hashlib
from pathlib import Path
from collections import defaultdict
import numpy as np
from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest
from dn_sca_tus.full_network.tus import ExposureSchedule
from dn_sca_tus.full_network.backend.neural import NeuralCircuit

OUT=Path(__file__).parent/sys.argv[1]; OUT.mkdir(exist_ok=False)
PARAM=json.loads(Path('src/dn_sca_tus/full_network/backend/neural_parameters.json').read_text())
SEED=20261219
MANIFEST=build_default_manifest()
SPECS={r.route:r for r in MANIFEST.tus_routes}
TARGETS={'Lat_E_L':'direct_lcn','MF_L':'sensory_auditory','PC_L':'off_focus','IO_L':'sensory_auditory'}
BASE='Lat_E_L'
ZERO=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
checks={}
def test(name,ok):
    if name in checks: raise ValueError(name)
    checks[name]=bool(ok)
    if not ok: print('FAIL',name,flush=True)
def dump(name,payload):
    with (OUT/name).open('x') as f:
        json.dump(payload,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')
def csvout(name,rows):
    with (OUT/name).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def nt(ms,dt):
    n=round(ms/dt)
    if abs(ms/dt-n)>1e-8: raise ValueError('not on step grid')
    return n
def ticktrain(start,stop,dt):
    # Only the registered 1000 Hz, 50 percent train; no production pulse arithmetic.
    return [i+1 for i in range(nt(start,dt),nt(stop,dt))
            if (i-nt(start,dt))%nt(1.,dt)<nt(.5,dt)]
def kernel(dt,tau):
    u=dt/tau; r=math.exp(-u); d=-math.expm1(-u)
    def F(n):
        return math.exp(-u*(1+n))*(1+n*d)/(d*d)
    def finite(w,arrivals,a,b):
        return math.e*u*dt*w*math.fsum(F(max(0,a-t))-F(max(0,b-t)) for t in arrivals)
    return finite
def recurrent(dt,tau,w,ticks,A,B,T):
    u=dt/tau; d=math.exp(-u); pulses=set(ticks)
    x=g=0.; area=[]
    for tick in range(T):
        if tick in pulses: x+=math.e*w
        g=d*g+u*d*x; x*=d
        area.append(g*dt)
    return [math.fsum(area[a:b]) for a,b in ((A,B),(B,T),(A,T))]
def base_input(target,dt,gate_start,gate_stop,duration):
    n=PARAM['populations'][target][0]; tau=PARAM['populations'][target][8]
    T=nt(duration,dt);A=nt(gate_start,dt);B=nt(gate_stop,dt)
    arrivals=ticktrain(gate_start,gate_stop,dt); weight=.005*dt/.5
    area=kernel(dt,tau)
    aa=[area(weight,arrivals,a,b) for a,b in ((A,B),(B,T),(A,T))]
    reference=recurrent(dt,tau,weight,arrivals,A,B,T)
    error=n*max(abs(v-y) for v,y in zip(aa,reference))
    scheduled=n*weight*len(arrivals)
    integrated=n*weight*sum(A<=t<T for t in arrivals)
    return dict(target=target,n=n,tau=tau,dt=dt,T=T,first=arrivals[0],last=arrivals[-1],scheduled=scheduled,
                consumed=integrated,pending=scheduled-integrated,area_gate=n*aa[0],area_tail=n*aa[1],
                area_all=n*aa[2],naive_infinite_area_continuous=scheduled*math.e*tau,
                max_closed_form_error=error)
def analytic(dt,start,stop,duration):
    base={p:base_input(p,dt,start,stop,duration) for p in TARGETS}
    result=[]
    for pop,row in base.items():
        tag=f'analytic.{duration}.{dt}.{pop}'
        test(tag+'.recurrence', row['max_closed_form_error']<=1e-9)
        test(tag+'.sum',abs(row['area_all']-row['area_gate']-row['area_tail'])<=1e-9)
        for method,key in [('P','consumed'),('A','area_all'),('A_gate_only','area_gate')]:
            if row[key]<=0: raise ValueError('nonpositive matched denominator')
            factor=base[BASE][key]/row[key]
            item=dict(**row,method=method,factor=factor,gain_nS_per_pa=factor*1e-5)
            for z in ('consumed','area_all','area_gate','area_tail'):
                item['matched_'+z]=row[z]*factor
            item['target_residual']=item['matched_'+key]-base[BASE][key]
            test(tag+'.'+method,abs(item['target_residual'])<=1e-9)
            result.append(item)
    return result

all_main=[row for dt in (.1,.05,.025) for row in analytic(dt,2000,2500,3000)]
csvout('analytic_main.csv',all_main)
short=analytic(.1,5,15,20)
csvout('analytic_short.csv',short)
print('main coefficients',[(r['target'],r['method'],r['factor']) for r in all_main if r['dt']==.1],flush=True)

def expose(pop,start,stop,prf=1000.,duty=.5):
    return AcousticExposure(TARGETS[pop],500.,480.,prf,duty,pop,start,stop)
def isolated(row):
    pop=row['target']; dt=.1; spec=SPECS[TARGETS[pop]]
    q=ExposureSchedule(spec,expose(pop,5.,15.),row['gain_nS_per_pa'],dt,5,40)
    paths={**PARAM['scaffold_paths'],**PARAM['new_paths']}
    b=NeuralCircuit(seed=SEED,dt_ms=dt,exchange_ms=.5,overrides=dict.fromkeys(paths,0.))
    first=None
    try:
        gids=b.population_gids(pop)
        test('isolate.'+pop+'.tau.'+row['method'],np.all(b._fp[gids,7]==row['tau']))
        for k in range(40):
            if k==10: b.observe_ports()
            if k==30:
                first=b.port_stats()
                b.observe_ports()
            q.deliver(b,k);b.advance(*ZERO)
        post=b.port_stats()
        rec=q.receipt()
    finally:b.close()
    area=first[gids,0,2]+post[gids,0,2]
    peaks=first[gids,0,1]+post[gids,0,1]
    errors=[np.max(abs(peaks-row['matched_consumed']/len(gids))),
            np.max(abs(area-row['matched_area_all']/len(gids))),
            np.max(abs(first[gids,0,2]-row['matched_area_gate']/len(gids))),
            np.max(abs(post[gids,0,2]-row['matched_area_tail']/len(gids)))]
    other=np.ones(len(post),bool);other[gids]=False
    tag='isolate.'+pop+'.'+row['method']
    test(tag+'.error',max(errors)<=1e-10)
    test(tag+'.other',not first[other].any() and not post[other].any() and not first[gids,1:].any() and not post[gids,1:].any())
    test(tag+'.gate',rec['scheduled_target_count']==len(gids) and rec['scheduled_events_per_cell']==50 and not rec['pending_events_per_cell'])
    test(tag+'.P',abs(math.fsum(peaks)-row['matched_consumed'])<=1e-9)
    test(tag+'.A',abs(math.fsum(area)-row['matched_area_all'])<=1e-9)
    return dict(target=pop,method=row['method'],tau=row['tau'],factor=row['factor'],
                C_peaks=math.fsum(peaks),C_area=math.fsum(area),C_post_area=math.fsum(post[gids,0,2]),
                max_cell_error=float(max(errors)),observed_bins_per_cell=int(first[gids[0],0,0]),
                ex_rows=sha((first+post)[gids,0,:3].astype('<f8').tobytes()),drive=rec['scheduled_spatial_tick_peak_sha256'])
iso=[isolated(row) for row in short if row['method']!='A_gate_only']
csvout('native_isolated.csv',iso)
print('isolation',max(row['max_cell_error'] for row in iso),flush=True)

def pick_native_bin():
    b=NeuralCircuit(seed=SEED,dt_ms=.1,exchange_ms=.1)
    found={}
    try:
        b.observe_ports()
        pops=('PC_L','Lat_E_L','MF_L','IO_L')
        gids={pop:b.population_gids(pop) for pop in pops}
        for t in range(1000):
            b.advance(*ZERO)
            if t==0:continue
            for pop in pops:
                if pop in found:continue
                obs=b._observation[gids[pop],0,:]
                index=np.flatnonzero((obs[:,0]>0)&(obs[:,3]==t))
                if len(index):
                    i=int(index[0]);found[pop]=(pop,i,int(gids[pop][i]),t)
            if pops[0] in found:break
        for pop in pops:
            if pop in found:return found[pop]
        return None
    finally:b.close()
def merge_probe(pop,i,gid,t,weights):
    b=NeuralCircuit(seed=SEED,dt_ms=.1,exchange_ms=.1)
    try:
        for j in range(t-1):b.advance(*ZERO)
        for w in weights:
            assert b.inject(pop,i,1,0,w)==gid
        b.advance(*ZERO)
        assert b._tick==t
        b.observe_ports();b.advance(*ZERO)
        stats=b.port_stats()
        return dict(weights=weights,positive_bins=int(stats[gid,0,0]),peak=float(stats[gid,0,1]),
                    area=float(stats[gid,0,2]),stats_sha=sha(stats.tobytes()),state=b.state(gid))
    finally:b.close()
bin_info=pick_native_bin()
test('merge.native_found',bin_info is not None)
if bin_info is not None:
    merged=[merge_probe(*bin_info,weights) for weights in ([],[.001],[.0005,.0005])]
    y,z,d=merged;tau=PARAM['populations'][bin_info[0]][8]
    delta_area=.001*math.e*(.1/tau)*math.exp(-.1/tau)*.1
    test('merge.same_bins',all(r['positive_bins']==1 for r in merged))
    test('merge.exact_sum',abs(z['peak']-y['peak']-.001)<=1e-10)
    test('merge.area',abs(z['area']-y['area']-delta_area)<=1e-10)
    test('merge.indistinguishable',max(abs(z[k]-d[k]) for k in ('area','peak'))<=1e-10)
    dump('native_merge.json',dict(pop_local_gid_tick=bin_info,rows=merged,expected_area_delta=delta_area))

def trial(name,duration,dt=.1,exchange=.5,exp=None,factor=1.,behavior=(),osc=False):
    kwargs={} if not exp else dict(tus_route_override=exp.route,exposure=exp,tus_gain_nS_per_pa=1e-5*factor)
    ticks=nt(exchange,dt)
    unrolled=hashlib.sha256(); open_ticks=0
    def provider(t):
        nonlocal open_ticks
        # Integer tenths avoid accidental modulo flicker at exact boundaries.
        enabled=osc and 1<=round(t*10)%10<4
        args=(np.zeros(4),1.,np.ones((4,4)),np.ones(4)) if enabled else ZERO
        flat=np.r_[args[0],args[2].ravel(),args[3],np.zeros(4),args[1]].astype('<f8')
        unrolled.update(flat.tobytes()*ticks)
        if enabled:open_ticks+=ticks
        return args
    runner=FullNetworkRunner(MANIFEST,seed=SEED,dt_ms=dt,exchange_ms=exchange)
    r,raw=runner.run_raw('D_TUS' if exp else 'D_sham',duration_ms=duration,
                         input_provider=provider,record_inputs=True,behavior_events=behavior,**kwargs)
    ev=np.column_stack((np.rint(raw['spike_times']/dt),raw['spike_ids'])).astype('<i4')
    assert sha(ev.tobytes())==r.spike_sha256
    info=dict(name=name,duration=duration,dt=dt,exchange=exchange,scheduled=r.exposure_delivery,
              external_block_hash=r.external_input_sha256,expanded_u_sha256=unrolled.hexdigest(),
              external_on_ms=open_ticks*dt,spike_hash=r.spike_sha256,spikes=r.n_spikes,
              terminal=r.terminal_dose,port_hash=r.port_observation['stats_sha256'],behavior=r.behavior,
              biological_validation=r.biological_validation)
    dump(name+'.json',info)
    np.savez_compressed(OUT/(name+'.npz'),events=ev,ports=raw['port_stats'])
    return info,ev,raw['port_stats'],raw['population_gids']

def comparison(x,y):
    a,ex,p,_=x;b,ey,q,_=y
    return dict(left=a['name'],right=b['name'],
                same_grid=(a['dt'],a['exchange'],a['duration'])==(b['dt'],b['exchange'],b['duration']),
                same_scheduled=a['scheduled']['scheduled_spatial_tick_peak_sha256']==b['scheduled']['scheduled_spatial_tick_peak_sha256'],
                same_external_block=a['external_block_hash']==b['external_block_hash'],
                same_external_expanded=a['expanded_u_sha256']==b['expanded_u_sha256'] and a['dt']==b['dt'],
                same_raster=np.array_equal(ex,ey),same_terminal=a['terminal']==b['terminal'],
                same_ports=np.array_equal(p,q),same_behavior=a['behavior']==b['behavior'],
                max_port_diff=float(np.abs(p-q).max()))

all_pairs=[]
def compare(x,y):
    rec=comparison(x,y);all_pairs.append(rec);return rec

# Recurrent EX on the normal graph is not an independent source meter.
control=trial('baseline',100.)
stim=trial('native_pc',100.,exp=expose('PC_L',20.,80.))
pc=stim[3]['PC_L']
values=base_input('PC_L',.1,20.,80.,100.)
observed={}
for key,k in [('consumed',1),('area_all',2)]:
    base=math.fsum(control[2][pc,0,k]);signal=math.fsum(stim[2][pc,0,k])
    observed[key]=dict(base=base,stim=signal,stim_minus_base=signal-base,isolated=values[key],
                       residual_after_subtracting_isolated=signal-base-values[key])
dump('recurrent_comparison.json',observed);compare(control,stim)
print('native subtraction',observed,flush=True)

sham=trial('short_sham',2.)
p=expose(BASE,1.91,2.,duty=.04)
pending=trial('short_pending',2.,exp=p)
longer=trial('pending_flushed',2.5,exp=p)
longer_sham=trial('longer_sham',2.5)
a=compare(sham,pending);b=compare(pending,longer);c=compare(longer_sham,longer)
test('last.pending_alias',a['same_raster'] and a['same_terminal'] and a['same_ports'] and not a['same_scheduled'])
test('last.hash_omits_horizon',b['same_scheduled'] and pending[0]['scheduled']['pending_events_per_cell']==1
     and pending[0]['scheduled']['integrated_peak_sum_nS_per_cell']==0
     and longer[0]['scheduled']['pending_events_per_cell']==0
     and longer[0]['scheduled']['integrated_peak_sum_nS_per_cell']>0)
test('last.flushed_ports',not c['same_ports'])
for dt in (.1,.025):
    left=trial('prf10_'+str(dt),2.,dt=dt,exp=expose(BASE,0.,2.,10000.,.5))
    right=trial('prf20_'+str(dt),2.,dt=dt,exp=expose(BASE,0.,2.,20000.,.25),factor=2.)
    pair=compare(left,right)
    if dt==.1:
        test('prf.coarse',pair['same_scheduled'] and pair['same_raster'] and pair['same_terminal'] and pair['same_ports'])
    else:
        test('prf.finer',not pair['same_scheduled'] and not pair['same_ports'])

gate=expose(BASE,5.,30.)
z0=trial('zero_exchange_half',40.,exchange=.5,exp=gate)
z1=trial('zero_exchange_one',40.,exchange=1.,exp=gate)
v0=trial('moving_exchange_half',40.,exchange=.5,exp=gate,osc=True)
v1=trial('moving_exchange_tenth',40.,exchange=.1,exp=gate,osc=True)
c0=compare(z0,z1);c1=compare(z0,v0);c2=compare(v0,v1)
test('clock.block_hash_alias',not c0['same_external_block'] and c0['same_external_expanded'] and c0['same_scheduled'])
test('clock.zero_exact',c0['same_raster'] and c0['same_ports'] and c0['same_terminal'])
test('clock.missed_behaviour',c1['same_external_expanded'] and c1['same_raster'] and c1['same_ports'])
test('clock.distinct_sampled',not c2['same_external_expanded'] and c2['same_scheduled'])
test('clock.time',v0[0]['external_on_ms']==0. and v1[0]['external_on_ms']==12.)
ea=[{'time_s':.01,'event':'step'},{'time_s':.02,'event':'complete'}]
eb=[{'time_s':10.,'event':'step'},{'time_s':20.,'event':'complete'}]
h1=trial('behavior_ms',40.,exp=gate,behavior=ea)
h2=trial('behavior_s',40.,exp=gate,behavior=eb)
c3=compare(h1,h2)
test('behavior.timestamp_unbound',c3['same_raster'] and c3['same_scheduled'] and c3['same_external_expanded']
     and c3['same_terminal'] and not c3['same_behavior'] and h2[0]['behavior']['beam_time_s']==20.)
csvout('comparisons.csv',all_pairs)
report=dict(commit=(OUT.parent/'commit.txt').read_text().strip(),python=sys.version.split()[0],numpy=np.__version__,
            evidence='engineering',animal_count=0,biological_validation=False,pressure_calibrated=False,
            planned_checks=checks,failures=[k for k,v in checks.items() if not v],
            n_checks=len(checks),n_passed=sum(checks.values()),
            max_main_recurrence_error=max(r['max_closed_form_error'] for r in all_main),
            max_main_match_error=max(abs(r['target_residual']) for r in all_main),
            max_short_native_error=max(r['max_cell_error'] for r in iso),
            prereg_sha256=sha((OUT.parent/'prereg.md').read_bytes()),script_sha256=sha(Path(__file__).read_bytes()))
dump('summary.json',report)
print('passed',report['n_passed'],'of',report['n_checks'],'failed',report['failures'],flush=True)
sys.exit(int(bool(report['failures'])))
