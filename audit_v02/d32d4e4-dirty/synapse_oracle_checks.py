from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from dn_sca_tus.circuit.topology import Edge, Topology
from dn_sca_tus.synapses.runtime import SparseSynapseRuntime
from dn_sca_tus.cells import POPULATION_COUNTS, POPULATION_ORDER

def topology(delay):
    source=100 # first PC gid after MF=100
    target=460 # first DN_E gid after MF+PC=460
    e=Edge('e1','pc_dn_e','PC','DN_E',source,target,1.0,delay,'GABA',2.0,-75.0,True)
    return Topology(POPULATION_COUNTS,(e,),{},'synthetic','synthetic')
def spikes(name): return {p:np.zeros(POPULATION_COUNTS[p],dtype=bool) for p in POPULATION_ORDER}
def volt(): return {p:np.full(POPULATION_COUNTS[p],-60.0) for p in POPULATION_ORDER}
out={}
for delay in (0.5,0.55):
 rt=SparseSynapseRuntime(topology(delay),stp_config={'pc_dn_e':{'U':.2,'tau_rec_ms':800.0,'tau_facil_ms':0.0}})
 observed=[]
 for i in range(10):
  t=i*.1; sp=spikes('x')
  if i==0: sp['PC'][0]=True
  cur, g=rt.step(time_ms=t,dt_ms=.1,spikes_by_population=sp,voltages_mv=volt())
  observed.append({'t':t,'g':float(g['DN_E'][0]),'i':float(cur['DN_E'][0])})
 out[str(delay)]={'observed':observed,'counts':dict(rt.projection_event_counts),'charge':dict(rt.projection_event_charge_ns_ms)}
Path('audit_v02/d32d4e4-dirty/synapse_oracle_checks.json').write_text(json.dumps(out,indent=2,sort_keys=True))
print(json.dumps(out,indent=2,sort_keys=True))
