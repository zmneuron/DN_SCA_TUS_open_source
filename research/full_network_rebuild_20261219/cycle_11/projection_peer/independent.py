"""Independent contact expansion and high-precision impulse accounting. No network edits."""
from collections import Counter, defaultdict
from decimal import Decimal as D, getcontext
from fractions import Fraction
from hashlib import sha256
import json, math, os, pathlib, sys

import numpy as np
from dn_sca_tus.full_network import AcousticExposure, DiseaseProfile, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend.neural import NeuralCircuit, HERE
from dn_sca_tus.full_network.contract import verify_backend
from dn_sca_tus.full_network.terminal import Projection

getcontext().prec=72
here=pathlib.Path.cwd()
assert HERE == here/'base/src/dn_sca_tus/full_network/backend'
assert sys.dont_write_bytecode and os.environ['TMPDIR']==str(here/'.tmp')
manifest=build_default_manifest()
cfg=json.loads((HERE.parent/'manifest_v2.json').read_text())
par=json.loads((HERE/'neural_parameters.json').read_text())
digest=lambda a:sha256(a.astype('<i4').tobytes()).hexdigest()
rows={}
first=0
for p in cfg['populations']:
    rows[p['name']]=np.arange(first,first+p['count'])
    first+=p['count']

# Regenerate only the addresses needed for this test from the declared population sizes.
rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(cfg['seed']).spawn(2)[1]))
sources=sorted(rng.choice(rows['Lat_E_L'],64,replace=False))
mask=np.zeros(first,np.uint8)
mask[sources]=1
assert sha256(mask.tobytes()).hexdigest()==cfg['projection_mask_sha256']
for p in cfg['pathways'][20:24]:
    assert p['mask']=='LF'
    n=len(rows[p['source']])//4
    for _ in rows[p['target']]: rng.choice(n,p['indegree'],replace=False)
p=cfg['pathways'][24]
assert (p['backend_name'],p['port'],p['indegree'],p['delay_ms'])==('Lat_to_VL','LATIN',12,3)
pairs=sorted((int(i),int(j)) for j in rows['VL_R'] for i in rng.choice(sources,12,replace=False))
assert len(pairs)==len(set(pairs))==p['edge_count']==768
targets=defaultdict(list)
for i,j in pairs: targets[i].append(j)
assert set(targets)==set(sources)
W,G,A='native_arrived_peak_sum_nS','delivered_peak_sum_nS','delivered_alpha_area_nS_ms'
PEAK,RIGHT,EXACT='delivered_peak_nS','area_right_nS_ms','area_exact_nS_ms'
def value(x): return D(str(x))
def α(n,dt,tau):
    x=n*dt/tau
    return x*(1-x).exp()
def tail(n,dt,tau):
    x=n*dt/tau
    return tau*(1+x)*(1-x).exp()

def recalc(arrivals,mode,start,N,dt,tau,w):
    # Build the contribution of each impulse explicitly. No finite geometric sum or rate recurrence.
    d=(-dt/value(par['slow_rate_tau_ms'])).exp()
    init=w*len(pairs)*value(par['rate_filter_initial_Hz'])/1000
    h=[D(0)]+[dt*α(k,dt,tau) for k in range(1,N+1)]
    tails=[tail(k,dt,tau) for k in range(N+1)]
    zero=D(0)
    def one(a):
        trains={k:[zero]*N for k in ('initial','before','within')}
        if mode in ('M0','MR'):
            trains['initial']=[dt*init*(1 if mode=='M0' else d**(j+1)) for j in range(N)]
        for t,qty in arrivals.items():
            if t>=N: continue
            train=trains['before' if t<a else 'within']
            if mode=='MP':train[t]+=w*qty
            if mode=='MR':
                for j in range(t,N):train[j]+=w*qty*(1-d)*d**(j-t)
        origins={}
        for k,train in trains.items():
            right=exact=zero
            for j,size in enumerate(train):
                if not size: continue
                left,right_age=max(0,a-j),N-j
                exact+=size*(tails[left]-tails[right_age])
                right+=size*sum(h[left+1:right_age+1])
            origins[k]={PEAK:sum(train[a:]),RIGHT:right,EXACT:exact}
        merged={k:sum(x[k] for x in origins.values()) for k in (PEAK,RIGHT,EXACT)}
        merged['right_minus_exact_nS_ms']=merged[RIGHT]-merged[EXACT]
        merged['initial_fraction']=origins['initial'][RIGHT]/merged[RIGHT] if merged[RIGHT] else None
        return dict(**merged,origins=origins)
    return {'window':one(start),'full':one(0)}

def profile(w,tau,burst):
    intrinsic={'VL_R':{'tau_ex_ms':tau}}
    if burst: intrinsic['Lat_E_L']={'init_mV':-46.01,'bias_pA':10000.}
    return DiseaseProfile('peerImpulse',{'Lat_to_VL':w},intrinsic_overrides=intrinsic)
