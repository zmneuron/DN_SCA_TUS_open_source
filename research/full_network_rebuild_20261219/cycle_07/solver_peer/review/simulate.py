"""Isolated simulations for independent numerical review. All inputs are synthetic."""
from pathlib import Path
import json, os
from dataclasses import asdict
import numpy as np
from dn_sca_tus.full_network import (
    NetworkState, build_default_manifest, four_network_exchange_raw,
    AcousticExposure, FullNetworkRunner, cell_endpoints, roster, summarize_cells
)
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.ports import port_endpoints

S0=20261219
DT=(.1,.05,.025,.0125)
SEEDS=(S0,S0+1,S0+2)
M=build_default_manifest()
L='Lat_E_L'
PC='purkinje_to_dn_excitatory_glutamatergic'
C=Path(os.environ['CASE_CACHE'])
def write(name, obj):
    (C/name).write_text(json.dumps(obj,sort_keys=True,allow_nan=False))
def tag(seed,dt):
    return f"{seed}-{round(dt*10000)}"
def save(name,r):
    d=r['receipt']
    ticks=np.rint(r['spike_times']/d['dt_ms']).astype('<i4')
    np.savez(C/(name+'.npz'),tick=ticks,gid=r['spike_ids'],stats=r['port_stats'])
    write(name+'.json',d)
def simulate():
    net=NeuralCircuit(seed=S0,structure_seed=M.seed,dt_ms=.1)
    try:
        np.savez(C/'graph.npz',edges=net.edges,params=net._fp,ip=net._ip)
        write('graph.json',dict(pathways=net.pathways,groups={p:net.population_gids(p).tolist() for p in net.population_names}))
    finally:
        net.close()
    # The two inputs differ in PC projection peak only, neither includes ultrasound.
    # M axis differs only in Lat excitatory cell nominal bias.
    for s in SEEDS:
        for h in (DT if s==S0 else DT[:3]):
            print('four-state',s,h,flush=True)
            res,raw=four_network_exchange_raw(M,seed=s,dt_ms=h,duration_ms=500.,start_ms=100.,
                disease_input=NetworkState("D",{PC:1.1},{}),tus_input=NetworkState("U",{PC:.9},{}),
                disease_intrinsic={L:{"bias_pA":185.}},tus_intrinsic={L:{"bias_pA":190.}},
                metric="firing_rate_hz",record_inputs=True)
            t=tag(s,h)
            for k,v in raw.items(): save(t+'-'+k,v)
            write(t+'-exchange.json',res.to_dict())
    # Distinguish exact zero, tiny positive and reference synthetic drives.
    for h in DT[:3]:
        for key,gain in [('zero',0.),('tiny',1.e-100),('standard',1.e-5)]:
            print('gate',key,h,flush=True)
            rr=FullNetworkRunner(M,seed=S0,dt_ms=h)
            rec,raw=rr.run_raw('D_TUS',duration_ms=100.,record_inputs=True,observation_start_ms=20.,
                 exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.5,L,20.,80.),tus_gain_nS_per_pa=gain)
            save(tag(S0,h)+'-'+key,raw)
            groups=roster(raw)
            x=cell_endpoints(raw,20.)
            x.update(port_endpoints(raw['port_stats'],groups,h,80.))
            focus=summarize_cells(x,groups)[L]
            write(tag(S0,h)+'-'+key+'-ports.json',{k:v if np.isfinite(v) else None for k,v in focus.items()})
    for ex in (.5,1.):
        print('repeat',ex,flush=True)
        rec,raw=FullNetworkRunner(M,seed=S0,dt_ms=.1,exchange_ms=ex).run_raw('D_TUS',duration_ms=100.,
                   record_inputs=True,observation_start_ms=20.,
                   exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.5,L,20.,80.),tus_gain_nS_per_pa=1.e-5)
        save('repeat'+str(ex),raw)
if __name__=='__main__': simulate()
