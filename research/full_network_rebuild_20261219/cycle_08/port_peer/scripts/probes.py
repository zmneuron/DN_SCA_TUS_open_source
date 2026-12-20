"""Short adversarial cases for c4096460. No code mutation or monkeypatch used."""
import os,math,pathlib,json,traceback
from dataclasses import asdict
import numpy as np
from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest,NetworkState,four_network_exchange_raw
from dn_sca_tus.full_network.tus import ExposureSchedule
from dn_sca_tus.full_network.source_ports import verify_sources
out=pathlib.Path(os.environ['OUT'])/'results'
m=build_default_manifest()
seed=321082
spec=next(r for r in m.tus_routes if r.route=='direct_lcn')
def ex(target='Lat_E_L',left=0.,right=1.,duty=1.):
    return AcousticExposure('direct_lcn',500.,480.,1000.,duty,target,left,right)
def save_json(filename,payload):
    (out/filename).write_text(json.dumps(payload,indent=2,allow_nan=False)+'\n')
def save_run(tag,raw):
    save_json(tag+'.json',raw['receipt'])
    np.savez_compressed(out/(tag+'.npz'),times=raw['spike_times'],ids=raw['spike_ids'],stats=raw['port_stats'],**raw['port_sources'])
def duplicate_before_start():
    dt=.1
    runner=FullNetworkRunner(m,seed=seed,dt_ms=dt)
    net=runner._backend({})
    try:
        start=10
        net.track_port_sources(start)
        sched=ExposureSchedule(spec,ex(),1e-5,dt,5,3,verify_native=True)
        # Duplicate block 0, omit equally long active block 1; observe after both.
        for block in range(3):
            if block==2:net.observe_ports()
            if block==0:
                sched.deliver(net,0)
                sched.deliver(net,0)
            if block==2:sched.deliver(net,2)
            net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        info=sched.receipt(net)
        events=net.verified_events(*net.spikes())
        stats=net.port_stats()
        sources=net.port_sources()
        result=verify_sources(net,events,sched,stats,sources,start)
        np.savez_compressed(out/'duplicate.npz',events=events,stats=stats,**sources)
        save_json('duplicate.json',dict(exposure_receipt=info,verified_sources=result,actual_arrival_ticks=sched.arrival_ticks))
        gid=int(net.population_gids('Lat_E_L')[0])
        area=float(sources['delivered'][1,gid,0,2])
        def alpha_area(ticks):
            return math.fsum(dt*0.001*((k-t)*dt/1.2)*math.exp(1-(k-t)*dt/1.2) for k in range(11,16) for t in ticks if k>t)
        correct=alpha_area(range(1,11))
        wrong=alpha_area(sched.arrival_ticks)
        assert math.isclose(area,wrong,rel_tol=1e-12) and not math.isclose(area,correct,rel_tol=1e-5)
        assert info['native_queue_verified'] and result['synthetic_gate_history_checked']
        return dict(status='accepted_duplicate_pre_window',declared_ticks=list(range(1,11)),actual_ticks=sched.arrival_ticks,
          reported_verified=result['synthetic_gate_history_checked'],reported_integrated=info['integrated_events_per_cell'],
          expected_centroid_ms=.55,actual_centroid_ms=info['integrated_peak_centroid_ms'],correct_area_nS_ms=correct,
          accepted_area_nS_ms=area,relative_error=(area-correct)/correct)
    finally:net.close()
def underflow_exchange():
    params=dict(disease_input=NetworkState('D',{},{}),tus_input=NetworkState('U',{}, {},'direct_lcn',ex(right=.5),1e-5),
        disease_intrinsic={'Lat_E_L':{'tau_ex_ms':.00005}},tus_intrinsic={'Lat_E_L':{'tau_ex_ms':1.2}},
        seed=seed,dt_ms=.1,exchange_ms=.5,duration_ms=1.,start_ms=0.,metric='injected_ex_area_nS_ms',
        comparison_mode='isolated_synthetic_exposure')
    res,raws=four_network_exchange_raw(m,**params)
    result={}
    for s,raw in raws.items():
        save_run('tau_'+s,raw)
        u=raw['port_sources']['delivered'][1,raw['population_gids']['Lat_E_L'],0,:]
        assert np.array_equal(u,np.broadcast_to(u[0],u.shape))
        result[s]=dict(peak_sum_nS=float(u[0,1]),area_nS_ms=float(u[0,2]),calls=int(u[0,0]),peak_count_checked=raw['receipt']['port_observation']['source_split']['synthetic_gate_history_checked'],
            integrated_peak_nS=raw['receipt']['exposure_delivery']['integrated_peak_sum_nS_per_cell'],
            max_hG_over_C=raw['receipt']['numerics']['max_hG_over_C'])
    info=dict(mode=res.input_comparison['mode'],isolated=res.input_comparison['isolated_synthetic_exposure'],
        per_target=result,same_stats_as_sham_D=np.array_equal(raws['DD']['port_stats'],raws['UD']['port_stats']),
        same_raster_as_sham_D=raws['DD']['receipt']['spike_sha256']==raws['UD']['receipt']['spike_sha256'],
        sampled_decay=math.exp(-.1/.00005),expected_continuous_area_D_per_target=math.e*.00005*.005,
        Lat_decomposition=res.decompositions['Lat_E_L']['injected_ex_area_nS_ms']['all'])
    save_json('tau_exchange.json',dict(info=info,comparison=res.input_comparison))
    assert info['isolated'] and result['UD']['area_nS_ms']==0. and result['UD']['peak_sum_nS']>0 and result['UU']['area_nS_ms']>0
    return info
