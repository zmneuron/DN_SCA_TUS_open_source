"""Collect matched synthetic route and history controls on the unmodified network."""
import argparse
from collections import deque
import json
from pathlib import Path
import struct
from unittest.mock import patch

import numpy as np

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend.neural import NeuralCircuit
from network_artifacts import RESEARCH, context, fresh, index, npz, save
from network_rescore import ARCHIVE_DIGEST, read_graph
from network_spike_support import gid_digest, require

BASE=RESEARCH/"cycle_13"
EARLY=RESEARCH/"cycle_04/routes_01/protocol.json"
SEED=20261219
CFA="CFA_L23E_R"
IO="IO_L"
LAT="Lat_E_L"
SERIAL=struct.Struct("<qiiid")
DURATION=180.
START=120.5
# Deliberately avoid a separate carrier, pressure or amplitude search.
CASES={
    "sham":("sham",None,0,None),
    "cfa":("off_focus",CFA,1,"A"),
    "cfa_high":("off_focus",CFA,1.75,"A"),
    "io":("off_focus",IO,1,"A"),
    "io_high":("off_focus",IO,1.75,"A"),
    "io_b":("off_focus",IO,1,"B"),
    "io_label":("sensory_auditory",IO,1,"A"),
    "direct":("direct_lcn",LAT,1,"A"),
    "mf":("sensory_auditory","MF_L",1,"A"),
    "pc":("off_focus","PC_L",1,"A"),
}


def closure(pairs,initial):
    downstream={}
    for a,b in pairs:
        downstream.setdefault(a,[]).append(b)
    queue=deque(map(int,initial))
    seen=set(queue)
    while queue:
        for gid in downstream.get(queue.popleft(),()):
            if gid not in seen:
                queue.append(gid)
                seen.add(gid)
    return np.array(sorted(seen),dtype="<i4")


def topology(folder,manifest):
    """Direct GID graph, not a population adjacency approximation."""
    gid_hash,groups,links,old,paths=read_graph()
    model=FullNetworkRunner(manifest,seed=SEED)
    net=model._backend({}, {})
    try:
        edges=net.edges.copy()
        require(np.array_equal(old,edges),"current addresses, receptors or lags differ")
        for row in net.pathways:
            prior=paths[row["path_id"]]
            require(all(prior[k]==row[k] for k in ("peak_nS","source","target","receptor","name",
                    "delay_ms","n_edges","tau_rec_ms","initial_u","initial_x","U")),"path data changed")
        gain=np.array([p["peak_nS"] for p in net.pathways])
        tau=net._fp[:,7].copy()
    finally:
        net.close()
    incidence=edges[gain[edges[:,2]]>0,:2].tolist()
    ancestors=closure([(b,a) for a,b in incidence],groups[LAT])
    arrays=dict(edges=edges,peak_nS=gain,tau_ex_ms=tau,lat_ancestors=ancestors)
    counts={}
    for population in sorted({case[1] for case in CASES.values()}-{None}):
        targets=closure(incidence,groups[population])
        arrays["from_"+population]=targets
        counts[population]=dict(reachable=len(targets),gid_digest=gid_digest(targets),
            lat_e=len(np.intersect1d(targets,groups[LAT])),
            lat_ancestors=len(np.intersect1d(targets,ancestors)),
            vl=len(np.intersect1d(targets,groups["VL_R"])))
    false_bridge=[int(groups[CFA][0]),int(groups[LAT][0])]
    forced=closure(incidence+[false_bridge],groups[CFA])
    ok=(counts[CFA]["lat_ancestors"]==0 and counts[CFA]["vl"]>0 and counts[IO]["lat_e"]>0
        and len(np.intersect1d(forced,groups[LAT]))>0)
    npz(folder/"reachability.npz",**arrays)
    save(folder/"graph.json",dict(archive=ARCHIVE_DIGEST,address_digest=gid_hash,
        address_rows=len(edges),positive_rows=len(incidence),positive_pathways=int(np.count_nonzero(gain>0)),
        lat_ancestors=len(ancestors),targets=counts,fictitious_edge_only=false_bridge,
        lat_e_after_fictitious=len(np.intersect1d(forced,groups[LAT])),passed=ok))
    print("positive contacts",len(incidence),"diagnostic",ok,"reachable",counts,flush=True)
    require(ok,"structural negative prerequisite")


