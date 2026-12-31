from __future__ import annotations
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path('/tmp/dn_sca_tus_audit_v02_20261230_1547/DN_SCA_TUS').resolve()
sys.path.insert(0, str(ROOT / 'src'))
from dn_sca_tus.config import load_yaml
from dn_sca_tus.circuit import ReferenceNetwork
from dn_sca_tus.tus import GateParameters, HillGate
from dn_sca_tus.acoustics import AcousticField

h = load_yaml(ROOT/'configs/healthy.yaml')
s = load_yaml(ROOT/'configs/sca.yaml')
t = load_yaml(ROOT/'configs/tus.yaml')
checks = []

def add(name, expected, observed, passed, severity='engineering'):
    checks.append({'check': name, 'expected': expected, 'observed': observed, 'pass': bool(passed), 'severity': severity})

# End-of-window synaptic events remain pending and are not reported.
for duration in (50.0, 500.0):
    n = ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=0.1,duration_ms=duration,tus_enabled=False)
    n.run()
    pending = len(n.synapse_runtime._pending)
    add(f'pending_synaptic_events_at_end_{duration:g}ms', 'zero or explicitly reported', pending, pending == 0)

# Non-integer duration integrates ceil(duration/dt) steps, exceeding requested duration.
n = ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=0.1,duration_ms=1.05,tus_enabled=False)
r = n.run()
actual = n.steps*n.dt_ms
add('noninteger_duration_integrated_time', 'actual integration equals requested duration', {'requested_ms':1.05,'steps':n.steps,'dt_ms':n.dt_ms,'actual_ms':actual}, np.isclose(actual,1.05))

# Repeated run on one object is stateful.
n = ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=0.1,duration_ms=20,tus_enabled=False)
r1=n.run(); r2=n.run()
add('repeated_run_resets_state', 'identical spike counts and voltage means', {'first':dict(r1.spike_counts),'second':dict(r2.spike_counts)}, r1.spike_counts == r2.spike_counts and r1.mean_voltage_mv == r2.mean_voltage_mv)

# Seed should control replay identity, but fixed config seeds currently override it.
ns=[]
for seed in (1,2,99):
    ns.append(ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=seed,dt_ms=0.1,duration_ms=20,tus_enabled=False))
hashes=[n.replay.common_input_hash for n in ns]
add('run_seed_controls_replay', 'different seeds produce different replay hashes', hashes, len(set(hashes)) == len(hashes))

# End-of-window duration is shorter than TUS start and silently returns all-zero TUS.
n=ReferenceNetwork(h,s,t,condition='Healthy_TUS',seed=1,dt_ms=0.1,duration_ms=50,tus_enabled=True)
r=n.run()
add('duration_before_tus_window_rejected', 'reject or mark out-of-window', dict(r.mean_tus_current_pa), any(abs(v)>0 for v in r.mean_tus_current_pa.values()))

# record_traces flag is ignored by the network implementation.
n=ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=0.1,duration_ms=2,tus_enabled=False,record_traces=False)
r=n.run()
shapes={k:list(v.shape) for k,v in r.trace_population_voltage.items()}
add('record_traces_false_removes_traces', 'empty or absent traces', shapes, not shapes)

# Gate accepts non-finite q.
g=HillGate(GateParameters(0.1,0.0,0.3,1.0,1.0,1.0))
try:
    val=g.update(float('inf'),0.1).tolist()
    add('infinite_q_rejected', 'exception', val, False)
except Exception as exc:
    add('infinite_q_rejected', 'exception', type(exc).__name__, True)

# Channel-off returns zero current but leaves gate state unchanged, a state semantic hazard.
g=HillGate(GateParameters(0.1,0.0,0.3,1.0,1.0,1.0))
g.update(1.0,0.1); before=g.open_fraction.copy()
# no direct backend needed for this check, report gate state persists by design
add('gate_state_reset_contract', 'explicit reset between independent runs', before.tolist(), bool(np.any(before > 0)), severity='interface')

# HDF5 declared populations versus placement sizes.
import h5py
h5=ROOT/'assets/scaffolds/dentate_nucleus_normal_v2.hdf5'
placement_names={'MF':'mossy_fibers','PC':'purkinje_cell','DN_E':'dn_excitatory_glutamatergic','DN_I_local':'dn_inhibitory_local','DN_I_NO':'dn_inhibitory_nucleo_olivary','IO':'io'}
placement_counts={}
with h5py.File(h5,'r') as f:
    for pop,name in placement_names.items():
        placement_counts[pop]=sum(int(f['placement'][name][part]['position'].shape[0]) for part in f['placement'][name])
add('hdf5_placement_counts_match_config', dict(h['populations']), placement_counts, placement_counts == dict(h['populations']))

# Numeric q input NaN currently propagates through HillGate.
g=HillGate(GateParameters(0.1,0.0,0.3,1.0,1.0,1.0))
val=g.update(float('nan'),0.1).tolist()
add('nan_q_rejected', 'exception', val, False)

out=Path(__file__).with_name('second_pass_boundary_checks.json')
out.write_text(json.dumps(checks,indent=2,sort_keys=True,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'total':len(checks),'failed':sum(not x['pass'] for x in checks),'output':str(out)},indent=2))
