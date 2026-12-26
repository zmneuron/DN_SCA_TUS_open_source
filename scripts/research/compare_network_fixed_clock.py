"""Reconcile the independent two-clock tables with both archived numerical grids."""
import argparse
import csv
import math
from pathlib import Path

import numpy as np

from network_artifacts import RESEARCH, context, fresh, hash_file, save, index
from network_rescore import verify_inputs
from network_spike_support import gid_digest, require, write_table, score_window

BASE = RESEARCH/"cycle_13"
OLD = BASE/"route_grid_check_01"
NEW = BASE/"fixed_clock_check_01"
PEER = BASE/"fixed_clock_peer"
CACHE = PEER/"results"
LOCK = {OLD:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
        NEW:"bbd5fba96b8a81092048df425672de66bf56608b8763521a103a836b6e87e6ad",
        BASE/"fixed_clock_01":"0b7230ea8261858466fb1e5fe78a58d4720ea3837ca8152e0bb344a2ec6238ac",
        BASE/"route_grid_01":"117e1b92f28ce3595d7f71c428f927a06607e3148981531cc6ab5dcb25b3a5b4",
        BASE/"route_delay_01":"c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
        RESEARCH/"cycle_02/lat_v2":"2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca"}
PIN = "f6a0a9c5a1a6430a35aa3c1dd247cf6bfe83a18f1bffd1ef0528e30e56a78dd8"
COLUMNS = {"lat_spikes":"source_spikes","vl_spikes":"VL_spikes","carry":"start_pending",
           "pending":"pending","arrived":"arrived","projecting_spikes":"projecting_spikes",
           "generated":"generated","at_start":"at_start","at_end":"at_stop"}
NAMES = {"full":"full","tail":"suffix"}
SCOPES = {"pair_window":"pair","pair_both_windows":"fixed","clock_six":"across",
          "both_clocks_all":"across","matched_grid_clocks":"fixed"}
TOL = 1e-10


