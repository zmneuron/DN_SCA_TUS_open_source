"""Read-only independent isolated receiver assays at a pinned git revision. Run with python3 -B."""
from decimal import Decimal as D, getcontext
import sys, os, json, hashlib, math, types, subprocess as sp, pathlib, platform, ctypes as ct
import numpy as np
getcontext().prec = 110
HERE=pathlib.Path(__file__).resolve().parent
os.environ['TMPDIR']=str(HERE)
REPO='/root/work/DN_SCA_TUS_full_network_rebuild'
REV='14423066868be8e1cf04868b848f771f1e956544'
BASE='src/dn_sca_tus/full_network/'
READ={}
def gitblob(path):
    body=sp.check_output(['git','-C',REPO,'show',REV+':'+BASE+path])
    READ[path]=hashlib.sha256(body).hexdigest()
    return body
def load(mod,path=None):
    m=types.ModuleType(mod)
    m.__package__=mod.rpartition('.')[0]
    m.__file__=str(HERE/('virtual_'+mod+'.py'))
    sys.modules[mod]=m
    if path is not None:
        exec(compile(gitblob(path),REV+':'+BASE+path,'exec'),m.__dict__)
    return m
load('audit');load('audit.backend')
neu=load('audit.backend.neural','backend/neural.py')
spec=load('audit.spec','spec.py')
tus=load('audit.tus','tus.py')
ports=load('audit.ports','ports.py')
term=load('audit.terminal','terminal.py')
sources=load('audit.source_ports','source_ports.py')
par=json.loads(gitblob('backend/neural_parameters.json'))
# Feed exact C blob to the compiler via stdin. The original ctypes binding sets the ABI.
def compile_kernel(args,check):
    assert args[:5]==['cc','-std=c99','-O3','-fPIC','-shared']
    assert args[5].endswith('neural_kernel.c') and str(HERE) in args[-1]
    return sp.run(args[:5]+['-x','c','-']+args[6:],input=gitblob('backend/neural_kernel.c'),check=check)
neu.subprocess=types.SimpleNamespace(run=compile_kernel)
lib=neu._library()
z4=np.zeros(4)
z44=np.zeros((4,4))
u64min=math.ulp(0.)
def mk(dt,tau,target='Lat_E_L',graph=False,weight=1.,mode='MP',solver=1,rate=60.,steps=5):
    # A synthetic, quiescent two-cell fixture. GID 0 can be made to emit at t=1 once.
    nt=neu.NeuralCircuit.__new__(neu.NeuralCircuit)
    nt._lib=lib; nt._ctx=None;nt._solver_index=solver;nt._membrane_solver=neu.MEMBRANE_SOLVERS[solver]
    nt.dt_ms=dt;nt._nstep=steps;nt._tick=0;nt._observation=None;nt._source_start=None
    nt._wave_charge=np.zeros(4);nt._wave_audit=None;nt.mode=mode
    source='Lat_E_L' if target=='VL_R' else 'PC_L'
    nt.cells=[dict(gid=0,population=source),dict(gid=1,population=target)]
    nt._lookup={source:np.array([0]),target:np.array([1])}
    nt.starts=np.full(23,2)
    nt._ip=np.array([[neu.POPULATIONS.index(source),-1,-1,0],[neu.POPULATIONS.index(target),-1,-1,0]],np.int32)
    nt._fp=np.array([[140,7,-65,-45,-65,1,0,1,2,3,-65,0,0],[140,7,-65,-45,-65,1,0,tau,2,3,-65,0,0]],float)
    nt._offset=np.array([0,int(graph),int(graph)],np.int32)
    lag=round(3/dt);port=3 if target=='VL_R' else 0
    nt._edge4=np.array([[1,0,lag,port]],np.int32)
    nt.edges=np.array([[0,1,0,lag,port]],np.int32)[:int(graph)]
    nt.pathways=[dict(peak_nS=weight,tau_rec_ms=0,delay_ms=3.,path_id=0)] if graph else []
    nt._paths=np.array([[weight,0,0,0,1]],float)
    nt.population_counts=np.zeros(22,np.int64)
    nt._input=np.zeros(28);nt._motor=np.zeros((4,4));nt._units=np.zeros((4,4,8))
    arrays=(nt._ip,nt._fp,nt._offset,nt._edge4,nt._paths,nt.population_counts,nt._input,nt._motor,nt._units)
    nt._native_buffers=arrays;nt._nslots=max(lag+3,6)
    nt._ctx=lib.neural_new(2,1,nt._nslots,dt,100.,rate,*[v.ctypes.data for v in arrays])
    assert nt._ctx and lib.neural_set_membrane(nt._ctx,solver)
    return nt
