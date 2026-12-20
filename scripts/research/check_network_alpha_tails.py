"""Diagnose alpha-port discrepancies from archived spikes, without simulating a network."""
from __future__ import annotations

import argparse
import ctypes
from decimal import Decimal as D, localcontext
from functools import lru_cache
import json
import math
from pathlib import Path
import sys

import numpy as np

from scripts.research import (check_network_mf_switches as design, network_rescore as archive,
                              check_network_path_activity as old, network_path_activity as replay)
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import require, write_table

HERE = RESEARCH/"cycle_12"
FAILED = HERE/"mf_check_02"
NEW = HERE/"mf_01"
SOURCES = {FAILED:"131184a1a0a40ffb56111d50f4c0789a48f7c145a37163805b250b001a4492cd",
           NEW:"86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5",
           design.BRIDGE:design.HASHES[design.BRIDGE],**old.INPUTS}
UNIT = math.ulp(0.)
FMA = ctypes.CDLL(None).fma
FMA.restype = ctypes.c_double
FMA.argtypes = [ctypes.c_double]*3


def exact_area(history,h,tau,start,stop):
    """High-precision finite first moment and integral. Age k=1 on the first right edge."""
    with localcontext() as ctx:
        ctx.prec = 88
        step = D.from_float(float(h))
        t = D.from_float(float(tau))
        u = step/t
        q = (-u).exp()
        den = 1-q
        e = D(1).exp()
        def tail(j):
            return (j+q/den)*(-u*j).exp()/den
        def integral(j):
            return (1+j*u)*(-u*j).exp()
        right,analytic = D(0),D(0)
        for at,peak in history:
            if at>=stop:
                continue
            a,b = max(start-at,0),stop-at
            w = e*D.from_float(float(peak))
            right += w*step*u*(tail(a+1)-tail(b+1))
            analytic += w*t*(integral(a)-integral(b))
        return right,analytic


@lru_cache(maxsize=256)
def stepped(history,h,tau,start,stop,mode):
    """Contrast IEEE-754 multiplication/addition order with two possible contractions."""
    arrivals = {}
    for at,w in history:
        arrivals[at] = arrivals.get(at,0.)+w
    x = g = area = 0.
    u = h/tau
    d,r = math.exp(-u),u*math.exp(-u)
    first_fixed = None
    for k in range(stop):
        x += math.e*arrivals.get(k,0.)
        prev = x,g
        if mode=="unfused":
            g = d*g+r*x
        elif mode=="fuse_g":
            g = FMA(d,g,r*x)
        elif mode=="fuse_x":
            g = FMA(r,x,d*g)
        else:
            raise ValueError(mode)
        x *= d
        if (x,g)==prev and g>0:
            if first_fixed is None:
                first_fixed = k
        else:
            first_fixed = None
        if k>=start:
            area += h*g
    return area,x,g,first_fixed


def cases():
    for root in (NEW,design.BRIDGE):
        for path in sorted(root.glob("*/ports.npz")):
            yield root.name,path.parent.name,json.loads((path.parent/"record.json").read_bytes()),path
    for tag,_,key,r,path in old.cases():
        if tag in ("late","entry"):
            yield tag,key,r,path


def positive_history(events,edges,paths,r,target,channel):
    terms,notes = [],[]
    for src,dst,pid,delay,port in edges[edges[:,1]==target]:
        if (0 if port==3 else port)!=channel:
            continue
        p = paths[pid]
        if p["peak_nS"]==0:
            continue
        h = r["dt_ms"]
        lag = round(p["delay_ms"]/h)
        require(delay*.1==p["delay_ms"] and lag*h==p["delay_ms"],"grid")
        ts = events[events[:,1]==src,0].tolist()
        released = replay.release_train(ts,p,h)
        for t,w in zip(ts,released):
            notes.append(dict(source=int(src),pid=int(pid),emitted=t,arrival=t+lag,peak=float(w)))
            if w>0:
                terms.append((t+lag,float(w)))
    return tuple(sorted(terms)),notes