def table(name,root=CACHE):
    with (root/(name+".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def keyed(name,fields,root=CACHE,keep=lambda r:True):
    rows=[r for r in table(name,root) if keep(r)]
    result={tuple(r[k] for k in fields.split()):r for r in rows}
    require(len(rows)==len(result),name+" duplicate")
    return result


def diff(a,b):
    value = abs(float(a)-float(b))
    require(value <= TOL*max(1.,abs(float(b))),f"disagreement {a} vs {b}")
    return value


def peer_inventory():
    listing=PEER/"SHA256SUMS"
    require(hash_file(listing)==PIN, "peer timestamped delivery")
    lines=[line.split("  ",1) for line in listing.read_text().splitlines()]
    names={str(p.relative_to(PEER)) for p in PEER.rglob("*") if p.is_file()}
    require(len(lines)==26 and names=={"SHA256SUMS"}|{n for _,n in lines},"unexpected file")
    for digest,name in lines:
        require(hash_file(PEER/name)==digest and not (PEER/name).is_symlink(),name)


def main(out):
    peer_inventory()
    checked={f.name:verify_inputs(f,h) for f,h in LOCK.items()}
    counts=keyed("counts","clock solver step_us arm window")
    values=keyed("lat_by_gid","clock solver step_us arm window gid")
    gates=keyed("gates","clock solver step_us")
    roster=keyed("mf_means_and_rosters","clock solver step_us window support")
    splits=keyed("posthoc_split","clock solver step_us window metric")
    omissions=keyed("posthoc_omit_one","clock solver step_us support")
    changes=keyed("event_changes","solver step_us arm window",NEW)
    symmetric=keyed("symmetric_difference","solver step_us arm window population")
    indices=keyed("clock_contrasts","clock solver step_us arm window",NEW)
    unique, errors, examples, critical = {}, [0.], [], []
    all_lat=np.arange(1582,1807)
    for clock,archive,tag in (("original",OLD,"neural"),("fixed",NEW,"fixed100")):
        outputs=keyed("projection","solver step_us arm window",archive)
        pairs=keyed("paired","solver step_us arm window",archive,lambda r:r["population"]=="Lat_E_L")
        patterns=keyed("patterns","solver step_us",archive)
        scores={}
        for r in table("sources",archive):
            solver,h,arm = r["solver"],r["step_us"],r["arm"]
            us=int(h)
            path=RESEARCH/r["path"]
            if path not in unique:
                with np.load(path if path.is_file() else path/"raw.npz",allow_pickle=False) as buf:
                    e=buf["events"]
                e=e[e[:,0]<=2180000//us]
                require(r["spike_sha256"]==gid_digest(e),"identity")
                unique[path]={w:score_window(e,2576,cut//us,2180000//us,us/1000)
                              for w,cut in (("full",2000000),("tail",2120500))}
            for w,main_w in NAMES.items():
                k=clock,solver,h,arm,w
                other=counts.pop(k)
                original=outputs.pop((solver,h,arm,main_w))
                for a,b in COLUMNS.items():
                    require(int(other[a])==int(original[b]),"counts "+a)
                s=unique[path][w]
                scores[solver,h,arm,w]=s
                ct=s["spike_count"][all_lat]
                require((int(other["active_n"]),int(other["at_least_3_n"]))==
                        (int((ct>0).sum()),int((ct>=3).sum())),"cell coverage")
                for gid in all_lat:
                    peer=values.pop(k+(str(gid),))
                    require(s["spike_count"][gid]==int(peer["n"]),"per-unit count")
                    for metric in ("isi_cv","cv2"):
                        v=s[metric][gid]
                        if math.isnan(v):
                            require(peer[metric]=="","undefined CV filled")
                        else:
                            errors.append(diff(v,peer[metric]))
        require(not outputs,"extra projection")
        for (solver,h),record in patterns.items():
            peer=gates.pop((clock,solver,h))
            for a,b in (("local_pass","mf_fixed_pattern"),("six_pass","mf_across_pattern"),
                        ("all_pass","mf_across_pattern"),("direct_pass","direct_pattern")):
                require(peer[a]==record[b], "strict gate")
            support={}
            for w,main_w in NAMES.items():
                row=pairs[solver,h,"mf",main_w]
                for label,field in SCOPES.items():
                    item=roster.pop((clock,solver,h,w,label))
                    ids=np.array(list(map(int,item["gids"].split())),dtype=int)
                    require(gid_digest(ids)==row[field+"_sha256"] and
                            len(ids)==int(row[field+"_n"])==int(item["n"]), "roster identities")
                    for m in ("isi_cv","cv2"):
                        errors.append(diff(item[m+"_delta"],row[field+"_"+m]))
                        if label=="both_clocks_all":
                            errors.append(diff(item[m+"_delta"],indices[tag,solver,h,"mf",main_w]["both_"+m]))
                    if field!="pair":
                        require(np.array_equal(support.setdefault(field,ids),ids),"support across windows")
                ids,common = support["fixed"],support["across"]
                remainder=np.setdiff1d(ids,common)
                for metric in ("isi_cv","cv2"):
                    item=splits.pop((clock,solver,h,w,metric))
                    a,b=[scores[solver,h,arm,w][metric] for arm in ("mf","sham")]
                    x=a-b
                    means=[math.fsum(x[g])/len(g) for g in (ids,common,remainder)]
                    for mean,field in zip(means,("local_delta","all_delta","only_local_delta")):
                        errors.append(diff(mean,item[field]))
                    errors.append(diff(means[0],(means[1]*len(common)+means[2]*len(remainder))/len(ids)))
                    require(len(remainder)==int(item["only_local_n"]), "complement")
                    examples.append(dict(clock=clock,solver=solver,step_us=h,window=w,metric=metric,
                            local_n=len(ids),local=means[0],common_n=len(common),common=means[1],
                            rest_n=len(remainder),rest=means[2],opposite=means[0]*means[1]<0))
            for scope,key in (("local","fixed"),("all","across")):
                item=omissions.pop((clock,solver,h,scope))
                ids=support[key]
                def passed(g):
                    x=[math.fsum(scores[solver,h,"mf",w]["isi_cv"][g]-
                                 scores[solver,h,"sham",w]["isi_cv"][g])/len(g) for w in NAMES]
                    return x[0]>0 and x[1]<0
                ref=passed(ids)
                flips=[int(g) for g in ids if passed(ids[ids!=g])!=ref]
                ok=len(ids)-len(flips) if ref else len(flips)
                require(item["original_pass"]==str(ref) and int(item["omit_one_pass_n"])==ok
                        and flips==list(map(int,item["changed_gids"].split())), "single omission")
                critical.append(dict(clock=clock,solver=solver,step_us=h,scope=scope,n=len(ids),
                                     original=ref,passed_after_omission=ok,changed=len(flips)))
    for (solver,h,arm,w,pop),r in symmetric.items():
        if w=="record" or arm=="sham":
            if arm=="sham":
                require(int(r["symmetric"])==0,"sham difference")
            elif w=="record":
                require(r["symmetric"]==symmetric[solver,h,arm,"full",pop]["symmetric"],"prefix change")
            continue
        m=changes[solver,h,arm,NAMES[w]]
        prefix=("all" if pop=="network" else pop)+"_"
        for name,field in (("original_n","old"),("fixed_n","fixed"),("only_original","removed"),
                           ("only_fixed","added"),("net","diff"),("symmetric","symmetric")):
            require(r[name]==m[prefix+field], "event sets "+name)
    require(not any((values,counts,roster,splits,gates,omissions)) and len(symmetric)==162
            and (len(unique),len(critical),len(examples))==(26,24,48),"coverage")
    write_table(out/"split.csv",examples)
    write_table(out/"omit_one.csv",critical)
    summary=dict(verified=True,input_files=checked,peer_pin=PIN,distinct_archives=len(unique),
                 cell_rows=16200,spike_and_projection_rows=72,roster_rows=120,settings=12,
                 symmetric_rows=len(symmetric),split_rows=len(examples),single_omission_rows=len(critical),
                 max_abs_error=max(errors),continuous_comparisons=len(errors)-1,post_hoc_diagnostics=True,
                 simulations=0,independent_biological_validation=False)
    save(out/"receipt.json",dict(context(__file__,PEER/"SHA256SUMS",PEER/"CRITERIA_zh.md",
         Path(verify_inputs.__code__.co_filename),Path(score_window.__code__.co_filename)),**summary))
    index(out)
    print(summary)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--output",required=True,type=Path)
    main(fresh(cli.parse_args().output))
