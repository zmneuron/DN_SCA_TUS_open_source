"""Two-cell audit, validation of a standalone wide-range observer and checks of the clock bounds."""
from peer12 import *
from tempfile import TemporaryDirectory
with TemporaryDirectory(dir=HERE) as td:
    so=pathlib.Path(td)/'wide.so'
    sp.run(['cc','-std=c99','-O3','-fPIC','-shared',str(HERE/'wide.c'),'-lm','-o',str(so)],check=True)
    wide=ct.CDLL(str(so))
wide.profile.argtypes=[ct.c_void_p]
wide.measure.argtypes=[ct.c_double]*2+[ct.c_int]*3+[ct.c_double,ct.c_int,ct.c_double,ct.c_double,ct.c_void_p]
wide.measure.restype=None
fmt=np.empty(3,np.int32)
assert wide.profile(fmt.ctypes.data)
def safe(dt,tau,start,stop,at1=-1,w1=0.,at2=-1,w2=0.,rate=0.):
    res=np.empty(3,np.float64)
    wide.measure(dt,tau,start,stop,at1,w1,at2,w2,rate,res.ctypes.data)
    return list(map(float,res))
def augment(row):
    mode,start,stop,tau,dt,w=[row[k] for k in ('case','start','stop','tau','dt','w')]
    if mode=='gate':
        alt=safe(dt,tau,start,stop,1,w)
        if row['graph']:
            at2=1+round(3/dt)
            combined=safe(dt,tau,start,stop,1,w,at2,1.)
            true=D(row['true_right'])+reference(dt,tau,start,stop,at2,1.)[0]
            row['wide_combined']=metrics(combined[0],true)
    elif mode=='MP': alt=safe(dt,tau,start,stop,1+round(3/dt),w)
    elif mode=='MR': alt=safe(dt,tau,start,stop,rate=w)
    row['wide_right']=metrics(alt[0],D(row['true_right']))
    if mode!='MR':
        row['wide_exact']=metrics(alt[1],D(row['true_exact']))
    else:
        row['wide_peak']=metrics(alt[2],D(row['true_peak']))
    return row
def graph_only(start,stop):
    dt=.1;tau=1.2
    nt=mk(dt,tau,graph=True,steps=stop)
    base(nt,start);advance(nt,1,fire=True);advance(nt,start-1);begin(nt);advance(nt,stop-start)
    schedule=types.SimpleNamespace(arrival_ticks=[],peaks=[],dt_ms=dt,target_gids=None)
    events=nt.verified_events(*nt.spikes());stats=nt.port_stats();src=nt.port_sources()
    report=sources.verify_sources(nt,events,schedule,stats,src,start)
    assert events.tolist()==[[1,0]]
    nt.close()
    ref=reference(dt,tau,start,stop,31,1.)[0]
    return dict(start=start,stop=stop,events=events.tolist(),checked='pass',report=report,
        true_right=str(ref),rounded_right=float(ref),graph=metrics(src['delivered'][0,1,0,2],ref),
        merged=metrics(stats[1,0,2],ref),wide_right=metrics(safe(dt,tau,start,stop,31,1.)[0],ref))
