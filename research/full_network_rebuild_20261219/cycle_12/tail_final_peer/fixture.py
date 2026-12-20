"""Read-only independent isolated receiver assays at a pinned git revision. Run with python3 -B."""
from decimal import Decimal as D, getcontext
import sys, os, json, hashlib, math, types, subprocess as sp, pathlib, platform, ctypes as ct
import numpy as np
getcontext().prec = 110
HERE=pathlib.Path(__file__).resolve().parent
os.environ['TMPDIR']=str(HERE)
REPO='/root/work/DN_SCA_TUS_full_network_rebuild'
REV='bcdfd852a3c81eff32728b219eee35888b643459'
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
INITIAL=[]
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
    losses=np.array([-math.expm1(-dt/t) for t in nt._fp[:,7:10].flat],float)
    low=np.zeros(2)
    if graph and target=='VL_R' and weight<2.**-480:low[1]=math.ldexp(weight,256)*rate/1000
    verified=lib.neural_check_loss(nt._ctx,2,-math.expm1(-dt/100.),losses.ctypes.data,low.ctypes.data)
    INITIAL.append(dict(losses=losses.tolist(),rate_loss=-math.expm1(-dt/100.),rate_low=low.tolist(),verified=verified))
    assert verified==1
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
def native_schedule(dt,tau,target,start,stop,arrival,w=1.,solver=1,gain=None):
    steps=round(.5/dt)
    assert start%steps==stop%steps==0
    assert sys.float_info.min<=math.exp(-dt/tau)<1
    assert not solver or sys.float_info.min<=math.exp(-.5*dt/tau)<1
    nt=mk(dt,tau,target=target,steps=steps,solver=solver)
    base(nt,start)
    h=D(str(dt))
    spec1=spec.TUSSpec('direct_lcn',480.,1.,100.,1.,(target,))
    ex=tus.AcousticExposure('direct_lcn',1.,480.,100.,1.,target,onset_ms=float(h*(arrival-1)),stop_ms=float(h*arrival))
    schedule=tus.ExposureSchedule(spec1,ex,gain,dt,steps,stop//steps,verify_native=True)
    for j in range(stop//steps):
        if nt._tick==start: begin(nt)
        schedule.deliver(nt,j)
        advance(nt,steps)
    receipt=schedule.receipt(nt)
    assert schedule.arrival_ticks==[arrival] and len(schedule.peaks)==1
    w=schedule.peaks[0]
    stats=nt.port_stats();src=nt.port_sources()
    reports=[]
    checked=attempt(lambda:reports.append(sources.verify_sources(nt,nt.verified_events(*nt.spikes()),schedule,stats,src,start)))
    guard=nt._area_guards(start)[:,1,0].tolist()
    nt.close()
    a,b=reference(dt,tau,start,stop,arrival,w)
    weights,exacts=term._alpha_weights(np.array([arrival]),dt,tau,start,stop,extended=True)
    raw=sources._gate_stats(schedule,start,stop,tau)
    return dict(dt=dt,tau=tau,start=start,stop=stop,checked=checked,w=w,offset=start-arrival,
        true_right=str(a),rounded_right=float(a),true_exact=str(b),rounded_exact=float(b),receipt=receipt,guard=guard,source_report=reports,
        measured=metrics(src['delivered'][1,1,0,2],a),merged=metrics(stats[1,0,2],a),dtype=str(weights.dtype),
        q=math.exp(-dt/tau),delta_ln_q=str(D(math.exp(-dt/tau)).ln()+D(dt)/D(tau)),
        gate_ref=metrics(raw[2],a),term_right=metrics(weights[0]*np.longdouble(w),a),term_exact=metrics(exacts[0]*np.longdouble(w),b))
def graph_probe(dt,tau,start,stop,weight,target):
    lag=round(3/dt);at=lag+1
    nt=mk(dt,tau,target=target,graph=True,weight=weight,steps=stop)
    base(nt,start)
    # For the finer grid give the artificial driver a larger one-step command.
    nt.advance(z4,0,z44,z4,neural_steps=1,dc_pA=[2e4/dt,0.])
    advance(nt,start-1);begin(nt);advance(nt,stop-start)
    events=nt.verified_events(*nt.spikes())
    assert events.tolist()==[[1,0]]
    data=nt.port_sources();stats=nt.port_stats()
    no_external=types.SimpleNamespace(arrival_ticks=[],peaks=[],dt_ms=dt,target_gids=None)
    report=sources.verify_sources(nt,events,no_external,stats,data,start)
    nt.close()
    ref=reference(dt,tau,start,stop,at,weight)[0]
    rw,_=term._alpha_weights(np.array([at]),dt,tau,start,stop,extended=True)
    return dict(dt=dt,tau=tau,weight=weight,target=target,arrival=at,start=start,stop=stop,events=events.tolist(),term_right=metrics(rw[0]*np.longdouble(weight),ref),
        true_right=str(ref),rounded_right=float(ref),graph=metrics(data['delivered'][0,1,0,2],ref),
        merged=metrics(stats[1,0,2],ref),verify_sources='pass',report=report)