def mr_collision():
    dt=.1
    runner=FullNetworkRunner(m,seed=seed,dt_ms=dt,mode='MR')
    receipt,raw=runner.run_raw('D_TUS',duration_ms=8.,observation_start_ms=1.,record_inputs=True,
        exposure=ex('Lat_I_local_L',left=.15,right=8.),tus_gain_nS_per_pa=1e-5)
    save_run('collision_mr',raw)
    a=raw['port_sources']['arrivals']
    g,i,s=raw['port_sources']['delivered']
    combined=raw['port_stats']
    loc=raw['population_gids']['Lat_I_local_L']
    vl=raw['population_gids']['VL_R']
    merge=(g+i+s)[loc,0,0]-combined[loc,0,0]
    assert merge.sum()>0 and (merge==g[loc,0,0]).all()
    assert np.all(i[loc,0,0]==70) and np.all(combined[loc,0,0]==70)
    assert np.allclose(combined[loc,0,1:3],(g+i)[loc,0,1:3],rtol=1e-12,atol=0)
    assert np.all(a[0,vl,3,1]>=0.) and np.all(g[vl,0,1]==a[0,vl,0,1])
    gate=receipt.exposure_delivery
    assert gate['pending_events_per_cell']==1 and gate['last_arrival_tick']==80
    # Independently reconstruct the non-pulse Lat-to-VL rate from weighted arrived spikes.
    net=runner._backend({})
    try:
        edges=net.edges[net.edges[:,4]==3,:]
        gid=np.rint(raw['spike_times']/dt).astype(int)
        excit=np.zeros((len(vl),80))
        for src,dst,pid,lag,r in edges:
            arrival=gid[raw['spike_ids']==src]+lag
            excit[dst-vl[0],arrival[arrival<80]]+=1.
        assert np.array_equal(excit[:,10:].sum(axis=1),a[0,vl,3,1])
        ratio=math.exp(-dt/100.)
        z=np.arange(80)
        direct=np.stack([.1*(12*60./1000)*ratio**(z+1)+(1-ratio)*np.convolve(y,ratio**z)[:80] for y in excit])
        kernel=(z+1)*dt*np.exp(1-(z+1)*dt)
        rates=np.stack([np.convolve(y,kernel)[:80] for y in direct])
        e1=float(np.max(abs(direct[:,10:].sum(axis=1)-s[vl,0,1])))
        e2=float(np.max(abs(rates[:,10:].sum(axis=1)*dt-s[vl,0,2])))
        assert e1<1e-12 and e2<1e-12
        np.savez_compressed(out/'mr_reference.npz',arrived_latin=excit,delivered_surrogate=direct,conductance=rates)
    finally:net.close()
    return dict(status='PASS',graph_injected_local_collisions=int(merge.sum()),vl_latin_contacts=int(a[0,vl,3,0].sum()),
       local_ex_bins=int(combined[loc,0,0].sum()),local_ex_injected=int(i[loc,0,0].sum()),local_ex_graph=int(g[loc,0,0].sum()),
       surrogate_bins=int(s[vl,0,0].sum()),surrogate_peak_max_abs_delta=e1,surrogate_area_max_abs_delta=e2,
       pending_per_target=gate['pending_events_per_cell'],pending_peak_per_target=gate['pending_peak_nS_per_cell'],
       integrated_events_per_target=gate['integrated_events_per_cell'])
def mutable_runner():
    runner=FullNetworkRunner(m,seed=seed,dt_ms=.1,mode='MP')
    def provider(t):
        runner.mode='MR'
        runner.dt_ms=.05
        runner.seed=999
        return np.zeros(4),0.,np.zeros((4,4)),np.zeros(4)
    r,raw=runner.run_raw('D_sham',duration_ms=.5,record_inputs=True,input_provider=provider)
    save_run('mutable',raw)
    return dict(status='accepted_receipt_drift',actual_seed=seed,reported_seed=r.seed,actual_mode='MP',reported_mode=r.mode,
      vl_latin=r.port_observation['source_split']['vl_latin'],reported_dt_ms=r.dt_ms,actual_dt_ms=r.numerics['dt_ms'],
      clock_dt_ms=r.command_clock['dt_ms'],reported_end_tick=r.command_clock['native_end_tick'],
      implied_duration_ms=r.command_clock['native_end_tick']*r.dt_ms,reported_duration_ms=r.duration_ms)
d={}
for f in [duplicate_before_start,underflow_exchange,mr_collision,mutable_runner]:
    try:d[f.__name__]=f()
    except BaseException:
        d[f.__name__]=dict(exception=traceback.format_exc())
    print(f.__name__,d[f.__name__],flush=True)
    save_json('short_probes.json',d)
if any('exception' in x for x in d.values()):raise AssertionError('see short_probes.json')