def late_gate(dt,tau,stop):
    steps=round(.5/dt);start=stop-steps
    targ='Lat_I_NO_L'
    nt=mk(dt,tau,target=targ,steps=steps)
    base(nt,start)
    h=D(str(dt))
    spec1=spec.TUSSpec('direct_lcn',480.,1.,100.,1.,(targ,))
    ex=tus.AcousticExposure('direct_lcn',1.,480.,100.,1.,targ,onset_ms=float(h*(stop-2)),stop_ms=float(h*(stop-1)))
    s=tus.ExposureSchedule(spec1,ex,.5/dt,dt,steps,stop//steps,verify_native=True)
    for j in range(stop//steps):
        if nt._tick==start: begin(nt)
        s.deliver(nt,j)
        advance(nt,steps)
    receipt=s.receipt(nt)
    assert s.arrival_ticks==[stop-1] and s.peaks==[1.]
    stats=nt.port_stats();src=nt.port_sources()
    checked=attempt(lambda:sources.verify_sources(nt,nt.verified_events(*nt.spikes()),s,stats,src,start))
    nt.close()
    true=reference(dt,tau,start,stop,stop-1,1.)[0]
    return dict(dt=dt,tau=tau,start=start,stop=stop,checked=checked,
        true_right=str(true),rounded_right=float(true),receipt=receipt,
        measured=metrics(src['delivered'][1,1,0,2],true),
        gate_ref=metrics(sources._gate_stats(s,start,stop,tau)[2],true),
        wide_right=metrics(safe(dt,tau,start,stop,stop-1,1.)[0],true))
def clock():
    n=sum(row[0] for row in par['populations'].values())
    delay=max(row[4] for row in (*par['scaffold_paths'].values(),*par['new_paths'].values()))
    slots=(2**31-1)//(4*n)
    # Include the absolute tolerance on tick equality in the bound.
    bound=delay/(slots-2+1.e-8);tau=par['slow_rate_tau_ms'];unphysical=1.e-15
    return dict(cells=n,delay_ms=delay,max_slots=slots,lower_step_bound=bound,
        rate_tau=tau,rate_upper_bound=math.exp(-bound/tau),
        tiny_dt_math=unphysical,tiny_dt_rate=math.exp(-unphysical/tau),
        ticks_check=attempt(lambda:neu._ticks(delay,unphysical)),
        standalone_rate=attempt(lambda:term._sources(np.zeros(10),1.,'MR',unphysical,tau,0)),
        alpha_clock=[dict(dt=.1,tau=t,h=h,q=math.exp(-h*.1/t),ok=sys.float_info.min<=math.exp(-h*.1/t)<1) for t in (1.e15,1.e16) for h in (1.,.5)])
def rounding():
    u=D(u64min);k=1
    # Two components in (0.25,0.5) ULP, each rounds to zero, total rounds to positive.
    for start in range(8980,9120):
        ref=reference(.1,1.2,start,start+100,1,1.)[0]
        if u/4<ref<u/2:
            return dict(start=start,stop=start+100,unit=str(u),right=str(ref),
                individual=float(ref),sum_individual=float(ref)+float(ref),merged=float(ref+ref),wide_merged=safe(.1,1.2,start,start+100,1,1.,1,1.)[0])
    raise AssertionError
cases=[]
for i in [5,8400,8650,8750,8950,9000,9600]:
    cases.append(augment(gate(i,real_schedule=True)))
for i in [3755,3760,3765]:
    cases.append(augment(gate(i,tau=.5,real_schedule=True)))
for i in [8750,8950,9000]:
    cases.append(augment(gate(i,w=1.e15,real_schedule=True)))
for i in [8600,8750,9000,9100]:
    cases.append(augment(gate(i,graph=True)))
for i in [8750,9000,9600]:
    cases.append(augment(gate(i,solver=0,real_schedule=True)))
for i in [5,7200,7300,7400,7500,7600]:
    cases.append(augment(projection(i)))
for i in [3785,3790,3795]:
    cases.append(augment(projection(i,tau=.5)))
for i in [10000,710000,720000,725000,734000,750000]:
    cases.append(augment(projection(i,mode='MR')))
other=dict(clock=clock(),rounding=rounding(),graph_only=[graph_only(i,i+100) for i in (9000,9600)],
           late=[late_gate(.002,3.64,20000),late_gate(.01,3.64,20000)])
checks=[v for r in cases+other['graph_only']+other['late'] for k,v in r.items() if k.startswith('wide_')]
verification=dict(total_cases=len(cases),additional_cases=len(other['graph_only'])+len(other['late']),
    original_rejected=sum(x['checked']!='pass' for x in cases),wide_checks=len(checks),
    wide_same_rounded=sum(int(v['same_rounded']) for v in checks),
    wide_close=sum(int(v['close_1e10']) for v in checks),wide_positive=sum(int(v['same_positive']) for v in checks))
result=dict(revision=REV,source_sha256=READ,system=platform.platform(),python=sys.version,numpy=np.__version__,
            ldbl_mant_minexp_maxexp=fmt.tolist(),compiler=sp.check_output(['cc','--version'],text=True).splitlines()[0],
            summary=verification,cases=cases,extra=other)
(HERE/'evidence.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
print(json.dumps(verification,indent=2));print(other['clock']);print(other['rounding'])
for case in cases:
    if case['case']=='gate': print(*[case[k] for k in ('case','start','tau','w','solver','graph','rounded_right')],*[case[k]['value'] for k in ('injected','gate_ref','wide_right')],case['checked'])
    else: print(*[case[k] for k in ('case','start','tau','w','solver','rounded_right')],*[case[k]['value'] for k in ('native','analytical_right','wide_right')],case['checked'])
for row in other['graph_only']:print('unlabelled',row['start'],row['rounded_right'],row['graph']['value'],row['checked'])
for row in other['late']:print('late',row['dt'],row['rounded_right'],row['gate_ref']['value'],row['checked'])
assert all(v['close_1e10'] and v['same_positive'] for v in checks)
assert any(r['checked']=='pass' and r['rounded_right']>0 and r.get('injected',r.get('native'))['value']==0. for r in cases)
assert other['rounding']['sum_individual']==0 and other['rounding']['merged']==u64min
assert other['graph_only'][1]['rounded_right']==0 and other['graph_only'][1]['graph']['value']>0
assert other['late'][0]['checked']!='pass'
