"""Score the fixed candidate matrix and construct a degree-preserving observational alternative."""
from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from scripts.research import infer_network_io_sources as inverse, network_rescore as snapshot
from scripts.research import network_spike_support as utils
from scripts.research.network_artifacts import SOURCE, context, fresh, hash_file, index, npz, save
from scripts.research.network_spike_support import require, write_table

HERE, W = inverse.HERE,inverse.W
IO,PC = 1956,1222
PRIOR = HERE/"io_switch_01"
PEER = W/"mf_cross_peer"
ADDRESS = SOURCE/"backend/scaffold_edges.npz"
MANIFEST = SOURCE/"manifest_v2.json"
PRIMARY = "d25b12a8607b5b7409acfbbfebff0ddeb916fcd1586ad3162eb592ee8e81c131"
GW = "d2ffc31a75129538990fc96886894e31148fe14402ee23f4a890707cd71f8c6f"
PEER_DIGEST = "4d60f4a5eda54843b34284e9724321b875f7fa30673026f33071e796f15f2664"
NPC,NIO = 360,112
TARGETS = np.arange(NPC)


def addresses():
    contract = json.loads(MANIFEST.read_bytes())
    require(hash_file(ADDRESS)==GW==contract["pair_archive_sha256"],"wrong scaffold")
    spec = contract["pathways"][6]
    with np.load(ADDRESS,allow_pickle=False) as d:
        pairs = d["io_pc"]
    require(spec["pair_key"]=="io_pc" and utils.gid_digest(pairs)==spec["pair_sha256"] and
            pairs.shape==(360,2) and sorted(pairs[:,1].tolist())==list(range(NPC))
            and pairs[:,0].min()>=0 and pairs[:,0].max()<NIO,"registered pair contract")
    mapping = pairs[np.argsort(pairs[:,1]),0].copy()
    with np.load(inverse.GRAPH/"backend.npz",allow_pickle=False) as graph:
        edges = graph["edges"]
    projection = edges[edges[:,2]==6]
    expected = np.column_stack([mapping+IO,TARGETS+PC,np.full(NPC,6),np.full(NPC,40),np.zeros(NPC)])
    require(np.array_equal(projection[np.argsort(projection[:,1])],expected),"effective addresses")
    return mapping,edges


def direct(trains,h,left,right):
    """Separate scalar reference, in ms. Each spike uses the preceding pre-release resource."""
    signal = np.zeros((len(trains),2))
    signature,history,arrival = [],[],[]
    with localcontext() as ctx:
        ctx.prec = 48
        step = Decimal(str(h))
        start,stop = left*step,right*step
        for i,times in enumerate(trains):
            stamps = [int(t) for t in times]
            history.append(tuple(stamps))
            # For tau=100 ms with x0=0 the first release is zero.
            x = Decimal(0)
            values = []
            visible = []
            for j in range(1,len(stamps)):
                factor = (-(stamps[j]-stamps[j-1])*step/100).exp()
                x = 1-(1-x/10)*factor
                at = stamps[j]*step+4
                peak = x*27
                if start<=at<stop:
                    values.append(peak)
                if at<stop:
                    visible.append((int(at/step),float(peak)))
            signal[i] = (len(values),float(sum(values)))
            signature.append(sha256(np.asarray(stamps if len(stamps)>1 else [],dtype="<i4").tobytes()).hexdigest())
            arrival.append(tuple(visible))
    return signal,signature,history,arrival