def make(mode,dt,exchange,solver,pr):
    prof={'SCA_unspecified':pr} if pr else None
    return FullNetworkRunner(manifest,mode=mode,dt_ms=dt,exchange_ms=exchange,membrane_solver=solver,disease_profiles=prof)

def check_case(name,mode,start=5.,stop=10.,dt=.1,exchange=.5,solver='euler',w=1.,tau=1.,burst=False,tus=False):
    nondefault=bool(burst or tau!=1. or w!=1.)
    pr=profile(w,tau,burst) if nondefault else None
    runner=make(mode,dt,exchange,solver,pr)
    if pr:
        # Existing profile values should remain fixed if the caller reuses the source dictionary.
        pr.pathway_overrides['Lat_to_VL']=42.
        pr.intrinsic_overrides['VL_R']['tau_ex_ms']=7.
    cond=('D_' if pr else 'H_')+('TUS' if tus else 'sham')
    exposure=AcousticExposure('direct_lcn',1.,480.,1000.,.3,'Lat_E_L') if tus else None
    r,x=runner.run_raw(cond,duration_ms=stop,observation_start_ms=start,record_inputs=True,
                       exposure=exposure,tus_gain_nS_per_pa=.2 if tus else 0.)
    out=r.terminal_projection
    assert out==x['receipt']['terminal_projection'] and not r.biological_validation
    assert (out['contact_peak_nS'],out['alpha_tau_ms'],out['mode'],out['dt_ms'])==(w,tau,mode,dt)
    assert out['checked_from_spikes'] and not out['is_acoustic_dose'] and not out['trajectory_convergence_verified']
    assert not out['continuous_input_reconstructed']
    t0,N,lag=map(lambda t:round(t/dt),(start,stop,3))
    edges=np.asarray([[i,j,24,lag,3] for i,j in pairs])
    assert out['projection_edge_sha256']==digest(edges)
    assert (out['source_count'],out['target_count'],out['edge_count'],out['delay_ticks'])==(64,64,768,lag)
    ts=np.rint(x['spike_times']/dt).astype(int)
    ids=x['spike_ids']
    ev=list(zip(ts.tolist(),ids.tolist()))
    assert ev==sorted(set(ev)) and digest(np.array(ev))==r.spike_sha256
    assert all(0<t<=N for t,i in ev)
    arrivals=Counter()
    at_vl=Counter()
    potential=0
    for t,i in ev:
        for j in targets.get(i,()):
            potential+=1
            if w>0:
                arrivals[t+lag]+=1
                if t0<=t+lag<N:at_vl[j]+=1
    n_pending=sum(m for t,m in arrivals.items() if t>=N)
    assert (out['emitted_contacts'],out['pending_contacts'],out['pending_at_stop'])==(sum(arrivals.values()),n_pending,arrivals[N])
    ref=recalc(arrivals,mode,t0,N,value(dt),value(tau),value(w))
    errors=[]
    def compare(k,actual,expected):
        if expected is None:
            assert actual is None,(name,k,actual,expected)
            return
        err=abs(actual-float(expected))
        errors.append((err,k))
        assert err<=1e-12+1e-10*abs(float(expected)),(name,k,actual,expected)
        if expected==0: assert actual==0,(name,k,actual,expected)
    compare('pending_peak',out['pending_peak_nS'],w*n_pending)
    for key,a,native in (('full',0,r.terminal_dose),('window',t0,r.terminal_window)):
        obs=out[key]
        n=sum(m for t,m in arrivals.items() if a<=t<N)
        assert (obs['start_tick'],obs['stop_tick'],obs['arrived_contacts'],obs['contacts_at_start'])==(a,N,n,arrivals[a])
        compare(key+'.native_arrived',native[W],n*w)
        compare(key+'.replayed_arrived',obs['arrived_peak_nS'],n*w)
        compare(key+'.native_delivered',native[G],ref[key][PEAK])
        compare(key+'.native_right',native[A],ref[key][RIGHT])
        for k in (PEAK,RIGHT,EXACT,'right_minus_exact_nS_ms','initial_fraction'): compare(key+'.'+k,obs[k],ref[key][k])
        for origin in ('initial','before','within'):
            for k in (PEAK,RIGHT,EXACT):
                compare('.'.join((key,origin,k)),obs['origins'][origin][k],ref[key]['origins'][origin][k])
    src=x['port_sources']
    vl=rows['VL_R']
    assert np.array_equal(src['arrivals'][0,vl,3,0],[at_vl[int(gid)] for gid in vl])
    assert not src['arrivals'][1,:,3,:].any()
    compare('raw_latin_mass',src['arrivals'][0,vl,3,1].sum(),sum(at_vl.values())*w)
    if tus: assert src['arrivals'][1,rows['Lat_E_L'],0,0].sum()>0
    if mode=='MP':assert not src['delivered'][2].any()
    else:
        compare('surrogate_peak',src['delivered'][2,vl,0,1].sum(),ref['window'][PEAK])
        compare('surrogate_right',src['delivered'][2,vl,0,2].sum(),ref['window'][RIGHT])
    case=dict(name=name,mode=mode,solver=solver,start_ms=start,stop_ms=stop,dt_ms=dt,exchange_ms=exchange,
              weight_nS=w,tau_ms=tau,burst=burst,condition=cond,spike_sha256=r.spike_sha256,
              projection_edge_sha256=digest(edges),potential_contacts=potential,
              positive_arrivals_including_pending=sorted(arrivals.items()),emitted=out['emitted_contacts'],
              pending=n_pending,pending_at_stop=arrivals[N],at_start=arrivals[t0],
              full_native=r.terminal_dose,window_native=r.terminal_window,
              independent=ref,checked_field_count=len(errors),max_absolute_error=max(errors),
              injected_positive_calls=int(src['arrivals'][1,:,:,0].sum()),profile_copied=bool(pr))
    if name=='default_MP':
        saved=x['receipt']['terminal_projection']['window'][EXACT]
        r.terminal_projection['window'][EXACT]=None
        case['returned_mapping_mutable']=r.terminal_projection['window'][EXACT] is None
        case['raw_independent']=x['receipt']['terminal_projection']['window'][EXACT]==saved
        assert case['raw_independent']
    return case

