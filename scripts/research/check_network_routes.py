"""Recount route rasters using only the manifest, files and independent estimators."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import statistics
import struct

import numpy as np

from scripts.research.network_artifacts import SOURCE, context, fresh, hash_file, index, save

MANIFEST = SOURCE / "manifest_v2.json"
EXPECT = (("direct","same_product"), ("direct","carrier_only"), ("sham","zero_pressure"),
          ("sham","zero_gain"), ("sensory_io","off_focus_io"))
MAIN = ("sham","direct","sensory","off_focus")
WINDOWS = ((2000,2500),(2500,3000))


def digest(a):
    return sha256(np.asarray(a, dtype="<i4").tobytes()).hexdigest()


def layout():
    result={}
    start=0
    for item in json.loads(MANIFEST.read_text())["populations"]:
        result[item["name"]]=range(start,start+item["count"])
        start+=item["count"]
    result["total"]=range(start)
    return result


def drive(spec,groups):
    route,pop,pressure,gain,carrier=spec
    ids=list(groups[pop]) if pressure*gain else []
    header=struct.pack("<dq",.1,len(ids))+np.asarray(ids,dtype="<i4").tobytes()
    events=sha256()
    if ids:
        if pressure*gain!=.005:
            raise ValueError("unexpected audit fixture")
        for tick in range(20000,25000,10):
            for k in (1,2,3,4,5):
                events.update(struct.pack("<qd",tick+k,.001))
    return sha256(header+events.digest()).hexdigest()


def recount(events,groups,start,stop):
    n=len(groups["total"])
    trains=[[] for _ in range(n)]
    segment=events[(events[:,0]>start*10)&(events[:,0]<=stop*10)]
    for t,gid in segment.tolist():
        trains[gid].append(t)
    counts=[len(train) for train in trains]
    cv={}
    for gid,train in enumerate(trains):
        if len(train)>=3:
            gaps=[b-a for a,b in zip(train,train[1:])]
            cv[gid]=statistics.stdev(gaps)/statistics.mean(gaps)
    for pop,ids in groups.items():
        values=[cv[gid] for gid in ids if gid in cv]
        spikes=sum(counts[i] for i in ids)
        here=segment[(segment[:,1]>=ids.start)&(segment[:,1]<ids.stop)]
        yield pop,dict(event_sha256=digest(here),spike_count=spikes,
                       n_silent=sum(counts[i]==0 for i in ids),n_isi_cv=len(values),n_cells=len(ids),
                       firing_rate_hz=1000*spikes/len(ids)/(stop-start),
                       isi_cv=statistics.mean(values) if values else None)


def check(folder,output):
    dest=fresh(output)
    evidence=folder/"sha256.json"
    for name,meta in json.loads(evidence.read_text()).items():
        if meta["sha256"]!=hash_file(folder/name):
            raise ValueError(f"modified file {name}")
    groups=layout()
    protocol=json.loads((folder/"protocol.json").read_text())
    cases=protocol["cases"]
    if (protocol["seeds"]!=list(range(20261219,20261224)) or len(cases)!=10
            or protocol["dt_ms"]!=.1 or len(groups)!=23):
        raise ValueError("incomplete audit matrix")
    failures,errors,calculated,full=[],[],{},{}
    pairs=[]
    for seed in protocol["seeds"]:
        data=json.loads((folder/f"s{seed}.json").read_text())
        with np.load(folder/f"s{seed}.npz",allow_pickle=False) as z:
            events={key:z[key] for key in z.files}
        if set(events)!=set(cases) or set(data)!=set(cases):
            raise ValueError("missing raster or receipt")
        for case,raster in events.items():
            r=data[case]
            full[seed,case]=digest(raster)
            if not (digest(raster)==r["spike_sha256"] and len(raster)==r["n_spikes"]
                    and drive(cases[case],groups)==r["exposure_delivery"]["scheduled_spatial_tick_peak_sha256"]
                    and np.all(np.diff(raster[:,0])>=0) and np.all((raster[:,0]>0)&(raster[:,0]<=30000))
                    and np.all((raster[:,1]>=0)&(raster[:,1]<2576))):
                failures.append([seed,case,"raw"])
            for start,stop in WINDOWS:
                for pop,summary in recount(raster,groups,start,stop):
                    calculated[seed,case,start,pop]=summary
        for a,b in EXPECT:
            match=(np.array_equal(events[a],events[b]) and data[a]["terminal_dose"]==data[b]["terminal_dose"])
            pairs.append(dict(seed=seed,left=a,right=b,identical=match))
            if not match:
                failures.append([seed,a,b,"equality"])
        print(seed,len(calculated),"independent summaries",flush=True)
    def compare(row,wanted,key):
        for field,value in wanted.items():
            actual=row[field]
            if value is None:
                ok=not actual
            elif isinstance(value,str):
                ok=value==actual
            elif isinstance(value,int):
                ok=float(actual)==value
            else:
                errors.append(abs(value-float(actual)))
                ok=errors[-1]<=1e-10
            if not ok:
                failures.append([*key,field,value,actual])
    seen=set()
    with (folder/"populations.csv").open() as f:
        for row in csv.DictReader(f):
            key=(int(row["seed"]),row["case"],int(row["start"]),row["population"])
            if key in seen:
                raise ValueError("duplicate summary")
            seen.add(key)
            compare(row,calculated[key],key)
    if seen!=set(calculated):
        raise ValueError("omitted summaries")
    compared=set()
    counts=Counter()
    with (folder/"pairs.csv").open() as f:
        for row in csv.DictReader(f):
            seed,start,pop,a,b=int(row["seed"]),int(row["start"]),row["population"],row["left"],row["right"]
            key=(seed,start,pop,a,b)
            if key in compared:
                raise ValueError("duplicate pair")
            compared.add(key)
            x,y=(calculated[seed,z,start,pop] for z in (a,b))
            equal=x["spike_count"]==y["spike_count"]
            same=x["event_sha256"]==y["event_sha256"]
            diff=y["isi_cv"]-x["isi_cv"] if x["isi_cv"] is not None and y["isi_cv"] is not None else None
            compare(row,dict(same_count=int(equal),same_window_events=int(same),
                    same_entire_raster=int(full[seed,a]==full[seed,b]),
                    delta_spikes=y["spike_count"]-x["spike_count"],
                    delta_hz=y["firing_rate_hz"]-x["firing_rate_hz"],delta_cv=diff,
                    n_cv_left=x["n_isi_cv"],n_cv_right=y["n_isi_cv"]),key)
            if a in MAIN and b in MAIN:
                counts[pop,"total"]+=1
                counts[pop,"events_identical"]+=same
                counts[pop,"equal_count_different_events"]+=int(equal and not same)
    expected_pairs={(seed,start,pop,a,b) for seed in protocol["seeds"] for start,_ in WINDOWS
                    for pop in groups for a,b in combinations(cases,2)}
    if compared!=expected_pairs:
        raise ValueError("incomplete pairwise comparison")
    stats={pop:{k:counts[pop,k] for k in ("total","events_identical","equal_count_different_events")}
           for pop in groups}
    save(dest/"receipt.json",dict(context(__file__,MANIFEST,evidence),raw_rasters=len(full),
            main_route_pairs=stats,predicted_identical=pairs,n_summaries=len(seen),
            n_comparisons=len(compared),n_float_checks=len(errors),max_error=max(errors),
            failures=failures,engineering_checks=not failures,
            limits="Recount on the same files. Counterexamples disallow unique inference from the tested outputs."))
    index(dest)
    print("failures",len(failures),"maximum error",max(errors),"Lat_E_L",stats["Lat_E_L"])
    return int(bool(failures))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    raise SystemExit(check(args.input,args.output))