def check_data(stage,src,digest,mapping):
    snapshot.verify_inputs(src,digest)
    record = json.loads((src/"receipt.json").read_bytes())
    require(record["stage"]==stage and record["used_io_targets_in_inverse"] is False and
            record["all_targets_scored"] is False,"score order")
    snapshot.verify_inputs(inverse.BATCH[stage],inverse.LOCKS[inverse.BATCH[stage]])
    with np.load(src/"sets.npz",allow_pickle=False) as archive:
        z = {key:archive[key] for key in archive.files}
    size = record["cases"]
    require(z["methods"].tolist()==list(inverse.MASKS) and len(set(z["case_names"].tolist()))==size
            and z["candidates"].shape==(size,4,NPC,NIO),"candidate shape")
    rows,all_arrivals = [],[]
    for k,(tag,bg,state,r,path) in enumerate(inverse.archives(stage)):
        require(z["case_names"][k]==tag,"name")
        with np.load(path,allow_pickle=False) as arch:
            e = arch["events"]
            observations = arch["arrivals"][0,PC:PC+NPC,0,:]
        require(np.array_equal(z["measured"][k],observations),"altered raw aggregate")
        ticks = [[] for _ in range(NIO)]
        relevant = e[(e[:,1]>=IO)&(e[:,1]<IO+NIO)]
        for t,g in relevant.tolist():
            ticks[g-IO].append(t)
        sp = r["port_observation"]["source_split"]
        data,hashes,histories,arrivals = direct(ticks,r["dt_ms"],sp["start_tick"],sp["stop_tick"])
        all_arrivals.append(arrivals)
        raw = z["io_observations"][k,:,0,:]
        require(np.array_equal([len(u) for u in histories],z["io_spike_counts"][k]) and
                np.array_equal(z["full_history_digest"][k],hashes),"complete history certificate")
        err = np.abs(data[:,1]-raw[:,1])/np.maximum(1.,data[:,1])
        require(np.array_equal(data[:,0],raw[:,0]) and np.max(err)<=1e-10,"decimal IO history")
        # Independent acceptance using a direct array difference and Decimal-derived IO totals.
        nuisance = z["non_io_totals"][k]
        true_ex = nuisance+data[mapping]
        native_err = np.abs(true_ex[:,1]-observations[:,1])/np.maximum(1.,observations[:,1])
        counts = (observations[:,0]-nuisance[:,0])[:,None]==data[None,:,0]
        residual = observations[:,1]-nuisance[:,1]
        match = counts&(np.abs(residual[:,None]-data[None,:,1])<=1e-10*np.maximum(1.,observations[:,None,1]))
        registered_ok = int(match[TARGETS,mapping].sum())
        require(np.array_equal(counts,z["candidates"][k,0]) and
                np.array_equal(match,z["candidates"][k,1]), "independent mask mismatch")
        rows.append(dict(stage=stage,case=tag,setting=bg,state=state,
            direct_only=not nuisance.any(),io_spikes=len(relevant),positive_before_stop=sum(map(len,arrivals)),
            exact_count_matches=int(np.sum(true_ex[:,0]==observations[:,0])),
            max_scaled_decimal=float(err.max()),max_scaled_peak=float(native_err.max()),
            accepted_registered=registered_ok,no_positive_full_train=sum(len(x)<2 for x in histories),
            **inverse.score(match)))
    require(len(rows)==size,"missing input archives")
    return z,rows,all_arrivals


def mask_results(z,mapping):
    summaries = []
    for label,sel in zip(z["selectors"].tolist(),z["included"],strict=True):
        for j,method in enumerate(inverse.MASKS):
            mask = z["candidates"][sel,j].all(axis=0)
            accepted = mask[TARGETS,mapping]
            summaries.append(dict(group=label,method=method,cases=int(sel.sum()),
                                  contains_known=int(accepted.sum()),
                                  correct_singleton=int(((mask.sum(axis=1)==1)&accepted).sum()),**inverse.score(mask)))
    return summaries


def alternatives(mask, original):
    """Any two targets accepting each other's sources allow an out-degree-preserving swap."""
    admissible = mask[:,original]
    return admissible&admissible.T&(original[:,None]!=original[None,:])


def equality(ids):
    return (ids[:,:,None]==ids[:,None,:]).all(axis=0)