def run_arm(folder,model,name,h,prefix=0.):
    route,target,mult,recipe=CASES[name]
    options={"duration_ms":DURATION+prefix,"record_inputs":True,"observation_start_ms":START+prefix,
             "tus_route_override":route}
    if target:
        earlier=json.loads(EARLY.read_text())["cases"]["direct"]
        _,_,pressure,gain,carrier=earlier
        rate,duty={"A":(12.5,.75),"B":(20.,.8)}[recipe]
        options.update(exposure=AcousticExposure(route,pressure,carrier,rate,duty,target,20.+prefix,160.+prefix),
                       tus_gain_nS_per_pa=gain*mult,synthetic_opt_in=True)
    storage=bytearray()
    verify=NeuralCircuit.check_injection
    def post_check(net,serial,gid,tick,receptor,peak):
        verify(net,serial,gid,tick,receptor,peak)
        storage.extend(SERIAL.pack(serial,gid,tick,receptor,peak))
    with patch.object(NeuralCircuit,"check_injection",post_check):
        receipt,raw=model.run_raw("D_TUS" if target else "D_sham",**options)
    calls=np.frombuffer(storage,dtype=[("serial","<i8"),("gid","<i4"),("tick","<i4"),
                                       ("port","<i4"),("peak","<f8")])
    require(len(calls)==receipt.exposure_delivery["native_injection_count"],"native call count")
    require(np.array_equal(calls["serial"],np.arange(1,len(calls)+1)),"native order")
    t=np.rint(raw["spike_times"]/h).astype("<i4")
    events=np.column_stack((t,raw["spike_ids"])).astype("<i4")
    require(gid_digest(events)==receipt.spike_sha256,"event digest")
    save(folder/"receipt.json",raw["receipt"])
    npz(folder/"raw.npz",events=events,stats=raw["port_stats"],**raw["port_sources"],
        **{"call_"+k:calls[k] for k in calls.dtype.names})
    index(folder)
    print(name,h,"native checked",len(calls),"events",len(events),flush=True)
    return raw["receipt"],events


def guard(sham,trial):
    _,groups,_,_,_=read_graph()
    a,b=sham
    c,d=trial
    latest=c["exposure_delivery"]
    require(latest["target_population"]==CFA and latest["native_injection_count"]>0 and
            c["port_observation"]["source_split"]["injected_positive_calls"]>0,"absent intervention")
    def lat(x):
        return x[np.isin(x[:,1],groups[LAT])]
    require(lat(b).tobytes()==lat(d).tobytes(),"CFA change reached Lat")
    require(all(a[k]==c[k] for k in ("external_input_sha256","terminal_dose","terminal_window",
                                     "terminal_projection")),"indirect terminal mismatch")


def main(folder,delayed=False):
    prefix=2000. if delayed else 0.
    cases={k:v for k,v in CASES.items() if not delayed or k!="io_label"}
    grid=[.1] if delayed else [.1,.05,.025]
    cfg=context(__file__,EARLY,BASE/"route_native_protocol.md",BASE/"route_onset_protocol.md",
                BASE/"route_scope_peer/REPORT_zh.md",
                Path(__file__).with_name("network_rescore.py"),Path(__file__).with_name("network_spike_support.py"))
    save(folder/"configuration.json",dict(**cfg,cases=cases,seed=SEED,mode="MP",dt_ms=grid,prefix_ms=prefix,
         solver="euler",start_ms=START+prefix,duration_ms=DURATION+prefix,scope="synthetic audit only"))
    manifest=build_default_manifest()
    topology(folder,manifest)
    progress=[]
    for h in grid:
        model=FullNetworkRunner(manifest,seed=SEED,dt_ms=h,mode="MP",exchange_ms=.5,membrane_solver="euler")
        for name in (cases if h==.1 else ("io","io_b")):
            label=f"{round(h*1000):03d}_{name}"
            arm=fresh(folder/label)
            try:
                result=run_arm(arm,model,name,h,prefix)
                if name=="sham":
                    reference=result
                if name in ("cfa","cfa_high"):
                    guard(reference,result)
            except Exception as e:
                save(folder/"failure.json",dict(label=label,completed=progress,error=type(e).__name__,detail=str(e)))
                raise
            progress.append(label)
    save(folder/"receipt.json",dict(completed=progress,n=len(progress),early_negative_checked=True,
         biological_validation=False,animal_count=0,independent_review=False))
    index(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--delayed",action="store_true")
    args=p.parse_args()
    main(fresh(args.output),args.delayed)