def failure(fn):
    try:
        fn()
        return 'accepted'
    except Exception as err:
        return type(err).__name__+': '+str(err)

def event_checks():
    n=NeuralCircuit(seed=manifest.seed)
    try:
        n.verified_graph=verify_backend(manifest,n,{})
        proj=Projection.capture(n)
        n.begin_terminal_window()
        for _ in range(10):n.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        n.check_run(manifest.seed,.1,'MP','euler',0,50)
        t,i=n.spikes()
        ev=n.verified_events(t,i)
        full,window=n.terminal_dose(),n.terminal_dose(window=True)
        obs=proj.check(n,ev,0,50,full,window)
        mask=np.isin(i,sources)
        assert mask.any() and obs['full']['arrived_contacts']>0
        result={'count':len(i),'projection_spikes_masked':int(mask.sum())}
        for key,tt,gg in (('reversed',t[::-1],i[::-1]),('missing_last',t[:-1],i[:-1]),
                          ('off_grid',t+.001,i),('masked_gids',t,np.ma.array(i,mask=mask)),
                          ('masked_times',np.ma.array(t,mask=mask),i)):
            def call():
                v=n.verified_events(tt,gg)
                result[key+'_mask_survives']=bool(np.ma.is_masked(v))
                result[key+'_same_as_unmasked']=bool(np.array_equal(v,ev))
                result[key+'_projection_accepted']=proj.check(n,v,0,50,full,window)==obs
            result[key]=failure(call)
        for key,val in (('None',None),('bool',False),('masked',np.ma.masked),('nan',float('nan')),('zero',0.),('wrong',full[A]+.1)):
            result['native_'+key]=failure(lambda:proj.check(n,ev,0,50,{**full,A:val},window))
        result['direct_unverified_reversed']=failure(lambda:proj.evaluate(ev[::-1],0,50,full,window))
        return result
    finally:n.close()

def conversion_cases():
    out={}
    for label,w in [('none',None),('bool',False),('masked',np.ma.masked),('nan',float('nan')),
                    ('longdouble_positive',np.longdouble('1e-400')),('longdouble_negative',np.longdouble('-1e-400')),
                    ('above_max',Fraction(1000000000000000001,10**16))]:
        pr=profile(w,1.,True)
        def snap():
            out[label+'_effective']=pr.snapshot(manifest).pathway_overrides['Lat_to_VL']
        out[label]=failure(snap)
    for sign in (1,-1):
        tiny=Fraction(sign,10**400)
        run=make('MP',.1,.1,'euler',profile(tiny,1.,True))
        r,x=run.run_raw('D_sham',duration_ms=3.2,observation_start_ms=3.1)
        potential=sum(len(targets.get(i,())) for i in x['spike_ids'])
        out['fraction_'+str(sign)]=dict(input=f'{sign}/10**400',potential=potential,accepted=True,
            override=r.overrides['pathways']['Lat_to_VL'],emitted=r.terminal_projection['emitted_contacts'],
            peak_nS=r.terminal_projection['contact_peak_nS'],native=r.terminal_window,
            checked=r.terminal_projection['checked_from_spikes'],spike_sha256=r.spike_sha256)
    return out

