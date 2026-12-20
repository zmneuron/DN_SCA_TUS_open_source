"""Verify archived pathway occupancy without running the neural kernel."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path

import numpy as np

from scripts.research import (network_path_activity as model, network_rescore as archive,
                              network_spike_support as tables, check_network_rate_arrivals as fixed)
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

PLAN = RESEARCH/"cycle_12/pathway_protocol.md"
LAT = RESEARCH/"cycle_02/lat_v2"
MOTOR = RESEARCH/"cycle_06/motor_paths_03"
ENTRY = RESEARCH/"cycle_10/entry_check_01"
MF = RESEARCH/"cycle_11/mf_peer"
INPUTS = {
    LAT:"2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca",
    MOTOR:"2a54d4604b1f61c681f680a7d7c8f77b5f1a2c1532c1106613083789f124fc89",
    fixed.SHORT:fixed.SHA[fixed.SHORT],fixed.LONG:fixed.SHA[fixed.LONG],
    ENTRY:"ff08f4a324883505ef0998f901814650cd4379e4c91568462791df34a081b7e2",
}


def mf_pairs(groups,edges):
    require(hash_file(MF/"SHA256SUMS")==
            "a494d18e160c6bc9e6d18ac49acaa4d6dc79593672a8421a177c4ac66cbdff62", "peer inventory")
    for line in (MF/"SHA256SUMS").read_text().splitlines():
        h,f = line.split("  ")
        require(h==hash_file(MF/f),"peer files")
    def inputs(pid):
        sets = {}
        for i,j in edges[edges[:,2]==pid,:2]:
            sets.setdefault(j,set()).add(int(i))
        return sets
    direct = inputs(0)
    mf = inputs(43)
    gran = inputs(45)
    with (MF/"shared_mf_by_pc.csv").open() as f:
        prior = list(csv.DictReader(f))
    require(len(prior)==len(groups["PC_L"])==360,"PC count")
    result = []
    for i,pc in enumerate(groups["PC_L"]):
        relay = set().union(*(mf[g] for g in gran[pc]))
        joint = direct[pc] & relay
        require((int(prior[i]["PC_local_id"]),int(prior[i]["direct_n_MF"]),
                 int(prior[i]["Granule_n_MF"]),int(prior[i]["Granule_n_shared_MF"])) ==
                (i,len(direct[pc]),len(relay),len(joint)), "shared endpoints")
        for source in sorted(direct[pc] | relay):
            result.append(dict(pc_gid=int(pc),mf_gid=source,direct=int(source in direct[pc]),
                               relays=sum(source in mf[g] for g in gran[pc]),shared=int(source in joint)))
    return result


def cases():
    for path in sorted(LAT.glob("*.npz")):
        wrapper = json.loads(path.with_suffix(".json").read_bytes())
        status = "driven" if wrapper["driven"] else "rest"
        yield "lat",wrapper["key"]+"_"+status,path.stem,wrapper["receipt"],path
    for path in sorted(MOTOR.glob("*.npz")):
        if path.name=="earliest_ticks_by_gid.npz":
            continue
        r = json.loads(path.with_suffix(".json").read_bytes())
        yield "motor",path.stem.split("_"+str(r["seed"])+"_")[0],path.stem,r,path
    for tag,arm,key,r,path in fixed.trajectories():
        if tag!="peer":
            yield tag,arm,key,r,path


def windows(tag,stop,h):
    all_run = (0,stop)
    if tag=="lat":
        if stop*h==5000:
            return [all_run,(round(2000/h),stop)]
        require(stop*h==2000,"legacy duration")
        return [all_run,(0,round(1000/h)),(round(1000/h),stop)]
    if tag=="motor":
        return [all_run]
    offset = {"entry":10,"late":2000}[tag]
    return [all_run,(round(offset/h),stop)]


def difference(label, actual, expected, exact=False):
    x,y = np.asarray(actual),np.asarray(expected)
    require(x.shape==y.shape and np.all(np.isfinite(x)) and np.all(np.isfinite(y)),label+" shape")
    diff = np.abs(x-y)/np.maximum(1.,np.abs(y))
    high = float(np.max(diff,initial=0))
    if not (high<=(0. if exact else 1e-10) and np.array_equal(x>0,y>0)):
        bad = (diff>(0. if exact else 1e-10)) | ((x>0)!=(y>0))
        if x.ndim:
            at = tuple(np.argwhere(bad)[0])
            raise ValueError(f"{label} unequal at {at}: {x[at]} vs {y[at]}, max={high}")
        raise ValueError(f"{label}: {x} vs {y}")
    return high


def check_native(tag,key,r,path,intervals,table,accum):
    errors = []
    n = 0
    def match(name,x,y,strict=False):
        nonlocal n
        errors.append(difference(key+" "+name,x,y,strict))
        n += np.size(x)
    for field, span in (("terminal_dose",intervals[0]),("terminal_window",intervals[-1])):
        if field not in r:
            continue
        row = table[span][24]
        for name in ("native_arrived_peak_sum_nS","delivered_peak_sum_nS"):
            match(name,r[field][name],row["peak_sum_nS"],True)
        match("projection area",r[field]["delivered_alpha_area_nS_ms"],row["area_nS_ms"])
    if accum is not None:
        with np.load(path,allow_pickle=False) as data:
            hits,alpha = accum
            raw,recorded = data["arrivals"][0],data["delivered"][0]
            match("graph contacts",hits[:,:,0],raw[:,:,0],True)
            match("graph strengths",hits[:,:,1],raw[:,:,1])
            match("merged graph output",alpha,recorded[:,:,1:3])
    if tag=="entry":
        for i,(a,b) in enumerate(intervals):
            label = "full" if i==0 else "window"
            for q in table[a,b]:
                ref = ORIGINAL[key,q["path"]]
                match("path contacts",q["contacts"],int(ref[label+"_contact_count"]),True)
                match("path mass",q["peak_sum_nS"],float(ref[label+"_peak_nS"]))
    return n,max(errors)


def init():
    global GRAPH, GROUPS, EDGES, PATHS, PARAMETERS, ORIGINAL
    GRAPH,GROUPS,_,EDGES,PATHS = archive.read_graph()
    PARAMETERS = model.parameters()
    with (ENTRY/"arrivals.csv").open() as f:
        ORIGINAL = {(x["case"],x["path"]):x for x in csv.DictReader(f)}


def process(case):
    tag,arm,key,r,path = case
    h = r["dt_ms"]
    with np.load(path,allow_pickle=False) as v:
        events = v["events"]
    stop = model.verify_events(r,events,GRAPH,GROUPS)
    periods = windows(tag,stop,h)
    if tag in ("entry","late"):
        require(r["terminal_window_ms"]==[x*h for x in periods[-1]],"window mismatch")
    table = {pair:[] for pair in periods}
    accum = model.port_outputs() if tag in ("entry","late") else None
    shared = dict(tag=tag,arm=arm,case=key,seed=r["seed"],dt_ms=h,duration_ms=r["duration_ms"],
                  spike_sha256=r["spike_sha256"])
    for history in model.prepare(events,GROUPS,EDGES,PATHS,r,PARAMETERS):
        for (a,b),rows in table.items():
            targets = accum if (a,b)==periods[-1] else None
            v = model.coverage(history,h,a,b,targets)
            rows.append(dict(**shared,start_ms=a*h,stop_ms=b*h,**v))
    checked,delta = check_native(tag,key,r,path,periods,table,accum)
    packets,summary = [],[]
    for (a,b),records in table.items():
        require([r["pid"] for r in records]==list(range(50)),"missing pathway")
        require(records[19]["status"]==model.ZERO_WEIGHT and records[19]["edges"]==448 and
                records[44]["status"] in (model.NO_SOURCE,model.ZERO_WEIGHT),"IO or Golgi conflict")
        packets.extend(records)
        live = [row for row in records if row["contacts"]>0]
        summary.append(dict(**shared,start_ms=a*h,stop_ms=b*h,positive_weight=sum(
            v["weight_nS"]>0 for v in records),active_paths=len(live),
            used_edges=sum(q["used_edges"] for q in live),
            positive_contacts=sum(q["contacts"] for q in live),
            with_tail=sum(v["tail_nS_ms"]>0 for v in records),
            n_matching_null=50-len(live),inactive="|".join(
                str(s["pid"])+"="+s["status"] for s in records if not s["contacts"])))
    return dict(**shared,observed_port_array=accum is not None,
                comparisons=checked,max_scaled_error=delta),packets,summary

def run(out,workers):
    counts = {p.name:archive.verify_inputs(p,h) for p,h in INPUTS.items()}
    init()
    shared = mf_pairs(GROUPS,EDGES)
    write_table(out/"endpoint_pairs.csv",shared)
    records = list(cases())
    require(len(records)==95 and len({(tag,key) for tag,_,key,_,_ in records})==95,"archive size")
    checks,rows,periods = [],[],[]
    with ProcessPoolExecutor(max_workers=workers,initializer=init) as pool:
        for m,t,summary in pool.map(process,records):
            checks.append(m)
            rows.extend(t)
            periods.extend(summary)
            print(m["case"],m["comparisons"],m["max_scaled_error"],flush=True)
    write_table(out/"checks.csv",checks)
    write_table(out/"periods.csv",periods)
    write_table(out/"paths.csv",rows)
    unique = {v["spike_sha256"] for v in checks}
    receipt = dict(context(__file__,PLAN,model.__file__,fixed.__file__,archive.__file__,tables.__file__,
                archive.ARCHIVE,MF/"SHA256SUMS",*(k/"sha256.json" for k in INPUTS)),
        input_files=counts,source_cases=len(records),unique_spike_digests=len(unique),
        periods=len(periods),path_windows=len(rows),workers=workers,simulations_executed=0,
        cases_with_recorded_graph_ports=sum(x["observed_port_array"] for x in checks),
        comparisons=sum(f["comparisons"] for f in checks),
        max_scaled_error=max(f["max_scaled_error"] for f in checks),
        mf_pc_direct=sum(x["direct"] for x in shared),mf_pc_two_hop=sum(x["relays"]>0 for x in shared),
        mf_pc_common=sum(x["shared"] for x in shared),origin_checked=True,
        scope="Historical conditional graph observables only. No evidence of behavioral or treatment effects.")
    save(out/"receipt.json",receipt)
    index(out)
    print(receipt["source_cases"],len(rows),len(unique),receipt["max_scaled_error"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--workers",type=int,choices=range(1,9),default=4)
    opts = parser.parse_args()
    run(fresh(opts.output),opts.workers)
