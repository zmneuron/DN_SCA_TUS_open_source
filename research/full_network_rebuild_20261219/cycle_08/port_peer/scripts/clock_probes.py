"""Public runner API and floating point gate boundaries."""
import pathlib,os,json,math
import numpy as np
from dn_sca_tus.full_network import FullNetworkRunner,build_default_manifest,AcousticExposure
from dn_sca_tus.full_network.tus import ExposureSchedule
out=pathlib.Path(os.environ['OUT'])/'results'
m=build_default_manifest()
spec=next(x for x in m.tus_routes if x.route=='direct_lcn')
def save(tag,r,raw):
    (out/(tag+'.json')).write_text(json.dumps(raw['receipt'],indent=2,allow_nan=False)+'\n')
    np.savez_compressed(out/(tag+'.npz'),times=raw['spike_times'],ids=raw['spike_ids'],stats=raw['port_stats'],**raw['port_sources'])
def exposure(t0,t1):
    return AcousticExposure('direct_lcn',500.,480.,1000.,1.,'Lat_E_L',t0,t1)
def record(r,raw):
    gid=raw['population_gids']['Lat_E_L'][0]
    info=r.exposure_delivery
    return dict(reported_duration=r.duration_ms,native_duration=r.command_clock['native_end_tick']*r.numerics['dt_ms'],
        nominal_observation=r.terminal_window_ms,actual_observation=[r.port_observation['source_split'][k]*r.numerics['dt_ms'] for k in ('start_tick','stop_tick')],
        recorded_blocks=r.tus_active_blocks,on_ms=info['on_ms'],events_integrated=info['integrated_events_per_cell'],
        peak_integrated=info['integrated_peak_sum_nS_per_cell'],events_pending=info['pending_events_per_cell'],
        delivered_area=float(raw['port_sources']['delivered'][1,gid,0,2]),gate_verification=info['native_queue_verified'],
        source_verification=r.port_observation['source_split']['synthetic_gate_history_checked'])
report={}
runner=FullNetworkRunner(m,dt_ms=.1,seed=321082)
runner.dt_ms=.05 # ordinary public attribute assignment before a new run; cached steps not recomputed.
r,raw=runner.run_raw('D_TUS',duration_ms=1.,observation_start_ms=.5,record_inputs=True,exposure=exposure(0.,None),tus_gain_nS_per_pa=1e-5)
save('cached_steps',r,raw)
report['cached_steps']=record(r,raw)
assert report['cached_steps']['native_duration']==.5 and report['cached_steps']['reported_duration']==1.
runner=FullNetworkRunner(m,dt_ms=.1,seed=321082)
r,raw=runner.run_raw('D_TUS',duration_ms=.5,record_inputs=True,exposure=exposure(.3,.1+.2),tus_gain_nS_per_pa=1e-5)
save('ulp_pulse',r,raw)
report['ulp_pulse']=record(r,raw)
report['ulp_pulse']['float_width_ms']=(.1+.2)-.3
report['ulp_pulse']['ulp_ms']=math.ulp(.3)
assert report['ulp_pulse']['events_integrated']==1
class Mock:
    _tick=0
    @staticmethod
    def population_gids(name):return np.array([0])
    @staticmethod
    def inject(*args):return 0
for tag,t in [('literal',.3),('computed',.1+.2)]:
    s=ExposureSchedule(spec,exposure(0.,t),1.e-5,.1,5,1)
    s.deliver(Mock(),0)
    report[tag]=dict(ticks=s.arrival_ticks,peaks=s.peaks,scheduled=s.scheduled,total=s.receipt()['integrated_peak_sum_nS_per_cell'])
print(json.dumps(report,indent=2))
(out/'clock_probes.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
