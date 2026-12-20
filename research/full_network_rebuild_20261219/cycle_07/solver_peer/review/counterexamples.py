"""Synthetic analytical controls. No source or parameter file is modified."""
import json,math,os
from hashlib import sha256
from pathlib import Path
import numpy as np
from dn_sca_tus.full_network import (NetworkState, FullNetworkRunner, four_network_exchange_raw,
    AcousticExposure, build_default_manifest, CurrentDrive, make_synthetic_waveform,
    replay_current, cell_endpoints, summarize_cells, roster)
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.tus import ExposureSchedule

S=20261219
M=build_default_manifest()
Out=Path(os.environ['CASE_EVIDENCE'])
LAT="Lat_E_L"
NO="Lat_I_NO_L"
PCNO="purkinje_to_dn_inhibitory_nucleo_olivary"
def write(name,body):
    (Out/name).write_text(json.dumps(body,sort_keys=True,indent=2,allow_nan=False)+'\n')
def inhibitory_trace(h,w):
    # 35 PC inputs, 0.5 first release, exact alpha samples on the right edge.
    # Conservative comparison step uses the same g sample but an exact affine membrane step.
    v=u=-50.; native=[]; alt=[]; refractory=0
    min_v=max_v=v; min_u=max_u=u; max_q=0.
    for i in range(1,round(10/h)+1):
        z=max(0,(i-1)*h-3.5)/1.14
        g=35*.5*w*z*math.exp(1-z)
        q=h*(1+g)/56
        max_q=max(max_q,q)
        eq=(-40.-80.*g)/(1+g)
        u=eq+(u-eq)*math.exp(-q)
        if u>=-39.: alt.append(i)
        min_u=min(min_u,u); max_u=max(max_u,u)
        if refractory: refractory-=1; continue
        v+=h/56*((-40.-v)+g*(-80.-v))
        min_v=min(min_v,v); max_v=max(max_v,v)
        if v>=-39.:
            native.append(i)
            v=-55.; refractory=round(3/h)
    return dict(euler_predicted_ticks=native,affine_predicted_ticks=alt,
       euler_raw_bounds_mV=[min_v,max_v],affine_bounds_mV=[min_u,max_u],peak_hG_over_C=max_q)
def inhib():
    to_no={p.backend_name:0. for p in M.pathways if p.target==NO}
    rows=[]
    for h in (.1,.05,.025,.0125):
        state=lambda w:NetworkState("drive",{**to_no,PCNO:w},{})
        intrinsic={'PC_L':{'init_mV':-50.01},NO:{'init_mV':-50.,'bias_pA':0.}}
        res,raw=four_network_exchange_raw(M,seed=S,dt_ms=h,duration_ms=10.,
            disease_input=state(.15),tus_input=state(100.),disease_intrinsic=intrinsic,tus_intrinsic=intrinsic,
            record_inputs=True,metric="firing_rate_hz")
        row=dict(dt_ms=h,delta_input_hz=res.decompositions[NO]['firing_rate_hz']['common']['delta_input'],
                 check_equal_intrinsic=(raw['DD']['receipt']['spike_sha256']==raw['DU']['receipt']['spike_sha256']
                          and raw['UD']['receipt']['spike_sha256']==raw['UU']['receipt']['spike_sha256']))
        for k,w in [('DD',.15),('UD',100.)]:
            a=raw[k]; ids=a['spike_ids']; ticks=np.rint(a['spike_times']/h).astype(int)
            gids=a['population_gids'][NO]
            one=ticks[ids==gids[0]]
            pred=inhibitory_trace(h,w)
            pc=ticks[np.isin(ids,a['population_gids']['PC_L'])]
            st=a['port_stats'][gids]
            row[k]=dict(weight_nS=w,simulated_spikes=int(np.isin(ids,gids).sum()),
                 all_cells_identical=all(np.array_equal(ticks[ids==g],one) for g in gids),
                 all_360_PC_once_at_tick_1=bool(len(pc)==360 and np.all(pc==1) and
                    len(np.unique(ids[np.isin(ids,a['population_gids']['PC_L'])]))==360),
                 all_112_receive_only_expected_in=bool(np.all(st[:,0,:]==0.) and np.all(st[:,2,:]==0.)
                    and np.all(st[:,1,0]==1) and np.allclose(st[:,1,1],35*.5*w,rtol=0,atol=1e-10)),
                 verified_graph=a["receipt"]["graph"]["verified"],spike_sha256=a["receipt"]["spike_sha256"],
                 observed_ticks_one_gid=one.tolist(),**pred)
        rows.append(row)
        print('inhibition',h,row['UD']['simulated_spikes'],row['UD']['observed_ticks_one_gid'],row['UD']['peak_hG_over_C'],flush=True)
    write("inhibition.json",dict(duration_ms=10,seed=S,intrinsic=intrinsic,paths_otherwise_zero=to_no,results=rows))
if __name__=='__main__':inhib()
