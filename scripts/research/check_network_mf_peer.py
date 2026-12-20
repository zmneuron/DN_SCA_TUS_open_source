"""Join the spike-only peer audit to independent tables and actual scaffold address counts."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from scripts.research import (check_network_mf_switches as spec, check_network_alpha_tails as src,
                              network_rescore as data, network_spike_support as metrics)
from scripts.research.network_artifacts import context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

PEER = spec.HERE/"mf_cross_peer"
PEER_SHA = "4d60f4a5eda54843b34284e9724321b875f7fa30673026f33071e796f15f2664"
REF = src.FAILED


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def array(hist):
    with np.load(hist,allow_pickle=False) as z:
        return dict(z)


def contacts(events,edges,params,pid,ids):
    p = params[pid]
    require(p["tau_rec_ms"]==0. and p["peak_nS"]>0,"static active row expected")
    block = edges[edges[:,2]==pid]
    lag, = np.unique(block[:,3])
    t,g = events.T
    count = np.bincount(g[(10000-lag<=t)&(t<20000-lag)],minlength=2576)
    out = np.zeros(2576,dtype=int)
    np.add.at(out,block[:,1],count[block[:,0]])
    return out[ids]


def run(out):
    require(hash_file(PEER/"SHA256SUMS")==PEER_SHA,"unexpected independent review")
    for line in (PEER/"SHA256SUMS").read_text().splitlines():
        h,name = line.split("  ")
        require(hash_file(PEER/name)==h,"peer change")
    counts = {x.name:data.verify_inputs(x,src.SOURCES[x]) for x in (REF,src.NEW)}
    data.verify_inputs(spec.LEGACY,spec.HASHES[spec.LEGACY])
    _,groups,_,edges,paths = data.read_graph()
    peer = json.loads((PEER/"checks.json").read_bytes())
    official = json.loads((REF/"receipt.json").read_bytes())
    require(official["spike_controls_passed"] and not official["strict_port_checks_passed"],
            "changed event or port flag")
    checks = {}
    def match(tag,one,other,exact=True):
        values = checks.setdefault(tag,dict(tests=0,max_scaled_error=0.))
        values["tests"] += 1
        if exact:
            require(one==other,f"{tag}: {one!r} != {other!r}")
        else:
            a,b = (float(z) if z is not None and z!="" else None for z in (one,other))
            values["max_scaled_error"] = max(values["max_scaled_error"],metrics.compare_optional(a,b))
    for rel,digest in peer["files"].items():
        match("archived_file",hash_file(spec.RESEARCH/rel),digest)
    checked = {(v["drive"],v["bits"]):v for v in table(REF/"checks.csv")}
    for v in table(PEER/"archive_checks.csv"):
        x = checked[v["background"],v["ABCD"]]
        for a,b in (("n_events","events"),("spike_sha256","event_sha256"),
                    ("commands","external_sha256"),("synapse_sha256","synapse_sha256")):
            match("archive_identity",x[a],v[b])
        if v["origin"]=="new":
            match("command_expansion",x["expanded_commands"],v["expanded_sha256"])
    population = {(v["drive"],v["bits"],v["population"],
        f"({int(float(v['start_ms']))},{int(float(v['stop_ms']))}]"):v for v in table(REF/"populations.csv")}
    all_windows = table(PEER/"population_windows.csv")
    require(len(population)==len(all_windows)==2112,"window coverage")
    for row in all_windows:
        p = population[row["background"],row["ABCD"],row["population"],row["window_ms"]]
        for a,b in (("n","n"),("spikes","spikes"),("silent","n_zero"),("at_least3","n_cv_cv2"),
                    ("at_least11","available_11_n"),("at_least31","available_31_n")):
            match("window_counts",row[a],p[b])
        match("window_counts",int(row["active"]),int(p["n"])-int(p["n_zero"]))
        match("window_counts",int(row["one_two"]),int(p["n_one"])+int(p["n_two"]))
        for a,b in (("Hz","mean_hz"),("mean_CV","available_3_isi_cv"),("mean_CV2","available_3_cv2")):
            match("window_"+a,row[a],p[b],False)
    by_bg = {bg:array(REF/(bg+"_10000_20000.npz")) for bg in spec.DRIVES}
    for row in table(PEER/"primary_common_second_s.csv"):
        bg,bits,g = row["background"],row["ABCD"],row["population"]
        z = by_bg[bg]
        threshold = int(row["min_spikes"])
        tag = f"common16_{threshold}_"
        ref = population[bg,bits,g,"(1000,2000]"]
        for a,b in (("n_shared","n"),("GID_sha256","sha256"),("mean_CV","isi_cv"),("mean_CV2","cv2")):
            match("common_"+a,row[a],ref[tag+b],a in ("n_shared","GID_sha256"))
        pool = groups[g]
        sel = pool[np.min(z["spike_count"][:,pool],axis=0)>=threshold]
        hz = z["firing_rate_hz"][list(z["bits"]).index(bits),sel]
        match("common_hz",row["Hz"],math.fsum(hz)/len(sel) if len(sel) else None,False)
    signs = {k:s for term,k,s in spec.ordered_terms() if term!="CD_joint"}
    signs.update({"1111-1100":{"1111":1,"1100":-1},"1100-0111":{"1100":1,"0111":-1}})
    directions = []
    for row in table(PEER/"conditional_effects_second_s.csv"):
        bg,g,key = row["background"],row["population"],row["contrast"]
        z = by_bg[bg]
        coeff = np.array([signs[key].get(b,0) for b in z["bits"]])
        delta = coeff @ z["spike_count"][:,groups[g]]
        for label,val in (("spike_diff",delta.sum()),("n",len(delta)),("n_positive",(delta>0).sum()),
                          ("n_negative",(delta<0).sum()),("n_zero",(delta==0).sum()),
                          ("archive_coefficient",sum(signs[key].get(b,0) for b in spec.ANCHORS))):
            match("conditional_"+label,int(row[label]),val)
        match("conditional_hz",row["Hz"],delta.sum()/len(delta),False)
        if g in spec.GROUPS:
            directions.append(dict(**row,from_new_only=not set(signs[key]).intersection(spec.ANCHORS)))
    write_table(out/"paired_signs.csv",directions)
    gran = {q["gid"]:q for q in table(REF/"autonomous.csv")}
    for q in table(PEER/"granule_closed_form.csv"):
        v=gran[q["gid"]]
        match("bias",v["bias_pA"],q["bias_pA"],False)
        match("initial_mV",v["initial_mV"],q["init_mV"],False)
        match("first",v["first_tick"],q["first_tick"])
        match("period",v["isi_ticks"],q["period_ticks"])
        match("autonomous_train",q["matched"],"1")
        match("autonomous_count",1+(20000-int(v["first_tick"]))//int(v["isi_ticks"]),int(q["observed_n"]))
    pcs = groups["PC_L"]
    io = edges[edges[:,2]==6,:2]
    require(len(io)==len(pcs)==len(set(io[:,1])),"not one IO address per PC")
    mapping = {g:int(i) for i,g in io}
    ident = table(PEER/"pc_contact_identity.csv")
    trace = []
    for bg in spec.DRIVES:
        ev0 = array(src.NEW/(bg+"_1011")/"ports.npz")["events"]
        ev1 = array(src.NEW/(bg+"_1110")/"ports.npz")["events"]
        b0 = contacts(ev0,edges,paths,45,pcs)
        b1 = contacts(ev1,edges,paths,45,pcs)
        inhib = contacts(ev0,edges,paths,48,pcs)+contacts(ev0,edges,paths,49,pcs)
        for q in ident:
            if q["background"]!=bg:
                continue
            i = int(q["PC_local_id"])
            for field,contract in (("B0_C_contacts",b0),("B1_C_contacts",b1),("B0_D_contacts",inhib)):
                match("contact_"+field,int(q[field]),contract[i])
            trace.append(dict(**q,PC_gid=pcs[i],registered_IO_gid=mapping[pcs[i]]))
    write_table(out/"actual_contacts.csv",trace)
    require(len(trace)==720 and len(directions)==268,"incomplete peer contrast join")
    # The compatibility bound is the peer's, not a second source identification.
    summary = dict(context(__file__,spec.__file__,src.__file__,data.__file__,metrics.__file__,
        PEER/"SHA256SUMS",data.ARCHIVE,*(p/"sha256.json" for p in (REF,src.NEW,spec.LEGACY))),
        verified_input_counts=counts,peer_cross_checks=checks,comparisons=sum(v["tests"] for v in checks.values()),
        events=sum(int(v["n_events"]) for v in checked.values()),new_neural_runs=0,matched_windows=len(population),
        matched_target_contact_counts=len(trace)*3,matched_conditional_differences=checks["conditional_hz"]["tests"],
        all_cross_checks=True,original_port_audit_passed=official["strict_port_checks_passed"],
        independent_animal_evidence=False,io_compatibility_set_independently_verified=False)
    save(out/"receipt.json",summary)
    index(out)
    print("comparisons",summary["comparisons"],"events",summary["events"],"max scaled",
          max(c["max_scaled_error"] for c in checks.values()),"contact values",len(trace)*3)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    run(fresh(p.parse_args().output))