def investigate(events,edges,paths,r,slot,params,groups,val):
    gid,port = slot
    start,stop = r["port_observation"]["source_split"]["start_tick"],r["port_observation"]["source_split"]["stop_tick"]
    pop, = [p for p,ids in groups.items() if p!="total" and gid in ids]
    tau = params["populations"][pop][8+port]
    h = r["dt_ms"]
    history,notes = positive_history(events,edges,paths,r,gid,port)
    observed = tuple((i,w) for i,w in history if i<stop)
    require(observed,"nonzero tail with no positive history")
    ref,analytic = exact_area(observed,h,tau,start,stop)
    compare = {}
    for mode in ("unfused","fuse_g","fuse_x"):
        area,x,g,stuck = stepped(observed,h,tau,start,stop,mode)
        compare.update({mode+"_area":area,mode+"_x_hex":x.hex(),mode+"_g_hex":g.hex(),
                        mode+"_fixed_tick":stuck,mode+"_reproduces_native":area==val})
    return dict(population=pop,gid=gid,port=port,dt_ms=h,tau_ms=tau,decay=math.exp(-h/tau),
                drive_kernel=h/tau*math.exp(-h/tau),start_tick=start,stop_tick=stop,
                positive_count=len(observed),first_at=observed[0][0],last_at=observed[-1][0],
                ms_before_start=(start-observed[-1][0])*h,age_in_tau=(start-observed[-1][0])*h/tau,
                native_area=val,native_units=val/UNIT,right_decimal=str(ref),analytic_decimal=str(analytic),
                rounded_reference=float(ref),reference_in_units=str(ref/D.from_float(UNIT)),
                zero_agrees=(val>0)==(float(ref)>0),strict_relative=math.isclose(val,float(ref),rel_tol=1e-10),
                **compare),notes


def audit(out):
    counts = {str(k.relative_to(RESEARCH)):archive.verify_inputs(k,h) for k,h in SOURCES.items()}
    ids = json.loads((FAILED/"port_failures.json").read_bytes())
    require(all((r["kind"],r["column"])==("delivered",1) and r["presence_failure"] for r in ids),
            "additional kinds of port failures")
    bad = {(q["key"],q["gid"],q["port"]):q["native"] for q in ids}
    require(len(bad)==len(ids),"duplicate discrepancy")
    graph,groups,_,edges,paths = archive.read_graph()
    params = replay.parameters()
    report,diagnoses,raw,found = [],[],[],set()
    for tag,key,r,path in cases():
        with np.load(path,allow_pickle=False) as z:
            delivered = z["delivered"][:,:,:,2]
            merged = z["stats"][:,:,2]
            events = z["events"]
        replay.verify_events(r,events,graph,groups)
        mask = (delivered>0)&(delivered<sys.float_info.min)
        small = (merged>0)&(merged<sys.float_info.min)
        require(not mask[1:].any() and not (small&~mask[0]).any(),"injected or merged-only tiny values")
        targets = {(int(i),int(j)) for i,j in np.argwhere(mask[0])}
        targets |= {(i,j) for name,i,j in bad if name==key}
        report.append(dict(tag=tag,key=key,graph_slots=delivered[0].size,spikes=len(events),
                           positive_graph=int(np.sum(delivered[0]>0)),subnormal_graph=int(mask[0].sum()),
                           subnormal_merged=int(small.sum()),subnormal_injected=int(mask[1].sum()),
                           subnormal_surrogate=int(mask[2].sum()),examined=len(targets)))
        if not targets:
            continue
        rows = replay.checked_paths(paths,r)
        for gid,port in sorted(targets):
            val = float(delivered[0,gid,port])
            rec = (key,gid,port)
            if rec in bad:
                require(val==bad[rec],"source port changed")
                found.add(rec)
            detail,hist = investigate(events,edges,rows,r,(gid,port),params,groups,val)
            diagnoses.append(dict(tag=tag,key=key,failed_port=rec in bad,**detail))
            raw.extend(dict(key=key,target=gid,port=port,**entry) for entry in hist)
    require(set(bad)==found and len(report)==70,"missing source archive")
    write_table(out/"coverage.csv",report)
    write_table(out/"diagnoses.csv",diagnoses)
    write_table(out/"release_trains.csv",raw)
    receipt = dict(context(__file__,HERE/"tail_protocol.md",design.__file__,archive.__file__,old.__file__,
                   replay.__file__,archive.ARCHIVE,*(k/"sha256.json" for k in SOURCES)),
                   verified_inputs=counts,observed_windows=len(report),diagnosed_slots=len(diagnoses),
                   archives_with_flags=sum(bool(q["examined"]) for q in report),
                   unique_sources=sorted({v["source"] for v in raw if v["peak"]>0}),
                   measured_areas_matching_decimal=sum(v["strict_relative"] for v in diagnoses),
                   zero_mismatch_count=sum(not v["zero_agrees"] for v in diagnoses),
                   decimal_precision=88,old_port_failures=len(found),simulations_executed=0,
                   legacy_pass_reinstated=False)
    save(out/"receipt.json",receipt)
    index(out)
    print({k:v for k,v in receipt.items() if k not in ("source_sha256","verified_inputs")})
    print(diagnoses[0])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    audit(fresh(p.parse_args().output))