def certify(z,mapping):
    available = z["candidates"][:,1].all(axis=0)
    degree = np.bincount(mapping,minlength=NIO)
    nonzero = degree>0
    unrecorded = z["io_spike_counts"].max(axis=0)<=1
    same_all = equality(z["full_history_digest"])[mapping]
    same_window = equality(z["io_observations"][:,:,0,0])[mapping]&equality(z["io_observations"][:,:,0,1])[mapping]
    # Equal emitted pulses imply equal positive arrival totals. The converse need not hold.
    require(not (same_all&~same_window).any() and not (same_window&~available).any(),"sufficient condition")
    require(np.all(available[TARGETS,mapping]),"reference not admitted")
    inactive = unrecorded[mapping,None]&unrecorded[None,:]
    projection = dict(accepted=available,exact_window=same_window,full_history=same_all,inactive=inactive)
    other = {k:alternatives(m,mapping) for k,m in projection.items()}
    summary = {}
    for key in projection:
        sw = other[key]
        summary[key] = dict(unordered_swaps=int(np.triu(sw,k=1).sum()),targets_with_swap=int(sw.any(axis=1).sum()),
            retained_possible_nonempty_sources=int((projection[key]&nonzero).any(axis=0).sum()),
            max_alternate_sources=max(0,int((projection[key]&nonzero[None,:]).sum(axis=1).max())-1))
    return projection,other,degree,unrecorded,summary


def witness(mapping, edges, quiet_pairs):
    pairs = np.argwhere(np.triu(quiet_pairs,1))
    if not pairs.size:
        return None
    i,j = pairs[0].tolist()
    a,b = int(mapping[i]),int(mapping[j])
    require(a!=b and i<j,"identical edge")
    other = edges.copy()
    position = []
    for source,target in ((a,i),(b,j)):
        idx, = np.flatnonzero((edges[:,2]==6)&(edges[:,0]==IO+source)&(edges[:,1]==PC+target))
        position.append(idx)
    other[position,1] = edges[position[::-1],1]
    require(np.count_nonzero(other!=edges)==2 and
            all(np.array_equal(np.bincount(other[:,col]),np.bincount(edges[:,col])) for col in (0,1))
            and not np.array_equal(other,edges),"degree-preserving alternative")
    return dict(pc_gids=[PC+i,PC+j],io_gids=[IO+a,IO+b],alternative_io_gids=[IO+b,IO+a],
                original_rows=edges[position].tolist(),alternative_rows=other[position].tolist(),
                original_edge_array_sha256=sha256(edges.tobytes()).hexdigest(),
                alternative_edge_array_sha256=sha256(other.tobytes()).hexdigest(),
                label="Offline counterexample only. Different graph, never installed or simulated.")


def compare_witness(z,arrivals,item):
    if item is None:
        return []
    a,b = [x-IO for x in item["io_gids"]]
    i,j = [x-PC for x in item["pc_gids"]]
    rows = []
    for k,tag in enumerate(z["case_names"].tolist()):
        x,y = arrivals[k][a],arrivals[k][b]
        mask = z["candidates"][k,1]
        dx,dy = dict(x),dict(y)
        changed = [tick for tick in sorted(set(dx)|set(dy)) if dx.get(tick)!=dy.get(tick)]
        rows.append(dict(case=tag,source_a_spikes=int(z["io_spike_counts"][k,a]),
           source_b_spikes=int(z["io_spike_counts"][k,b]),
           same_source_certificate=bool(z["full_history_digest"][k,a]==z["full_history_digest"][k,b]),
           positive_arrivals_a=len(x),positive_arrivals_b=len(y),unequal_arrival_ticks=len(changed),
           first_arrival_difference_tick=changed[0] if changed else None,
           swapped_compatible=bool(mask[i,b] and mask[j,a])))
    return rows

