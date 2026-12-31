from __future__ import annotations
import json
from pathlib import Path
from dn_sca_tus.config import load_yaml
from dn_sca_tus.circuit import ReferenceNetwork
root=Path('DN_SCA_TUS'); h=load_yaml(root/'configs/healthy.yaml'); s=load_yaml(root/'configs/sca.yaml'); t=load_yaml(root/'configs/tus.yaml')
n=ReferenceNetwork(h,s,t,condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=20,tus_enabled=False)
logs=[]; current_time=[None]; orig_runtime=n.synapse_runtime.step; orig_steps={name:state.step for name,state in n.populations.items()}
def runtime_step(*args,**kwargs):
    current_time[0]=kwargs['time_ms']
    spikes=kwargs['spikes_by_population']; logs.append({'kind':'runtime','time_ms':kwargs['time_ms'],'pc_prev_spikes':int(spikes['PC'].sum())})
    return orig_runtime(*args,**kwargs)
n.synapse_runtime.step=runtime_step
for name,state in n.populations.items():
    def make(orig,name):
        def wrapped(*args,**kwargs):
            result=orig(*args,**kwargs)
            if int(result.sum())>0: logs.append({'kind':'cell_spike','population':name,'time_ms':current_time[0],'count':int(result.sum())})
            return result
        return wrapped
    state.step=make(orig_steps[name],name)
r=n.run()
interesting=[x for x in logs if x.get('population')=='PC' or (x.get('kind')=='runtime' and x.get('pc_prev_spikes'))]
out={'interesting':interesting,'spike_counts':dict(r.spike_counts)}
Path('audit_v02/d32d4e4-dirty/actual_network_order_check.json').write_text(json.dumps(out,indent=2,sort_keys=True))
print(json.dumps(out,indent=2,sort_keys=True))
