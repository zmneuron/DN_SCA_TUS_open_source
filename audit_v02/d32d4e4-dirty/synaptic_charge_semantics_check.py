from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np
from dn_sca_tus.circuit.topology import Edge, Topology
from dn_sca_tus.synapses.runtime import SparseSynapseRuntime
from dn_sca_tus.cells import POPULATION_COUNTS, POPULATION_ORDER
edge=Edge('e1','pc_dn_i_no','PC','DN_I_NO',100,722,1.0,0.0,'GABA_SLOW',37.0,-75.0,True)
topo=Topology(POPULATION_COUNTS,(edge,),{},'synthetic','synthetic')
rt=SparseSynapseRuntime(topo,stp_config={'pc_dn_i_no':{'U':.2,'tau_rec_ms':800.0,'tau_facil_ms':0.0}})
volt={p:np.full(POPULATION_COUNTS[p],-60.0) for p in POPULATION_ORDER}
expected_current_area=0.0
rows=[]
for i in range(11):
 t=i*.1; sp={p:np.zeros(POPULATION_COUNTS[p],dtype=bool) for p in POPULATION_ORDER}
 if i==0: sp['PC'][0]=True
 cur,g=rt.step(time_ms=t,dt_ms=.1,spikes_by_population=sp,voltages_mv=volt)
 expected_current_area += float(g['DN_I_NO'][0])*.1
 rows.append({'t_ms':t,'g_ns':float(g['DN_I_NO'][0])})
reported=rt.projection_event_charge_ns_ms['pc_dn_i_no']
out={'reported_event_charge_ns_ms':reported,'numerically_integrated_conductance_ns_ms_0_to_1ms':expected_current_area,'analytic_truncated_area_ns_ms':.2*37*(1-math.exp(-1/37)),'rows':rows,'semantic_mismatch_factor':reported/expected_current_area}
Path('audit_v02/d32d4e4-dirty/synaptic_charge_semantics_check.json').write_text(json.dumps(out,indent=2,sort_keys=True)); print(json.dumps(out,indent=2,sort_keys=True))