def check_peer(candidate_counts):
    import csv
    require(hash_file(PEER/"SHA256SUMS")==PEER_DIGEST,"peer checksum")
    for line in (PEER/"SHA256SUMS").read_text().splitlines():
        h,name = line.split("  ")
        require(hash_file(PEER/name)==h,"changed peer archive")
    with (PEER/"pc_contact_identity.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    require(len({(r["background"],int(r["PC_local_id"])) for r in rows})==len(rows)==720,"peer rows")
    return sum(candidate_counts[int(r["PC_local_id"])]==int(r["compatible_IO_sources"]) for r in rows)


def run(out):
    snapshot.verify_inputs(inverse.GRAPH,inverse.LOCKS[inverse.GRAPH])
    mapping,edges = addresses()
    z,rows,pulses = check_data("switch",PRIOR,PRIMARY,mapping)
    write_table(out/"decimal.csv",rows)
    summary = mask_results(z,mapping)
    write_table(out/"groups.csv",summary)
    require(all(v["accepted_registered"]==v["exact_count_matches"]==NPC for v in rows),"known mapping")
    proj,other,degree,quiet,stats = certify(z,mapping)
    item = witness(mapping,edges,other["inactive"])
    comparison = compare_witness(z,pulses,item)
    if comparison:
        write_table(out/"witness.csv",comparison)
        require(all(r["swapped_compatible"] and r["same_source_certificate"] and
                    not r["positive_arrivals_a"] and not r["positive_arrivals_b"] for r in comparison),
                "unverified alternate")
    counts = proj["accepted"].sum(axis=1)
    peer_matches = int(check_peer(counts))
    isolated = z["included"][z["selectors"].tolist().index("no_other_ex")]
    require(not z["non_io_totals"][isolated].any(),"mixed exposure in the isolated set")
    minimal = z["candidates"][isolated,1].all(axis=0)
    require(not (proj["accepted"]&~minimal).any(),"non-nested mask")
    theta = []
    for i,s in enumerate(mapping):
        row = dict(pc_gid=i+PC,source=IO+int(s),source_degree=int(degree[s]),
                   counts_only=int(z["candidates"][:,0,i].all(axis=0).sum()),isolated=int(minimal[i].sum()),
                   quiet=bool(quiet[s]),n_zero_degree_candidates=int((proj["accepted"][i]&(degree==0)).sum()))
        for name,v in proj.items():
            row[name+"_candidates"] = int(v[i].sum())
            row[name+"_possible_with_swap"] = len(set(mapping[other[name][i]].tolist()))
            row[name+"_swap_targets"] = int(other[name][i].sum())
        theta.append(row)
    write_table(out/"targets.csv",theta)
    write_table(out/"sources.csv",[dict(io_gid=IO+i,registered_outputs=int(degree[i]),
        no_full_train_release=bool(quiet[i]),min_spikes=int(z["io_spike_counts"][:,i].min()),
        max_spikes=int(z["io_spike_counts"][:,i].max()),
        max_window_release=int(z["io_observations"][:,i,0,0].max()),
        targets_compatible=int(proj["accepted"][:,i].sum())) for i in range(NIO)])
    npz(out/"swap_sets.npz",sources=mapping,**proj,**{"swap_"+k:v for k,v in other.items()})
    features = dict(given_one_input_per_target=True,rounding_limit=inverse.TOL,known_contained=True,
        isolated_runs=int(isolated.sum()),same_mask_without_nuisance=bool(np.array_equal(minimal,proj["accepted"])),
        methods=[r for r in summary if r["group"]=="all"],registered_targets=NPC,
        decimal_cases=len(rows),evaluated_source_histories=len(rows)*NIO,scored_targets=len(rows)*NPC,
        max_scaled_decimal=max(v["max_scaled_decimal"] for v in rows),
        max_scaled_native=max(v["max_scaled_peak"] for v in rows),peer_count_matches=peer_matches,
        peer_compared_only_counts=True,zero_degree_sources=int((degree==0).sum()),
        full_no_release_sources=int(quiet.sum()),full_no_release_targets=int(quiet[mapping].sum()),
        sufficient_tests=stats,example=item,
        scope="Other incoming PC addresses fixed. Swap tests are conditional on recorded inputs and finite horizons.")
    save(out/"receipt.json",dict(context(__file__,inverse.__file__,snapshot.__file__,utils.__file__,
                inverse.PLAN,PRIOR/"sha256.json",PEER/"SHA256SUMS",ADDRESS,MANIFEST,
                inverse.BATCH["switch"]/"sha256.json",inverse.GRAPH/"sha256.json"),
        primary_sha256=PRIMARY,simulations_executed=0,**features))
    index(out)
    print("registered address admitted",NPC,"peer count checks",peer_matches,"of 720")
    print("isolated equals conditional",features["same_mask_without_nuisance"],"quiet",quiet.sum(),quiet[mapping].sum())
    for name,v in stats.items():
        print(name,v)
    print("witness",item)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    run(fresh(parser.parse_args().output))