def advance(nt,n,fire=False):
    if n: nt.advance(z4,0,z44,z4,neural_steps=n,dc_pA=[1e6,0.] if fire else None)
def base(nt,start):
    nt.track_port_sources(start)
def begin(nt):
    nt.observe_ports();nt.begin_terminal_window()
def attempt(fun):
    try: fun(); return 'pass'
    except Exception as err: return type(err).__name__+': '+str(err)
def reference(dt,tau,start,stop,at,peak):
    # 110-digit arithmetic, binary64 input promoted exactly, then only one rounding at readout.
    if at >= stop or peak==0: return D(0),D(0)
    h=D(dt); t=D(tau); z=h/t;q=(-z).exp(); k=max(start-at,0);l=stop-at
    # Suffix of sum j q^j for j >= k+1 and integral of x exp(-x) for x >= k*z.
    def tail(i): return (q**(i+1)) * (1+i*(1-q))/((1-q)**2)
    def integ(i): return (q**i)*(1+i*z)
    w=D(peak)*D(1).exp()
    return w*h*z*(tail(k)-tail(l)), w*t*(integ(k)-integ(l))
def metrics(x,true):
    x=float(x); ref=float(true)
    return dict(value=x,hex=x.hex(),same_positive=(x>0)==(ref>0),
                same_rounded=x==ref, abs_err_ulp=float(abs(D(x)-D(ref))/D(math.ulp(ref))),
                rel_to_float=(float(abs(D(x)/D(ref)-1)) if ref else None),
                rel_to_real=(float(abs(D(x)/true-1)) if true else None),
                close_1e10=math.isclose(x,ref,rel_tol=1e-10,abs_tol=0.))
