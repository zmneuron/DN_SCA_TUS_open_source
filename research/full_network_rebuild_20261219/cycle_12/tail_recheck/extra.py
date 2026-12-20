"""Additional two-cell probes outside the frozen set. C and candidate Python read only from git."""
from fixture import *
def native_schedule(dt,tau,target,start,stop,arrival,w=1.,solver=1):
    steps=round(.5/dt)
    assert start%steps==stop%steps==0
    assert sys.float_info.min<=math.exp(-dt/tau)<1
    assert not solver or sys.float_info.min<=math.exp(-.5*dt/tau)<1
    nt=mk(dt,tau,target=target,steps=steps,solver=solver)
    base(nt,start)
    h=D(str(dt))
    spec1=spec.TUSSpec('direct_lcn',480.,1.,100.,1.,(target,))
    ex=tus.AcousticExposure('direct_lcn',1.,480.,100.,1.,target,onset_ms=float(h*(arrival-1)),stop_ms=float(h*arrival))
    schedule=tus.ExposureSchedule(spec1,ex,.5*w/dt,dt,steps,stop//steps,verify_native=True)
    for j in range(stop//steps):
        if nt._tick==start: begin(nt)
        schedule.deliver(nt,j)
        advance(nt,steps)
    receipt=schedule.receipt(nt)
    assert schedule.arrival_ticks==[arrival] and len(schedule.peaks)==1
    w=schedule.peaks[0]
    stats=nt.port_stats();src=nt.port_sources()
    checked=attempt(lambda:sources.verify_sources(nt,nt.verified_events(*nt.spikes()),schedule,stats,src,start))
    guard=nt._area_guards(start)[:,1,0].tolist()
    nt.close()
    a,b=reference(dt,tau,start,stop,arrival,w)
    weights,exacts=term._alpha_weights(np.array([arrival]),dt,tau,start,stop,extended=True)
    raw=sources._gate_stats(schedule,start,stop,tau)
    return dict(dt=dt,tau=tau,start=start,stop=stop,checked=checked,w=w,offset=start-arrival,
        true_right=str(a),rounded_right=float(a),true_exact=str(b),rounded_exact=float(b),receipt=receipt,guard=guard,
        measured=metrics(src['delivered'][1,1,0,2],a),merged=metrics(stats[1,0,2],a),dtype=str(weights.dtype),
        q=math.exp(-dt/tau),delta_ln_q=str(D(math.exp(-dt/tau)).ln()+D(dt)/D(tau)),
        gate_ref=metrics(raw[2],a),term_right=metrics(weights[0]*np.longdouble(w),a),term_exact=metrics(exacts[0]*np.longdouble(w),b))
def coincident():
    # Shift both impulses by 34 ticks to allow a real graph release and block-aligned window.
    a,s,t=35,9070,9170
    nt=mk(.1,1.2,graph=True,steps=t)
    base(nt,s);advance(nt,4);nt.inject('Lat_E_L',0,31,0,1.);advance(nt,1,True);advance(nt,s-5);begin(nt);advance(nt,t-s)
    events=nt.verified_events(*nt.spikes());stats=nt.port_stats();src=nt.port_sources()
    assert events.tolist()==[[5,0]]
    sched=types.SimpleNamespace(arrival_ticks=[a],peaks=[1.],dt_ms=.1,target_gids=np.array([1]))
    checks=sources.verify_sources(nt,events,sched,stats,src,s)
    guards=nt._area_guards(s)[:,1,0]
    nt.close()
    ref=reference(.1,1.2,s,t,a,1.)[0]
    merged=stats[1,0,2];each=src['delivered'][:,1,0,2]
    assert float(ref)==0 and float(ref*2)==u64min and merged==u64min and not np.any(each)
    return dict(checked='pass',report=checks,start=s,stop=t,arrival=a,events=events.tolist(),
        each_true=str(ref),each=each.tolist(),merged=float(merged),guards=guards.tolist(),rel_guard=float(abs(guards[0]/sum(guards[1:])-1)))
def bare_rate_clock():
    # No miniature graph needed to test the pre-allocation early exit. Pass valid small arrays.
    nt=mk(.1,1.2,steps=5)
    tiny=lib.neural_new(2,1,33,1e-15,100.,60.,*[v.ctypes.data for v in nt._native_buffers])
    if tiny: lib.neural_free(tiny)
    nt.close()
    return dict(step_ms=1e-15,q=math.exp(-1e-15/100),rejected=not bool(tiny))
if __name__=='__main__':
    result=dict(revision=REV,coincident=coincident(),clock=bare_rate_clock(),gates=[],weak_MR=[])
    print('coincident', result['coincident'],flush=True)
    print('bare_clock',result['clock'],flush=True)
    for z,w in [(360.,1.),(373.,1.),(375.,1.),(380.,1.e30)]:
        row=native_schedule(.1,.1/z,'Lat_E_L',5,105,4,w)
        result['gates'].append(row)
        print('fast',z,row['w'],row['rounded_right'],row['measured']['value'],row['gate_ref']['value'],row['checked'],flush=True)
    for s in [394000,395000]:
        row=projection(s,w=1.e-150,mode='MR')
        result['weak_MR'].append(row)
        print('weak_MR',s,row['rounded_right'],row['native']['value'],row['analytical_right']['value'],row['rounded_peak'],row['native_peak']['value'],row['analytical_peak']['value'],row['checked'],flush=True)
    row=native_schedule(.0005,3.64,'Lat_I_NO_L',2_920_000,2_921_000,1)
    result['gates'].append(row)
    print('fine',row['rounded_right'],row['measured']['value'],row['measured']['rel_to_float'],row['gate_ref']['value'],row['checked'],flush=True)
    (HERE/'extra.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
