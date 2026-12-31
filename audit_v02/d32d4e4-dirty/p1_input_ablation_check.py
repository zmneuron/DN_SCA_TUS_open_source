from __future__ import annotations
import copy,json,sys
from pathlib import Path
ROOT=Path('/tmp/dn_sca_tus_audit_v02_20261230_1547/DN_SCA_TUS').resolve(); sys.path.insert(0,str(ROOT/'src'))
from dn_sca_tus.config import load_yaml
from dn_sca_tus.circuit import ReferenceNetwork
h=load_yaml(ROOT/'configs/healthy.yaml'); s=load_yaml(ROOT/'configs/sca.yaml'); t=load_yaml(ROOT/'configs/tus.yaml')
base=ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=20261230,dt_ms=.1,duration_ms=100,tus_enabled=False).run()
abl=copy.deepcopy(h)
for pop in abl['populations']:
    abl['inputs']['event_rates_hz'][pop]=0.0
    abl['inputs']['event_peak_pa'][pop]=0.0
    abl['inputs']['noise_sd_pa']=0.0
for spec in abl['topology']['projections']:
    spec['enabled']=False
no=ReferenceNetwork(abl,s,t,condition='Healthy_sham',seed=20261230,dt_ms=.1,duration_ms=100,tus_enabled=False).run()
out={'default':dict(base.spike_counts),'dc_only_no_events_no_noise_no_synapses':dict(no.spike_counts),'default_rates_hz':dict(base.mean_rate_hz),'dc_only_rates_hz':dict(no.mean_rate_hz)}
p=Path(__file__).with_name('p1_input_ablation_check.json'); p.write_text(json.dumps(out,indent=2,sort_keys=True),encoding='utf-8'); print(json.dumps(out,indent=2))
