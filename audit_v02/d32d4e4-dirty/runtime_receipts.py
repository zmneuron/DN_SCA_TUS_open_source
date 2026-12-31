from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from dn_sca_tus.config import load_yaml
from dn_sca_tus.circuit import ReferenceNetwork, InputReplay
from dn_sca_tus.acoustics import AcousticField
root=Path('DN_SCA_TUS'); h=load_yaml(root/'configs/healthy.yaml'); s=load_yaml(root/'configs/sca.yaml'); t=load_yaml(root/'configs/tus.yaml'); e=load_yaml(root/'configs/experiments.yaml')
net=ReferenceNetwork(h,s,t,condition='Healthy_TUS',seed=e['seed'],dt_ms=.1,duration_ms=500,tus_enabled=True)
res=net.run()
replay=InputReplay(h,duration_ms=500,seed=e['seed'])
charge={}
for dt in (.1,.05,.025):
 r=replay.currents_for_dt(dt)
 charge[str(dt)]={p:{'expected_pa_ms':r.event_charge_expected_pa_ms[p],'discrete_pa_ms':r.event_charge_discrete_pa_ms[p],'relative_error':abs(r.event_charge_discrete_pa_ms[p]-r.event_charge_expected_pa_ms[p])/r.event_charge_expected_pa_ms[p]} for p in ('PC','MF')}
alpha={}
for a in (1.0,0.0):
 ss=dict(s); ss['pc_inhibition_retention_alpha']=a
 rr=ReferenceNetwork(h,ss,t,condition='SCA_sham',seed=e['seed'],dt_ms=.1,duration_ms=300,tus_enabled=False).run()
 alpha[str(a)]={'spike_counts':dict(rr.spike_counts),'projection_event_charge_ns_ms':dict(rr.projection_event_charge_ns_ms)}
f=AcousticField(**dict(t['acoustic']))
report={'topology_manifest':res.topology_manifest,'common_input_hash':res.common_input_hash,'projection_event_counts':dict(res.projection_event_counts),'projection_event_charge_ns_ms':dict(res.projection_event_charge_ns_ms),'mean_tus_current_pa':dict(res.mean_tus_current_pa),'input_charge_by_dt':charge,'alpha_checks':alpha,'acoustic':f.metadata(),'trace_shapes':{p:{'spikes':list(v.shape),'voltage':list(res.trace_population_voltage[p].shape),'tus':list(res.trace_population_tus_current[p].shape)} for p,v in res.trace_population_spikes.items()}}
Path('audit_v02/d32d4e4-dirty/runtime_receipts.json').write_text(json.dumps(report,indent=2,sort_keys=True))
print(json.dumps(report,indent=2,sort_keys=True))
