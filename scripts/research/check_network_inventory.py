"""Reconcile two frozen entry batches and separate wiring, release and window usage."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import struct

import numpy as np

from scripts.research import network_rescore, network_spike_support
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_12"
PLAN = BASE/"inventory_protocol.md"
OLD = RESEARCH/"cycle_10/entry_01"
NEW = BASE/"entry_01"
CHECK = BASE/"entry_check_01"
OCCUPANCY = BASE/"path_01"
LOCKS = {
    OLD: "c66d6948d45825b029af458b7c9922368d7a189b71a7462c57c7d7df3aa2e9e4",
    NEW: "00b0edf7cf7f814f2c7e22e249f24849402cd3d468a86be1fe00f420e844e786",
    CHECK: "106c9a4e80d735483a22f164fb605a4f162658a6b23799b6bd9343fb1ff5c391",
    OCCUPANCY: "d344a366f32a32188073eb1418bce02847920c6d6173ba11351c8ef727186c81",
}
ALLOWED_NEW = {
    "terminal_projection", "graph.native_loss_terms", "graph.native_rate_loss",
    "graph.native_low_histories_verified", "graph.rate_filter_initial_Hz", "graph.slow_rate_tau_ms",
    "port_observation.source_split.small_areas_checked_before_rounding",
    "port_observation.source_split.peak_bins",
}
VARYING_DIGEST = {
    "archive_sha256", "port_observation.stats_sha256", "port_observation.source_split.arrivals_sha256",
    "port_observation.source_split.delivered_sha256",
}
TOL = 1e-10


def read(p):
    return json.loads(p.read_bytes())


def table(p):
    with p.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def delta(x, y, label):
    require(math.isfinite(x) and math.isfinite(y), "nonfinite "+label)
    require((x==0)==(y==0) and math.copysign(1,x)==math.copysign(1,y), "presence/sign "+label)
    err = abs(x-y)/max(1.,abs(x))
    require(err<=TOL, "scale "+label)
    return err


def fields(a, b, tag, changes, extra, key=""):
    """Compare every original receipt leaf. Recompute variable file hashes separately."""
    require(type(a) is type(b), "type "+key)
    if isinstance(a,dict):
        require(a.keys()<=b.keys(), "dropped "+key)
        for name in b.keys()-a.keys():
            extra.add((key+"."+name).strip("."))
        return sum(fields(v,b[k],tag,changes,extra,(key+"."+k).strip(".")) for k,v in a.items())
    if isinstance(a,list):
        require(len(a)==len(b), "length "+key)
        return sum(fields(x,y,tag,changes,extra,f"{key}[{i}]") for i,(x,y) in enumerate(zip(a,b)))
    if isinstance(a,float):
        err = delta(a,b,key)
        if struct.pack("<d",a)!=struct.pack("<d",b):
            changes.append(dict(case=tag,field=key,old=a,new=b,max_scaled=err))
    elif key in VARYING_DIGEST:
        if a!=b:
            changes.append(dict(case=tag,field=key,old=a,new=b,max_scaled=None))
    else:
        require(a==b,"value "+key)
    return 1


def compare_array(tag, key, a, b):
    require(a.shape==b.shape and a.dtype==b.dtype and a.dtype.kind in "fiu", "schema "+key)
    octets = a.dtype.itemsize
    def words(v):
        return np.ascontiguousarray(v).view(np.dtype(f"u{octets}"))
    changes = words(a)!=words(b)
    changed = int(changes.sum())
    max_scaled = max_absolute = max_relative = 0.
    missing = 0
    if a.dtype.kind=="f":
        require(not np.isinf(a).any() and not np.isinf(b).any(), "infinite "+key)
        mask = np.isnan(a)
        missing = int(mask.sum())
        require(np.array_equal(mask,np.isnan(b)), "NaN mask "+key)
        require(np.array_equal(a==0,b==0) and not np.any(np.signbit(a[~mask])!=np.signbit(b[~mask])),
                "sign or zero drift "+key)
        require(not np.signbit(b[b==0]).any(), "negative zero "+key)
        diff = np.abs(b[~mask]-a[~mask])
        ref = np.abs(a[~mask])
        max_scaled = float(np.max(diff/np.maximum(1.,ref),initial=0))
        max_relative = float(np.max(diff[ref>0]/ref[ref>0],initial=0))
        max_absolute = float(diff.max(initial=0))
        require(max_scaled<=TOL,"tolerance "+key)
    if key in ("stats","delivered"):
        require(not changes[...,[0,3,4,5]].any(), "bins/ticks "+key)
    elif key=="arrivals":
        require(not changes[...,0].any(), "contact counts")
    elif a.dtype.kind!="f" or tag=="backend" or key=="active_fraction":
        require(not changed, "exact "+key)
    return dict(case=tag,array=key,dtype=a.dtype.str,shape="x".join(map(str,a.shape)),
                values=a.size,missing=missing,changed_words=changed,max_scaled=max_scaled,
                max_absolute=max_absolute,max_relative_nonzero=max_relative,
                old_sha256=sha256(a.tobytes()).hexdigest(),new_sha256=sha256(b.tobytes()).hexdigest())


def array_links(archive, r):
    port = r["port_observation"]
    links = {"stats":port["stats_sha256"],"events":r["spike_sha256"],
             **{k:port["source_split"][k+"_sha256"] for k in ("delivered","arrivals")}}
    require(all(sha256(archive[k].tobytes()).hexdigest()==v for k,v in links.items()), "array links")
    require(len(archive["events"])==sum(r["population_spike_counts"].values())==r["n_spikes"],
            "spike accounting")


def compare_entries(out):
    old,new = (read(d/"smoke_receipts.json") for d in (OLD,NEW))
    inv1,inv2 = (read(d/"backend_inventory.json") for d in (OLD,NEW))
    for k in ("manifest","legacy_input","fractional_input"):
        require(old[k]==new[k],k)
    for k in ("populations","pathways","no_incoming_paths","parameter_archive_sha256","manifest_sha256"):
        require(inv1[k]==inv2[k],k)
    pairs = []
    for d,s,inv in ((OLD,old,inv1),(NEW,new,inv2)):
        require(s["all_computed"] and not s["failures"] and s["git_base"]==inv["git_base"] and
                not s["animal_count"] and not s["biological_validation"], "source conditions")
        require(hash_file(d/"backend.npz")==inv["parameter_archive_sha256"], "backend link")
        batch = {r["case"]:r for r in s["receipts"]}
        require(len(batch)==len(s["receipts"])==18, "batch size")
        pairs.append(batch)
    prior,current = pairs
    require(prior.keys()==current.keys(),"case keys")
    rows,trace,changes = [],[],[]
    for tag in ["backend",*current]:
        paths = [d/(tag+".npz") for d in (OLD,NEW)]
        with np.load(paths[0],allow_pickle=False) as a,np.load(paths[1],allow_pickle=False) as b:
            require(a.files==b.files and len(a.files)==(5 if tag=="backend" else 17), "arrays")
            if tag!="backend":
                x,y = prior[tag],current[tag]
                for p,data,r in zip(paths,(a,b),(x,y),strict=True):
                    require(hash_file(p)==r["archive_sha256"],"archive link")
                    array_links(data,r)
                extra = set()
                leaves = fields(x,y,tag,changes,extra)
                require(extra==ALLOWED_NEW, "unexpected additions "+str(extra^ALLOWED_NEW))
                behavior,graph = y["behavior"],y["graph"]
                require(behavior["incomplete"] and behavior["valid_steps"]==0 and not behavior["generated"]
                        and not behavior["observed"] and not y["animal_count"] and not y["biological_validation"]
                        and graph["native_low_histories_verified"] and y["terminal_projection"]["checked_from_spikes"],
                        "scope or evidence")
                trace.append(dict(case=tag,old_leaves=leaves,dt_ms=y["dt_ms"],condition=y["condition"],
                    events=y["n_spikes"],spike_sha256=y["spike_sha256"],command=y["command_clock"]["expanded_sha256"],
                    topology=graph["topology_sha256"],path_parameters=graph["effective_synapses_sha256"],
                    cell_parameters=graph["effective_cells_sha256"],added_fields=len(extra)))
            for k in a.files:
                rows.append(compare_array(tag,k,a[k],b[k]))
    write_table(out/"array_changes.csv",rows)
    write_table(out/"cases.csv",trace)
    if changes:
        write_table(out/"receipt_changes.csv",changes)
    totals = dict(old_revision=old["git_base"],new_revision=new["git_base"],cases=len(current),
                  added_fields=sorted(ALLOWED_NEW),receipt_changes=len(changes),
                  common_receipt_leaves=sum(x["old_leaves"] for x in trace),arrays=len(rows),
                  changed_words=sum(r["changed_words"] for r in rows),array_elements=sum(r["values"] for r in rows),
                  nan_elements=sum(r["missing"] for r in rows),events=sum(r["events"] for r in trace),
                  max_scaled=max([r["max_scaled"] for r in rows]+[r["max_scaled"] or 0. for r in changes]),
                  changed_arrays=dict(Counter(r["array"] for r in rows if r["changed_words"])))
    return current,inv2,totals

def category(r):
    if r["tag"]=="entry":
        return {0.:"entry_full",10.:"entry_window"}[float(r["start_ms"])]
    if r["tag"]=="lat":
        if r["arm"]=="intact_rest" and float(r["duration_ms"])==5000 and float(r["start_ms"])==0.:
            return "intact_5s"
        return ("other_intact_" if r["arm"].startswith("intact_") else "cut_")+r["arm"].split("_")[-1]
    return {"late":"exchange_override","motor":"motor_"+("intact" if r["arm"]=="intact" else "cut")}[r["tag"]]


def key(r):
    return r["tag"],r["case"],float(r["start_ms"]),float(r["stop_ms"])


def check_period(p, subset, entry, arrivals, inv):
    require(sorted(subset)==list(range(50)), "path census")
    require(all(all(r[name]==p[name] for name in ("arm","seed","dt_ms","duration_ms","spike_sha256"))
                for r in subset.values()), "missing keys")
    main = category(p) in ("entry_full","entry_window","intact_5s")
    counted = Counter()
    error = 0.
    for pid, r in sorted(subset.items()):
        meta = inv["pathways"][pid]
        require(all(r[name]==meta[name] for name in ("source","target","receptor")) and
                r["path"]==meta["name"] and float(r["delay_ms"])==meta["delay_ms"] and
                int(r["edges"])==meta["n_edges"], "path identity")
        if main:
            require(float(r["weight_nS"])==meta["peak_nS"], "changed weight")
        n = {k:int(r[k]) for k in ("eligible_addresses","disabled","zero_release","positive_emitted",
             "before","contacts","pending","at_stop","used_edges","used_sources","reached_targets",
             "edges","source_gids","target_gids","source_spikes","eligible_spikes","unconnected_spikes")}
        require(min(n.values())>=0 and n["source_spikes"]==n["eligible_spikes"]+n["unconnected_spikes"]
                and n["eligible_addresses"]==n["disabled"]+n["zero_release"]+n["positive_emitted"]
                and n["positive_emitted"]==n["before"]+n["contacts"]+n["pending"] and
                n["at_stop"]<=n["pending"] and n["used_edges"]<=min(n["edges"],n["contacts"]) and
                n["used_sources"]<=min(n["source_gids"],n["used_edges"]) and
                n["reached_targets"]<=min(n["target_gids"],n["used_edges"]) and
                len({bool(n[k]) for k in ("used_edges","used_sources","reached_targets","contacts")})==1
                and (n["contacts"]>0)==(float(r["peak_sum_nS"])>0), "flow identity")
        counted.update(positive_weight=int(float(r["weight_nS"])>0),active_paths=int(n["contacts"]>0),
                       used_edges=n["used_edges"],positive_contacts=n["contacts"],
                       with_tail=int(float(r["tail_nS_ms"])>0))
        if p["tag"]!="entry":
            continue
        case = p["case"]
        x = entry[case]
        part = "window" if float(p["start_ms"]) else "full"
        y = arrivals[case,r["path"]]
        require(float(p["stop_ms"])==x["duration_ms"] and float(p["dt_ms"])==x["dt_ms"] and
                p["spike_sha256"]==x["spike_sha256"] and int(p["seed"])==x["seed"]
                and int(y["n_edges"])==n["edges"] and y["active_weight"]==str(meta["peak_nS"]>0)
                and n["contacts"]==int(y[part+"_contact_count"]) and
                n["source_spikes"]==x["population_spike_counts"][r["source"]], "entry contact")
        error = max(error,delta(float(r["peak_sum_nS"]),float(y[part+"_peak_nS"]),"contact strength"))
        if pid==24:
            projection = x["terminal_projection"]
            t = projection[part]
            require(projection["pending_contacts"]==n["pending"] and t["arrived_contacts"]==n["contacts"]
                    and projection["pending_at_stop"]==n["at_stop"], "projection counts")
            for orig,actual in (("peak_sum_nS","arrived_peak_nS"),("area_nS_ms","area_right_nS_ms")):
                error = max(error,delta(float(r[orig]),t[actual],"projection area or peak"))
    require(all(int(p[k])==v for k,v in counted.items()),"period aggregate")
    return dict(category=category(p),**p,
                source_spiking_paths=sum(int(r["source_spikes"])>0 for r in subset.values()),
                eligible_paths=sum(int(r["eligible_spikes"])>0 for r in subset.values()),
                released_by_stop_paths=sum(int(r["positive_emitted"])>0 for r in subset.values()),
                pending_contacts=sum(int(r["pending"]) for r in subset.values()),
                compared_with_new_entry=p["tag"]=="entry",max_scaled=error if p["tag"]=="entry" else None)


def range_of(rows,k):
    values = [int(r[k]) for r in rows]
    return [min(values),max(values)]


def path_profiles(rows, inv, case_sets):
    notes = {0:"legacy_granule_proxy_parallel_to_explicit_relay",
             19:"registered_zero_weight",35:"aggregate_label_no_S1_population",
             44:"no_inbound_Golgi_addresses"}
    results = []
    for pid,meta in enumerate(inv["pathways"]):
        line = dict(pid=pid,path=meta["name"],interpretation=notes.get(pid,"engineering"),
                    address_source=meta["source_type"],source=meta["source"],target=meta["target"],
                    port=meta["receptor"],delay_ms=meta["delay_ms"],peak_nS=meta["peak_nS"],
                    default_enabled=meta["peak_nS"]>0,edges=meta["n_edges"],
                    enabled_edges=meta["n_edges"] if meta["peak_nS"]>0 else 0,
                    x0=meta["initial_x"],u0=meta["initial_u"],tau_rec_ms=meta["tau_rec_ms"])
        for group in case_sets:
            rr = [rows[key(x)][pid] for x in case_sets[group]]
            for metric in ("source_spikes","eligible_spikes","positive_emitted","contacts",
                           "used_edges","used_sources","reached_targets","pending"):
                low,high = range_of(rr,metric)
                line[group+"_"+metric+"_min"],line[group+"_"+metric+"_max"] = low,high
            line[group+"_runs_used"] = sum(int(r["contacts"])>0 for r in rr)
            line[group+"_statuses"] = json.dumps(dict(Counter(r["status"] for r in rr)),sort_keys=True)
        results.append(line)
    return results


def populations(inv):
    results = []
    with np.load(NEW/"backend.npz",allow_pickle=False) as graph:
        params,edges = graph["fp"],graph["edges"]
    for pop in inv["populations"]:
        name = pop["name"]
        a,b = pop["gid_first"],pop["gid_last"]+1
        incoming = edges[(edges[:,1]>=a)&(edges[:,1]<b)]
        require(len(incoming)==pop["incoming_addresses"] and b-a==pop["count"],"population scope")
        encoder = name in ("Ia","Skin")
        extra = {"Ia":"spindle_command_encoder","Skin":"load_shear_command_encoder",
                 "Golgi_L":"bias_without_incoming_graph","Granule_L":"bias_plus_afferents",
                 "IO_L":"escape_rng","MF_L":"rhythm_modulated","SpIN":"rhythm_modulated",
                 "MN":"rhythm_modulated"}.get(name,"membrane_and_graph")
        values = params[a:b,6]
        results.append(dict(**pop,drive_annotation=extra,units_without_incoming=b-a-len(np.unique(incoming[:,1])),
                            base_unit="Hz" if encoder else "pA",base_min=float(values.min()),base_max=float(values.max()),
                            generated_body_feedback=False))
    require([r["name"] for r in results if not r["incoming_addresses"]]==inv["no_incoming_paths"]
            ==["Golgi_L","Ia","Skin"],"input origins")
    return results


def occupancy(out, entry, inv):
    periods,paths = table(OCCUPANCY/"periods.csv"),table(OCCUPANCY/"paths.csv")
    checks = table(CHECK/"arrivals.csv")
    released = {(r["case"],r["path"]):r for r in checks}
    require(len(released)==len(checks)==900 and len(periods)==len(set(map(key,periods)))==200,"source tables")
    rows = defaultdict(dict)
    for r in paths:
        pid = int(r["pid"])
        require(pid not in rows[key(r)],"duplicate path")
        rows[key(r)][pid] = r
    require(rows.keys()==set(map(key,periods)), "period coverage")
    data = [check_period(p,rows[key(p)],entry,released,inv) for p in periods]
    selections = {g:[r for r in data if r["category"]==g] for g in ("entry_full","entry_window","intact_5s")}
    for group,selected in selections.items():
        if group.startswith("entry"):
            require(len(selected)==18 and {r["case"] for r in selected}==set(entry),"entry sample")
        else:
            require(len(selected)==7 and len({r["seed"] for r in selected})==5 and
                    len({r["dt_ms"] for r in selected})==3,"old sample")
    summary = {}
    for group,rr in selections.items():
        summary[group] = dict(records=len(rr),distinct_event_digests=len({r["spike_sha256"] for r in rr}),
            seed_grid_pairs=sorted({(int(r["seed"]),float(r["dt_ms"])) for r in rr}),
            limits={name:range_of(rr,name) for name in ("positive_weight","source_spiking_paths","eligible_paths",
              "released_by_stop_paths","active_paths","used_edges","positive_contacts","pending_contacts")})
    wiring = path_profiles(rows,inv,selections)
    pops = populations(inv)
    write_table(out/"pathways.csv",wiring)
    write_table(out/"populations.csv",pops)
    write_table(out/"windows.csv",data)
    return dict(reference=summary,window_counts=dict(Counter(x["category"] for x in data)),
        comparisons=2*len(checks),max_scaled=max(r["max_scaled"] or 0. for r in data),
        unused_intact_ids=[row["pid"] for row in wiring if not row["intact_5s_runs_used"]],
        legacy_proxy=0,external_encoders=["Ia","Skin"],no_incoming=inv["no_incoming_paths"],
        window_note="Release and source counts run through stop. Only arrivals in [start,stop) count for usage.",
        history_note="The 5 s intact files are archived engineering runs, not runs of the revised solver.",
        addressing_note="Edges are address rows. Distinct receptor rows can share the same source-target pair.")


def run(out):
    inputs = {str(p.relative_to(ROOT)):network_rescore.verify_inputs(p,s) for p,s in LOCKS.items()}
    current,inv,comp = compare_entries(out)
    activity = occupancy(out,current,inv)
    report = dict(context(__file__,PLAN,network_spike_support.__file__,network_rescore.__file__,
                          *(d/"sha256.json" for d in LOCKS)),
        input_files=inputs,entry_comparison=comp,activity=activity,simulations_executed=0,
        post_hoc=True,scale_limit=TOL,passed=True,
        scope="MP synthetic entries. Nominal pressure and gain uncalibrated. No behavior generated.")
    save(out/"receipt.json",report)
    index(out)
    print(json.dumps(comp,sort_keys=True))
    for group,value in activity["reference"].items():
        print(group,value["limits"])
    print("unoccupied in all 5 s intact archives",activity["unused_intact_ids"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    run(fresh(parser.parse_args().output))
