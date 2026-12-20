"""Sparse directed latency bounds, observed influence and pathway cuts in the engineering graph."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from dn_sca_tus.full_network import build_default_manifest, DiseaseProfile, FullNetworkRunner
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PROTOCOL = RESEARCH/"cycle_06/protocol.md"
PEER = RESEARCH/"cycle_06/behavior_peer/results.json"
LATENCY_REFERENCE = RESEARCH/"cycle_06/motor_peer/path_validation.json"
SEEDS = (5,20261219,20261220)
LIMBS = ("LF","RF","LH","RH")
MUSCLES = ("protract","retract","flex","extend")
CUTS = ("intact","Lat_to_VL","CFA_L5_to_SpIN")
DT = .1


def groups(manifest):
    start=0
    roster={}
    for pop,n in manifest.population_counts.items():
        gids=np.arange(start,start+n,dtype=np.int32)
        roster[pop]=gids
        start+=n
        if pop in ("MN","SpIN","Ia","Skin"):
            for limb,block in zip(LIMBS,gids.reshape(4,-1)):
                roster[f"{pop}_{limb}"]=block
                if pop in ("MN","SpIN"):
                    for muscle,pool in zip(MUSCLES,block.reshape(4,-1)):
                        roster[f"{pop}_{limb}_{muscle}"]=pool
    return roster


def latency_graph(manifest,edges,cut,exc_only):
    enabled=np.array([p.peak_nS>0 and p.backend_name!=cut and (not exc_only or p.port!="IN")
                      for p in manifest.pathways])
    selected=edges[enabled[edges[:,2]]]
    # Minimum for coincident parallel projections. CSR summation would overstate latency.
    i,j,_,ticks,_=selected.T
    order=np.lexsort((ticks,j,i))
    ii,jj=i[order],j[order]
    first=np.r_[True,(ii[1:]!=ii[:-1]) | (jj[1:]!=jj[:-1])]
    graph=csr_matrix((ticks[order][first]+1,(ii[first],jj[first])),shape=(manifest.total_cells,)*2)
    return graph,len(selected)


def table(path,rows):
    with path.open("x",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=tuple(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def causal_onsets(graph, lat_ids, mn_ids, ticks, gids):
    """Earliest possible propagation from observed source changes and immediate parents."""
    first = np.full(graph.shape[0], np.inf)
    np.minimum.at(first, gids, ticks)
    start = lat_ids[np.isfinite(first[lat_ids])]
    # Distances in the full graph. A changed source can differ at its own first tick.
    bound = np.full_like(first, np.inf)
    if len(start):
        travel = dijkstra(graph, directed=True, indices=start)
        bound = (travel + first[start, None]).min(axis=0)
    # Also test the most recent edge into each cell, using actual source raster changes.
    edges = graph.tocoo()
    parent = np.full_like(first, np.inf)
    np.minimum.at(parent, edges.col, first[edges.row] + edges.data)
    wrong = first < parent
    wrong[lat_ids] = False

    def onset(a):
        t = a[mn_ids].min()
        return int(t) if np.isfinite(t) else None

    return dict(first_MN=onset(first), first_MN_source_specific=onset(bound),
                first_MN_parent=onset(parent), source_specific_violations=int((first < bound).sum()),
                parent_violations=np.flatnonzero(wrong).tolist())


def paths(m,roster,net):
    rows=[]
    all_bounds={}
    full={}
    for cut in CUTS:
        for mode in ("nonzero_all_receptors","excitatory_only"):
            graph,n=latency_graph(m,net.edges,cut,mode=="excitatory_only")
            sources=["Lat_E_L","IPN_L"]+[f"{p}_{l}" for p in ("Ia","Skin") for l in LIMBS]
            distances={k:dijkstra(graph,directed=True,indices=roster[k],min_only=True) for k in sources}
            if mode=="nonzero_all_receptors":
                all_bounds[cut]=distances["Lat_E_L"]
            for key,dist in distances.items():
                for name,ids in roster.items():
                    if name not in ("Lat_E_L","VL_R","CFA_L5ET_R","RF_BS","IPN_L") and not name.startswith(("MN_","SpIN_")):
                        continue
                    values=dist[ids]
                    valid=values[np.isfinite(values)]
                    rows.append(dict(graph=cut,mode=mode,source=key,target=name,source_n=len(roster[key]),
                                     target_n=len(ids),reachable_n=len(valid),
                                     earliest_ticks=int(valid.min()) if len(valid) else None,
                                     latest_shortest_ticks=int(valid.max()) if len(valid) else None))
            if cut!="intact":
                continue
            def count(src,target):
                return int(np.isfinite(distances[src][roster[target]]).sum())
            full[mode]=dict(edges=n,
                from_Lat_MN={l:count("Lat_E_L","MN_"+l) for l in LIMBS},
                from_Lat_SpIN={l:count("Lat_E_L","SpIN_"+l) for l in LIMBS},
                from_IPN_MN={l:count("IPN_L","MN_"+l) for l in LIMBS},
                from_Lat_MN_muscles={mu:sum(count("Lat_E_L",f"MN_{l}_{mu}") for l in LIMBS) for mu in MUSCLES},
                afferent_projections={s:{
                    l:dict(source_cells=len(roster[s+"_"+l]),to_Lat=count(s+"_"+l,"Lat_E_L"),
                           to_own_MN=count(s+"_"+l,"MN_"+l),to_own_SpIN=count(s+"_"+l,"SpIN_"+l))
                    for l in LIMBS} for s in ("Ia","Skin")})
    return full,all_bounds,rows


def run(folder,m,cut,seed,bias):
    def position(t):
        phase=np.pi*np.array([0.,1.,1.,0.])+2*np.pi*t/500.
        return phase,1.,np.zeros((4,4)),np.zeros(4)
    overrides={} if cut=="intact" else {cut:0.}
    profile=DiseaseProfile("Lat_bias_probe",overrides,"hypothesis",{"Lat_E_L":{"bias_pA":bias}})
    runner=FullNetworkRunner(m,seed=seed,dt_ms=DT,exchange_ms=.5,disease_profiles={"SCA_unspecified":profile})
    receipt,raw=runner.run_raw("D_sham",duration_ms=500.,input_sampling="exchange_hold",input_provider=position)
    stem=f"{cut}_{seed}_{bias}"
    ev=np.column_stack((np.rint(raw["spike_times"]/DT),raw["spike_ids"])).astype("<i4")
    npz(folder/(stem+".npz"),events=ev)
    save(folder/(stem+".json"),asdict(receipt))
    return receipt,ev


def audit(folder):
    folder=fresh(folder)
    tests={}
    historical=json.loads(PEER.read_text())
    reference={row["case"]:row for row in json.loads(LATENCY_REFERENCE.read_text())["paired"]}
    m=build_default_manifest()
    roster=groups(m)
    net=FullNetworkRunner(m,seed=SEEDS[0])._backend({})
    try:
        summary,bounds,rows=paths(m,roster,net)
        adj={cut:latency_graph(m, net.edges, cut, False)[0] for cut in CUTS}
        graph=net.verified_graph
    finally:
        net.close()
    table(folder/"sparse_paths.csv",rows)
    npz(folder/"earliest_ticks_by_gid.npz",**bounds)
    for k,v in summary.items():
        tests[k]=v==historical["directed_graph"][k]
    observations=[]
    latency=[]
    for cut in CUTS:
        for seed in SEEDS:
            label=f"{cut}_{seed}"
            (ra,a),(rb,b)=[run(folder,m,cut,seed,bias) for bias in (185,250)]
            tests[label+"_common"]=bool(ra.graph["topology_sha256"]==rb.graph["topology_sha256"]==
                graph["topology_sha256"] and ra.external_input_sha256==rb.external_input_sha256 and
                ra.disease_status==rb.disease_status=="profiled_hypothesis" and
                not (ra.biological_validation or rb.biological_validation))
            if cut=="intact" and seed==5:
                for bias,r in ((185,ra),(250,rb)):
                    tests[f"old_raster_{bias}"]=r.spike_sha256==historical["paired_perturbation"]["runs"][str(bias)]["spike_sha256"]
            # Each GID has at most one event per tick. A symmetric difference
            # counts unmatched event identities, not a change in firing rate.
            codes=[x[:,0].astype(np.int64)*m.total_cells+x[:,1] for x in (a,b)]
            diff=np.setxor1d(*codes)
            t,gid=np.divmod(diff,m.total_cells)
            lat=t[np.isin(gid,roster["Lat_E_L"])]
            tests[label+"_visible_source"]=bool(len(lat))
            tests[label+"_causal"]=bool(len(lat) and np.all(t>=lat.min()+bounds[cut][gid]))
            report=causal_onsets(adj[cut],roster["Lat_E_L"],roster["MN"],t,gid)
            latency.append(dict(case=label,**report))
            tests[label+"_causal_gid"]=report["source_specific_violations"]==0
            tests[label+"_causal_parent"]=not report["parent_violations"]
            tests[label+"_independent"]=all(reference[label][k]==v for k,v in report.items())
            for name,ids in roster.items():
                ga=np.isin(a[:,1],ids)
                gb=np.isin(b[:,1],ids)
                sub=t[np.isin(gid,ids)]
                reach=int(np.isfinite(bounds[cut][ids]).sum())
                if reach==0:
                    tests[label+"_unreachable_"+name]=not len(sub)
                observations.append(dict(graph=cut,seed=seed,group=name,n=len(ids),reachable_n=reach,
                    spikes_185=int(ga.sum()),spikes_250=int(gb.sum()),unmatched_spikes=len(sub),
                    first_differing_tick=int(sub.min()) if len(sub) else None,
                    same_events=bool(np.array_equal(a[ga],b[gb]))))
            if cut!="intact":
                tests[label+"_MN_unreachable"]=not np.isfinite(bounds[cut][roster["MN"]]).any()
            print(label,"unmatched MN",np.isin(gid,roster["MN"]).sum(),"Lat",len(lat),flush=True)
    table(folder/"observations.csv",observations)
    failed=[k for k,v in tests.items() if not v]
    save(folder/"receipt.json",dict(context(__file__,PROTOCOL,PEER,LATENCY_REFERENCE),
              graph=graph,sparse_reconstruction=summary, observed_latency_ticks=latency,
              seeds=SEEDS,dt_ms=DT,exchange_ms=.5,duration_ms=500,drive="2 Hz external, block left hold",
              definition="edge cost in neural steps: delay plus one integration step",
              reachability_is_response=False,closed_loop=False,behavior_prediction=False,
              engineering_checks=not failed,failures=failed,tests=tests))
    index(folder)
    print("checks",len(tests),"failed",failed)
    return int(bool(failed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(audit(parser.parse_args().output))