def gate(start,n=100,w=1.,tau=1.2,dt=.1,graph=False,solver=1,real_schedule=False):
    stop=start+n
    nt=mk(dt,tau,graph=graph,solver=solver,steps=5 if real_schedule else stop)
    base(nt,start)
    if real_schedule:
        assert not graph and stop%5==start%5==0
        ex=tus.AcousticExposure('direct_lcn',1.,480.,100.,1.,'Lat_E_L',stop_ms=dt)
        request=spec.TUSSpec('direct_lcn',480.,1.,100.,1.,('Lat_E_L',))
        sched=tus.ExposureSchedule(request,ex,.5*w/dt,dt,5,stop//5,verify_native=True)
        for j in range(stop//5):
            if nt._tick==start: begin(nt)
            sched.deliver(nt,j)
            advance(nt,5)
        receipt=sched.receipt(nt)
        assert sched.arrival_ticks==[1] and receipt['consumed_alpha_resolution_checked']
        w=sched.peaks[0]
    else:
        sched=types.SimpleNamespace(arrival_ticks=[1],peaks=[w],dt_ms=dt,target_gids=np.array([1]))
        nt.inject('Lat_E_L',0,1,0,w)
        if start==0: begin(nt)
        advance(nt,1,fire=graph)
        if start:
            advance(nt,start-1)
            begin(nt)
        advance(nt,stop-nt._tick)
    events=nt.verified_events(*nt.spikes())
    st=nt.port_stats(); src=nt.port_sources(); obs=src['delivered'][:,1,0,2]
    check=attempt(lambda:sources.verify_sources(nt,events,sched,st,src,start))
    linear=attempt(lambda:sources._check_areas(nt,st[:,:,2],src['delivered'][:,:,:,2],start))
    guard=nt._area_guards(start)[:,1,0]
    gate_ref=sources._gate_stats(sched,start,stop,tau)[2]
    a,b=reference(dt,tau,start,stop,1,w)
    r,s=term._alpha_weights(np.array([1]),dt,tau,start,stop,extended=True)
    g=reference(dt,tau,start,stop,1+round(3/dt),1.)[0] if graph else D(0)
    native_state=nt.state(1)
    nt.close()
    return dict(case='gate',dt=dt,tau=tau,w=w,start=start,stop=stop,graph=graph,solver=solver,
        real_schedule=real_schedule, receipt=receipt if real_schedule else None, events=events.tolist(),checked=check,linearity=linear,
        true_right=str(a),true_exact=str(b),rounded_right=float(a),rounded_exact=float(b),
        active_peaks=src['delivered'][:,1,0,0].tolist(),g_end_nS=native_state['g_ex_nS'],
        injected=metrics(obs[1],a),graph_read=metrics(obs[0],g),combined=metrics(st[1,0,2],a+g),
        rounded_source_sum_only=float(sum(obs)),guards=guard.tolist(),combined_ref=float(a+g),gate_ref=metrics(gate_ref,a),
        term_right=metrics(r[0]*np.longdouble(w),a),term_exact=metrics(s[0]*np.longdouble(w),b))
def projection(start,n=100,w=1.,tau=1.,dt=.1,mode='MP',solver=1):
    stop=start+n
    nt=mk(dt,tau,target='VL_R',graph=True,weight=w,mode=mode,solver=solver,steps=stop)
    base(nt,start)
    if start==0: begin(nt)
    advance(nt,1,fire=mode=='MP')
    if start:
        advance(nt,start-1)
        begin(nt)
    advance(nt,stop-nt._tick)
    events=nt.verified_events(*nt.spikes())
    full=nt.terminal_dose(); win=nt.terminal_dose(window=True)
    st=nt.port_stats(); src=nt.port_sources()
    sched=types.SimpleNamespace(arrival_ticks=[],peaks=[],dt_ms=dt,target_gids=None)
    verify_sources=attempt(lambda:sources.verify_sources(nt,events,sched,st,src,start))
    lag=round(3/dt); p=term.Projection(mode,dt,lag,w,tau,60.,100.,1,(1,0),'isolated')
    records=[]
    check=attempt(lambda:records.append(p.evaluate(events,start,stop,full,win)))
    nt.close()
    mass=np.zeros(stop)
    if mode=='MP':
        mass[lag+1]=w
        a,b=reference(dt,tau,start,stop,lag+1,w)
        peak=D(0) if start>lag+1 else D(w)
    else:
        assert mode=='MR' and len(events)==0
        # Full analytic convolution of a decaying initial rate with a faster alpha filter.
        h=D(dt);z=h/D(tau); d=(-h/100).exp();q=(-z).exp();v=q/d
        C=D(w)*60/1000*h
        def g(k):
            fir=v*(1-(1+k*(1-v))*v**k)/(1-v)**2
            return C*D(1).exp()*z*d**(k+1)*fir
        a=h*sum(g(k) for k in range(start+1,stop+1))
        b=None
        peak=C*d**(start+1)*(1-d**n)/(1-d)
    terms=term._sources(mass,np.longdouble(w)*60/1000,mode,dt,100.,start)
    measured=term._measure(terms,dt,tau,start,stop,extended=True)
    def total(key): return float(sum(part[key] for part in measured.values()))
    return dict(case=mode,dt=dt,tau=tau,w=w,start=start,stop=stop,solver=solver,
        checked=check,verify_sources=verify_sources,events=events.tolist(),true_right=str(a),
        rounded_right=float(a),true_peak=str(peak),rounded_peak=float(peak),
        source_read=metrics(src['delivered'][0 if mode=='MP' else 2,1,0,2],a),native=metrics(win[term._FIELDS[2]],a),combined=metrics(st[1,0,2],a),
        native_peak=metrics(win[term._FIELDS[1]],peak),
        analytical_peak=metrics(total('delivered_peak_nS'),peak),analytical_right=metrics(total('area_right_nS_ms'),a),
        analytical_exact=metrics(total('area_exact_nS_ms'),b) if b is not None else None,
        true_exact=str(b),rounded_exact=float(b) if b is not None else None,
        projection_reports=records,full=full,window=win,active_peaks=src['delivered'][:,1,0,0].tolist())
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
        merged=metrics(stats[1,0,2],ref),case='graph_only')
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
        case='late',merged=metrics(stats[1,0,2],true))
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
