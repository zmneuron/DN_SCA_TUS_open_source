"""Offline sensitivity of identical-count records to GID and timing resolution."""
from __future__ import annotations

import argparse
from collections import defaultdict
import heapq
import json
from pathlib import Path

import numpy as np

from scripts.research import check_network_entry as entry, network_rescore as audit
from scripts.research.network_artifacts import RESEARCH, fresh, context, index, save
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH / "cycle_10"
PROTOCOL = BASE / "timing_resolution.md"
CHECK = "ff08f4a324883505ef0998f901814650cd4379e4c91568462791df34a081b7e2"


def match(left, right, limit):
    """Earliest feasible one-to-one matches and an independent subsequence length."""
    i=j=pairs=0
    while i<len(left) and j<len(right):
        if left[i]+limit<right[j]:
            i+=1
        elif right[j]+limit<left[i]:
            j+=1
        else:
            pairs+=1
            i+=1
            j+=1
    previous=[0]*(len(right)+1)
    for t in left:
        row=[0]
        for k,u in enumerate(right):
            row.append(max(row[k],previous[k+1],previous[k]+int(abs(t-u)<=limit)))
        previous=row
    require(previous[-1]==pairs,"greedy solution differs from dynamic program")
    return pairs


def lower_bounds(edges, paths, target, h, start):
    """Strict propagation bound from first differing arrival, including the next update."""
    stop=round(20./h)
    first=np.full(2576,stop+1,dtype=int)
    first[target]=start+1
    queue=[(start+1,int(g)) for g in target]
    heapq.heapify(queue)
    adj=defaultdict(list)
    delay=[1+round(p["delay_ms"]/h) if p["peak_nS"]>0 else None for p in paths]
    for pre,post,pid,_,_ in edges.tolist():
        if delay[pid] is not None:
            adj[pre].append((post,delay[pid]))
    while queue:
        t,i=heapq.heappop(queue)
        if t!=first[i]:
            continue
        for post,lag in adj[i]:
            if t+lag<first[post]:
                first[post]=t+lag
                heapq.heappush(queue,(t+lag,post))
    return first


def compare(x,y,h,begin,earliest,groups,tag,rows,detail):
    counts=np.zeros((2576,7),int)
    first=np.full(2576,round(20/h)+1,dtype=int)
    left,right=defaultdict(list),defaultdict(list)
    for train,table in ((x,left),(y,right)):
        for tick,gid in train[train[:,0]>round(begin/h)].tolist():
            table[gid].append(tick)
    for gid in sorted(left.keys()|right.keys()):
        a,b=left[gid],right[gid]
        n=len(a)+len(b)
        mismatch=[n-2*match(a,b,round(limit/h)) for limit in (0,.1,.5)]
        different=set(a)^set(b)
        require(len(different)==mismatch[0]>=mismatch[1]>=mismatch[2]>=abs(len(a)-len(b)),
                "timing or identity decomposition")
        if different:
            first[gid]=min(different)
        for t in sorted(different):
            require(t>=earliest[gid],"an event preceded all possible routes")
            detail.append(dict(**tag,start_ms=begin,gid=gid,tick=t,side="left" if t in a else "right",
                               earliest_possible_tick=earliest[gid],slack_ticks=t-earliest[gid]))
        counts[gid]=(len(a),len(b),abs(len(a)-len(b)),*mismatch,int(bool(different)))
    for pop,ids in groups.items():
        na,nb,unpaired,exact,coarse,block,n_gid=map(int,counts[ids].sum(axis=0))
        rows.append(dict(**tag,start_ms=begin,stop_ms=20,population=pop,n_units=len(ids),
                    left_spikes=na,right_spikes=nb,same_count=na==nb,same_per_gid_count=unpaired==0,
                    same_raster=exact==0,units_different=n_gid,
                    unmatched_exact=exact,unmatched_0p1=coarse,unmatched_0p5=block,
                    irreducible_count_mismatch=unpaired,
                    possible_same_gid_retimed_pairs=(exact-unpaired)//2,
                    first_differing_tick=int(first[ids].min()) if exact else None))


def run(out):
    audit.verify_inputs(entry.INPUT,entry.DIGESTS[entry.INPUT])
    audit.verify_inputs(BASE/"entry_check_01",CHECK)
    _,groups,_,edges,paths=audit.read_graph()
    summary=json.loads((entry.INPUT/"smoke_receipts.json").read_text())
    require(summary["all_computed"],"incomplete batch")
    rows,detail=[],[]
    for h in (.1,.05,.025):
        data={}
        for arm in ("sham","legacy_drive","partial_gate"):
            fixture,condition=("legacy_drive","sham") if arm=="sham" else (arm,"TUS")
            for status in ("H","D"):
                key=f"{fixture}_{round(10000*h)}_{status}_{condition}"
                with np.load(entry.INPUT/f"{key}.npz",allow_pickle=False) as raw:
                    ev=raw["events"]
                if status=="H":
                    data[arm]=ev
                else:
                    require(np.array_equal(data[arm],ev),"neutral control")
        for a,b in (("legacy_drive","partial_gate"),("sham","legacy_drive"),("sham","partial_gate")):
            p,q=entry.gate_plan(a,h)[1],entry.gate_plan(b,h)[1]
            start=min(t for t in p.keys()|q.keys() if p.get(t)!=q.get(t))
            earliest=lower_bounds(edges,paths,groups["Lat_E_L"],h,start)
            tag=dict(dt_ms=h,left=a,right=b,first_gate_difference=start)
            for begin in (0,10):
                compare(data[a],data[b],h,begin,earliest,groups,tag,rows,detail)
    write_table(out/"comparisons.csv",rows)
    write_table(out/"events.csv",detail)
    require(len(rows)==18*23 and len(detail)==sum(r["unmatched_exact"] for r in rows if r["population"]=="total"),
            "missing comparison")
    save(out/"receipt.json",dict(context(__file__,entry.__file__,audit.__file__,PROTOCOL,entry.INPUT/"sha256.json",
             BASE/"entry_check_01/sha256.json"),simulations_executed=0,source_graph=audit.ARCHIVE_DIGEST,
             post_hoc=True, comparisons=len(rows),mismatch_rows_including_overlapping_windows=len(detail),
             matching_crosscheck="dynamic programming, same GID",arithmetic_checks=True,
             propagation_lower_bound_violations=0, causal_mechanism=False))
    index(out)
    for r in rows:
        if r["start_ms"]==0 and r["left"]=="legacy_drive" and r["unmatched_exact"]:
            print(*(r[k] for k in ("dt_ms","population","units_different","unmatched_exact",
                             "unmatched_0p1","unmatched_0p5","irreducible_count_mismatch","first_differing_tick")))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    run(fresh(p.parse_args().output))
