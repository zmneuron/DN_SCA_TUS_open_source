from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from dn_sca_tus.circuit.topology import Edge, Topology
from dn_sca_tus.synapses.runtime import SparseSynapseRuntime
from dn_sca_tus.cells import POPULATION_COUNTS, POPULATION_ORDER

def make():
    e=Edge('e1','pc_dn_e','PC','DN_E',100,460,1.0,0.5,'GABA',2.0,-75.0,True)
    return Topology(POPULATION_COUNTS,(e,),{},'synthetic','synthetic')
def vecs():
    spikes={p:np.zeros(POPULATION_COUNTS[p],dtype=bool) for p in POPULATION_ORDER}
    volts={p:np.full(POPULATION_COUNTS[p],-60.0) for p in POPULATION_ORDER}
    return spikes,volts
# Correct scheduling would pass a spike at its physical occurrence t=0 to runtime at t=0.
rt_correct=SparseSynapseRuntime(make(),stp_config={'pc_dn_e':{'U':.2,'tau_rec_ms':800.0,'tau_facil_ms':0.0}})
correct=[]
for i in range(8):
    t=i*.1; sp,v=vecs()
    if i==0: sp['PC'][0]=True
    _,g=rt_correct.step(time_ms=t,dt_ms=.1,spikes_by_population=sp,voltages_mv=v)
    correct.append({'t_ms':t,'g_dn_e':float(g['DN_E'][0])})
# Formal network ordering passes previous_spikes. The physical spike at t=0 is seen at t=.1.
rt_formal=SparseSynapseRuntime(make(),stp_config={'pc_dn_e':{'U':.2,'tau_rec_ms':800.0,'tau_facil_ms':0.0}})
formal=[]
previous={p:np.zeros(POPULATION_COUNTS[p],dtype=bool) for p in POPULATION_ORDER}
for i in range(8):
    t=i*.1; sp,v=vecs()
    if i==1: previous['PC'][0]=True
    _,g=rt_formal.step(time_ms=t,dt_ms=.1,spikes_by_population=previous,voltages_mv=v)
    formal.append({'t_ms':t,'g_dn_e':float(g['DN_E'][0])})
    previous={p:np.zeros(POPULATION_COUNTS[p],dtype=bool) for p in POPULATION_ORDER}
out={'correct_physical_schedule':correct,'formal_previous_spike_schedule':formal,'correct_first_delivery_ms':next(x['t_ms'] for x in correct if x['g_dn_e']>0),'formal_first_delivery_ms':next(x['t_ms'] for x in formal if x['g_dn_e']>0),'extra_delay_ms':next(x['t_ms'] for x in formal if x['g_dn_e']>0)-next(x['t_ms'] for x in correct if x['g_dn_e']>0)}
Path('audit_v02/d32d4e4-dirty/source_spike_schedule_check.json').write_text(json.dumps(out,indent=2,sort_keys=True))
print(json.dumps(out,indent=2,sort_keys=True))
