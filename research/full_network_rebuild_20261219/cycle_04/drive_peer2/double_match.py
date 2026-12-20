"""A construction satisfying two linear controls while changing the EX event train."""
from pathlib import Path
import math,json,hashlib,sys
import numpy as np
from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest
from dn_sca_tus.full_network.tus import ExposureSchedule
from dn_sca_tus.full_network.backend.neural import NeuralCircuit
root=Path(__file__).parent
out=root/sys.argv[1];out.mkdir(exist_ok=False)
par=json.loads(Path('src/dn_sca_tus/full_network/backend/neural_parameters.json').read_text())
manifest=build_default_manifest()
seed=20261219;pop='Lat_E_L';rt='direct_lcn'
spec=next(x for x in manifest.tus_routes if x.route==rt)
u=.1/par['populations'][pop][8]
def kernel(t):
    return .1*math.fsum((k*u)*math.exp(1.-k*u) for k in range(1,21-t))
q=(kernel(5)-kernel(17))/(kernel(1)-kernel(17))
def sha(raw): return hashlib.sha256(raw).hexdigest()
def save(name,result):
    with (out/name).open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
info={'q':q,'kernel':{str(t):kernel(t) for t in (1,5,17)},'feasible':.5<=q<1,
      'script_sha256':sha(Path(__file__).read_bytes()),'prereg_sha256':sha((root/'addendum.md').read_bytes()),
      'biological_validation':False,'animal_count':0,'pressure_calibrated':False}
if not info['feasible']:
    save('result.json',info)
    sys.exit(1)
pulses={'single':AcousticExposure(rt,500.,480.,1000.,.1,pop,.4,.5),
        'split':AcousticExposure(rt,500.,480.,625.,q/16,pop,0.,1.6+.1*(1-q))}
zero=np.zeros(4),0.,np.zeros((4,4)),np.zeros(4)
def run(case,isolated):
    stim=pulses[case]
    tag=case+('_isolated' if isolated else '_native')
    if isolated:
        paths={**par['scaffold_paths'],**par['new_paths']}
        b=NeuralCircuit(seed=seed,dt_ms=.1,exchange_ms=.5,overrides=dict.fromkeys(paths,0.))
        sched=ExposureSchedule(spec,stim,1e-5,.1,5,4)
        try:
            b.observe_ports()
            for block in range(4):
                sched.deliver(b,block);b.advance(*zero)
            s=sched.receipt();gids=b.population_gids(pop);stats=b.port_stats()
            times,ids=b.spikes();term=b.terminal_dose()
        finally:b.close()
    else:
        runner=FullNetworkRunner(manifest,seed=seed,dt_ms=.1,exchange_ms=.5)
        receipt,raw=runner.run_raw('D_TUS',exposure=stim,tus_gain_nS_per_pa=1e-5,duration_ms=2.,record_inputs=True)
        s=receipt.exposure_delivery;gids=raw['population_gids'][pop];stats=raw['port_stats']
        times,ids=raw['spike_times'],raw['spike_ids'];term=receipt.terminal_dose
    events=np.column_stack((np.rint(times/.1),ids)).astype('<i4')
    np.savez_compressed(out/(tag+'.npz'),ports=stats,events=events)
    result={'name':tag,'n_addresses':len(gids),'ex_positive_bins':int(stats[gids,0,0].sum()),
            'ex_peak_nS':math.fsum(stats[gids,0,1]),'ex_area_nS_ms':math.fsum(stats[gids,0,2]),
            'spike_count':len(events),'raster_sha256':sha(events.tobytes()),
            'port_sha256':sha(stats.tobytes()),'terminal':term,'schedule':s}
    return result
for kind,isolate in [('isolated',True),('native',False)]:
    x=run('single',isolate);y=run('split',isolate)
    info[kind]=dict(single=x,split=y,delta_P=y['ex_peak_nS']-x['ex_peak_nS'],
                    delta_A=y['ex_area_nS_ms']-x['ex_area_nS_ms'],
                    different_schedules=x['schedule']['scheduled_spatial_tick_peak_sha256']!=y['schedule']['scheduled_spatial_tick_peak_sha256'],
                    different_positive_bins=x['ex_positive_bins']!=y['ex_positive_bins'],
                    same_raster=x['raster_sha256']==y['raster_sha256'],same_terminal=x['terminal']==y['terminal'])
    print(kind,x['ex_positive_bins'],y['ex_positive_bins'],x['ex_peak_nS'],y['ex_peak_nS'],
          x['ex_area_nS_ms'],y['ex_area_nS_ms'],info[kind]['same_raster'],info[kind]['same_terminal'])
r=info['isolated']
info['counterexample']=max(abs(r['delta_P']),abs(r['delta_A']))<=1e-9 and (r['different_schedules'] or r['different_positive_bins'])
save('result.json',info)
print('q',q,'counterexample',info['counterexample'])
sys.exit(int(not info['counterexample']))