def subnormal():
    tau=.1/728
    paths={'Lat_to_VL':1.}
    intrinsic=profile(1.,tau,True).intrinsic_overrides
    n=NeuralCircuit(seed=manifest.seed,dt_ms=.1,exchange_ms=.1,overrides=paths,intrinsic_overrides=intrinsic)
    try:
        n.verified_graph=verify_backend(manifest,n,paths,intrinsic_overrides=intrinsic)
        for j in range(32):
            if j==31:n.begin_terminal_window()
            n.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        n.check_run(manifest.seed,.1,'MP','euler',31,32)
        ev=n.verified_events(*n.spikes())
        qty=sum(len(targets.get(i,())) for t,i in ev if t==1)
        assert qty==768
        native=n.terminal_dose(window=True)
        assert native[W]==native[G]==qty
    finally:n.close()
    run=make('MP',.1,.1,'euler',profile(1.,tau,True))
    returned=failure(lambda:run.run('D_sham',duration_ms=3.2,observation_start_ms=3.1))
    ideal=D(768)*D('.1')*α(1,D('.1'),value(tau))
    exact=D(768)*(tail(0,D('.1'),value(tau))-tail(1,D('.1'),value(tau)))
    # Inspect the tested helper only after the independent reference was evaluated.
    from dn_sca_tus.full_network.terminal import _alpha_weights
    weights=_alpha_weights(np.array([31]),.1,tau,31,32)
    projected=float(weights[0][0]*qty)
    return dict(tau_ms=tau,step_ms=.1,backend_native=native,high_precision_right=str(ideal),
                projection_right=projected,relative_to_native=abs(native[A]-projected)/native[A],
                high_precision_exact=str(exact),runner=returned,ratio=.1/tau)

def small_step():
    # Legal clock arithmetic and one hand-set projected event. No allocation of a full delay queue.
    dt,lag,stop,start=1.e-4,30000,30003,30002
    event_gid=next(i for i in sources if len(targets[i])==12)
    fanout=tuple(len(targets.get(i,())) for i in range(first))
    edges=np.asarray([[i,j,24,lag,3] for i,j in pairs])
    proj=Projection('MP',dt,lag,.43,1.,60.,100.,64,fanout,digest(edges))
    impulse=D('0.43')*12
    h=value(dt)
    native=[]
    expected=[]
    for age in (0,1):
        right=h*impulse*sum(α(j,h,D(1)) for j in range(age+1,3))
        exact=impulse*(tail(age,h,D(1))-tail(2,h,D(1)))
        native.append({W:0. if age else float(impulse),G:0. if age else float(impulse),A:float(right)})
        expected.append((float(right),float(exact)))
    res=proj.evaluate(np.array([[1,event_gid]],np.int32),start,stop,*native)
    item={}
    for key,(right,exact) in zip(('full','window'),expected):
        a=res[key]
        err=max(abs(a[RIGHT]/right-1),abs(a[EXACT]/exact-1))
        assert err<1.e-10 and a['initial_fraction']==0.
        item[key]=dict(reference_right=right,reference_exact=exact,measured_right=a[RIGHT],
                       measured_exact=a[EXACT],max_relative_error=err)
    return dict(dt_ms=dt,delay_ticks=lag,start=start,stop=stop,gid=int(event_gid),fanout=12,
                backend_run=False,scope='offline unit with hand-computed comparator',**item)

cases=[
    check_case('default_MP','MP'),check_case('default_MR','MR'),check_case('default_M0','M0'),
    check_case('stop_boundary','MP',3.,3.1,exchange=.1,burst=True),
    check_case('start_boundary','MP',3.1,3.2,exchange=.1,burst=True),
    check_case('pre_only','MP',3.2,3.3,exchange=.1,burst=True),
    check_case('true_zero','MR',3.1,3.2,exchange=.1,burst=True,w=0.),
    check_case('nondefault_TUS','MR',4.,6.,dt=.025,exchange=.25,solver='exponential_midpoint',tau=.37,w=.43,tus=True),
]
assert cases[3]['pending_at_stop']==cases[4]['at_start']==768
assert cases[5]['window_native'][A]>0 and cases[5]['window_native'][G]==0
report=dict(baseline='9e364eda618045396813508f139742ed62afb975',biological_validation=False,
            python=sys.version.split()[0],numpy=np.__version__,sources=len(sources),targets=len(rows['VL_R']),
            fanout_histogram=sorted(Counter(map(len,targets.values())).items()),cases=cases,events=event_checks(),
            conversion=conversion_cases(),subnormal=subnormal(),small_step=small_step())
def tidy(x):
    if isinstance(x,dict):return {k:tidy(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [tidy(v) for v in x]
    if isinstance(x,D):return float(x)
    if isinstance(x,np.generic):return x.item()
    return x
print(json.dumps(tidy(report),indent=2,allow_nan=False,ensure_ascii=False))
