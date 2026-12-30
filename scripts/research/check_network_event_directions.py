"""Adjudicate rate and active-fraction contrasts from integer event counts."""
from __future__ import annotations
import argparse, csv, gzip, json
from fractions import Fraction
from pathlib import Path
import numpy as np
from scripts.research import network_rescore as audit, check_network_late as late
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import STATES, CONTRASTS, require, gid_digest

HISTORY=RESEARCH/"cycle_10"
PINS={"late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3"}
N=2576; DURATION_MS=3000

def exact_rate(count,n):
    return Fraction(int(count)*1000, DURATION_MS*int(n))

def exact_active(count,n):
    return Fraction(int(count),int(n))

def contrasts(values):
    dd,ud,du,uu=values
    return (ud-dd,du-dd,uu-dd,uu-ud-du+dd)

def old_scalar(v):
    return None if v is None else Fraction.from_float(float(v))

def main(out):
    graph,groups,_,_,_=audit.read_graph()
    require(audit.hash_file(HISTORY/"late_01"/"sha256.json")==PINS["late_01"],"late pin")
    records=[]; mismatches=[]
    for method,h in late.GRID:
        folder=HISTORY/"late_01"/f"{method}_{round(10000*h)}"
        with gzip.open(folder/"exchange.json.gz") as f: old=json.load(f)
        counts={}
        for state in STATES:
            with np.load(folder/f"{state}.npz",allow_pickle=False) as a:
                ev=a["events"]
            window=ev[(ev[:,0]>round(2000/h)) & (ev[:,0]<=round(5000/h))]
            counts[state]=np.bincount(window[:,1],minlength=N)
        for pop,ids in groups.items():
            for metric,fn in (("firing_rate_hz",exact_rate),("active_fraction",exact_active)):
                exact={}
                for s in STATES:
                    c=int(counts[s][ids].sum()) if metric=="firing_rate_hz" else int(np.count_nonzero(counts[s][ids]))
                    exact[s]=fn(c,len(ids))
                ex=contrasts(tuple(exact[s] for s in STATES))
                row=old["decompositions"][pop][metric]["all"]
                for key,val in zip(CONTRASTS,ex):
                    oldv=old_scalar(row[key]); newv=val
                    if oldv is None or oldv!=newv:
                        mismatches.append(dict(solver=method,dt_ms=h,population=pop,metric=metric,scope="all",contrast=key,
                            old=None if oldv is None else float(oldv),exact=float(newv),old_sign=None if oldv is None else (oldv>0)-(oldv<0),
                            exact_sign=(newv>0)-(newv<0),old_zero=oldv==0 if oldv is not None else None,exact_zero=newv==0,
                            numerator=str(newv.numerator),denominator=str(newv.denominator)))
                records.append(dict(solver=method,dt_ms=h,population=pop,metric=metric,scope="all",
                    n=len(ids),gid_sha256=gid_digest(ids),**{s:float(exact[s]) for s in STATES},
                    **{k:float(v) for k,v in zip(CONTRASTS,ex)}))
    meta=context(__file__)
    meta.update(archive_hash=PINS,simulations=0,window_ms=[2000,5000], duration_ms=DURATION_MS,
        metrics=["firing_rate_hz","active_fraction"],records=len(records), mismatches=len(mismatches),
        event_level_exact=True)
    save(out/"receipt.json",meta)
    fields=["solver","dt_ms","population","metric","scope","contrast","old","exact","old_sign","exact_sign","old_zero","exact_zero","numerator","denominator"]
    with (out/"mismatches.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(mismatches)
    with (out/"records.csv").open("x",newline="") as f:
        fields2=list(records[0]); w=csv.DictWriter(f,fieldnames=fields2); w.writeheader(); w.writerows(records)
    index(out)
    print(json.dumps({"records":len(records),"mismatches":len(mismatches),"affected":mismatches},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--output",type=Path,required=True); main(fresh(p.parse_args().output))
