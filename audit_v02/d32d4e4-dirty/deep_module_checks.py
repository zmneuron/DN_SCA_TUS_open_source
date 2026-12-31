from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np
from dn_sca_tus.acoustics import AcousticField
from dn_sca_tus.tus import GateParameters, HillGate
from dn_sca_tus.config import load_yaml
from dn_sca_tus.circuit import ReferenceNetwork

root=Path('DN_SCA_TUS'); h=load_yaml(root/'configs/healthy.yaml'); s=load_yaml(root/'configs/sca.yaml'); t=load_yaml(root/'configs/tus.yaml'); exp=load_yaml(root/'configs/experiments.yaml')
out=[]
def add(name, expected, observed, detail=''):
    out.append({'check':name,'expected':expected,'observed':observed,'pass':observed==expected,'detail':detail})
# zero-pressure protocol
try:
    f=AcousticField(0.0,100000.0,5e6,1000.0,.5,60.0,200.0,260.0)
    add('zero_pressure_constructible','accepted','accepted')
except Exception as e:
    add('zero_pressure_constructible','accepted','rejected',repr(e))
# short TUS run should not silently pass without entering window
try:
    n=ReferenceNetwork(h,s,t,condition='Healthy_TUS',seed=1,dt_ms=.1,duration_ms=50,tus_enabled=True)
    r=n.run(); nonzero=any(abs(v)>1e-12 for v in r.mean_tus_current_pa.values())
    add('duration_before_tus_window','reject_or_explicit_block','accepted_silent_zero' if not nonzero else 'accepted_with_tus', {'currents':dict(r.mean_tus_current_pa)})
except Exception as e:
    add('duration_before_tus_window','reject_or_explicit_block','rejected',repr(e))
# record_traces flag is ignored
try:
    n=ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False,record_traces=False)
    r=n.run(); add('record_traces_false_disables_trace_output','no_trace_output','trace_output_present', {'shape':{k:list(v.shape) for k,v in r.trace_population_voltage.items()}})
except Exception as e: add('record_traces_false_disables_trace_output','no_trace_output','error',repr(e))
# sham condition can be run with TUS enabled
try:
    n=ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=300,tus_enabled=True)
    r=n.run(); nonzero=any(abs(v)>1e-12 for v in r.mean_tus_current_pa.values())
    add('sham_forces_tus_off','zero_tus','tus_current_present' if nonzero else 'zero_tus',dict(r.mean_tus_current_pa))
except Exception as e: add('sham_forces_tus_off','zero_tus','error',repr(e))
# NaN q is accepted by gate
try:
    g=HillGate(GateParameters(.1,0,.3,1,.2,.3)); x=g.update(float('nan'),.1); add('nan_q_rejected','rejected','accepted',x.tolist())
except Exception as e: add('nan_q_rejected','rejected','rejected',repr(e))
# NaN input event rate is accepted by InputReplay/ReferenceNetwork
try:
    hh=load_yaml(root/'configs/healthy.yaml'); hh['inputs']['event_rates_hz']['PC']=float('nan')
    n=ReferenceNetwork(hh,s,t,condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False)
    add('nan_event_rate_rejected','rejected','accepted')
except Exception as e: add('nan_event_rate_rejected','rejected','rejected',repr(e))
# NaN projection weight is accepted by topology loader/runtime constructor
try:
    hh=load_yaml(root/'configs/healthy.yaml'); hh['synapses']['projection_defaults']['pc_dn_e']['weight_ns']=float('nan')
    n=ReferenceNetwork(hh,s,t,condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False)
    add('nan_projection_weight_rejected','rejected','accepted')
except Exception as e: add('nan_projection_weight_rejected','rejected','rejected',repr(e))
# config windows are present but runner source does not consume windows_ms
runner=(root/'src/dn_sca_tus/experiments/runner.py').read_text()
add('experiment_windows_used_by_runner','referenced','referenced' if 'windows_ms' in runner else 'not_referenced')
# record_tus gate states absent from NetworkResult
n=ReferenceNetwork(h,s,t,condition='Healthy_TUS',seed=1,dt_ms=.1,duration_ms=300,tus_enabled=True)
r=n.run(); add('gate_state_exported','present','present' if hasattr(r,'trace_population_gate_cat') else 'missing')
# duration window check in ReferenceNetwork
network=(root/'src/dn_sca_tus/circuit/network.py').read_text()
add('network_rejects_duration_before_acoustic_end','present','present' if 'end_ms' in network and 'duration_ms <' in network else 'missing')
Path('audit_v02/d32d4e4-dirty/deep_module_checks.json').write_text(json.dumps(out,indent=2,sort_keys=True,default=str))
print(json.dumps(out,indent=2,sort_keys=True,default=str))
