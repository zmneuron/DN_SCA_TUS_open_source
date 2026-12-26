"""Recount archived event pairs without importing the model, endpoints, or original analysis."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction
from hashlib import sha256
from math import fsum, sqrt, isnan, isfinite
import json
from pathlib import Path

import numpy as np

METRICS=("spike_count","firing_rate_hz","active_fraction","isi_cv","cv2",
         "long_pause_fraction","long_pause_time_fraction")
ORDER=("DD","UD","DU","UU")
CONDITIONS=("H_sham","D_sham","H_TUS","D_TUS")
TOL=1e-10


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def find_endpoints(train, first, last, dt):
    inside=[t for t in train if first<t<=last]
    count=len(inside)
    out=[count,count*1000/((last-first)*dt),float(count>0)]
    isi=[r-l for l,r in zip(inside,inside[1:])]
    if any(x<=0 for x in isi):
        raise ValueError("duplicate or unordered cell event")
    missing=float("nan")
    if len(isi)>1:
        mean=fsum(isi)/len(isi)
        ss=fsum((gap-mean)**2 for gap in isi)
        out.extend([sqrt(ss/(len(isi)-1))/mean,
                    fsum(2*abs(r-l)/(r+l) for l,r in zip(isi,isi[1:]))/(len(isi)-1)])
    else:
        out.extend([missing,missing])
    h = Fraction(str(dt))
    if isi and (last-first-1)*h>100:
        long=[gap for gap in isi if gap*h>100]
        out.extend([len(long)/len(isi),sum(long)/sum(isi)])
    else:
        out.extend([missing,missing])
    return out


def average(v,metric):
    f=[x for x in v if isfinite(x)]
    return ((fsum(f) if metric=="spike_count" else fsum(f)/len(f)) if f else None,len(f))


def effects(dd,ud,du,uu):
    def difference(a,b):
        return a-b if a is not None and b is not None else None
    inp=difference(ud,dd)
    intrinsic=difference(du,dd)
    total=difference(uu,dd)
    return dict(delta_input=inp,delta_intrinsic=intrinsic,delta_total=total,
                interaction=difference(difference(uu,du),inp))


class Check:
    def __init__(self):
        self.n=0
        self.failures=[]
        self.largest_error=0.
        self.raw_cell_values=0
        self.groups=0

    def assert_equal(self,a,b,where):
        self.n+=1
        if a==b:
            return
        if type(a) is float and type(b) is float and isfinite(a) and isfinite(b):
            err=abs(a-b)
            self.largest_error=max(err,self.largest_error)
            if err<=TOL:
                return
        self.failures.append([where,str(a),str(b)])

    def verify(self,summary,archive,groups,prefix):
        states=CONDITIONS if summary["fixture"]=="primary" else ORDER
        self.assert_equal(set(summary["states"]),set(states),prefix)
        n=groups["total"][1]
        dt=summary["dt_ms"]
        last=round(summary["duration_ms"]/dt)
        trains={s:[[] for _ in range(n)] for s in states}
        for s in states:
            events=archive[s]
            receipt=summary["states"][s]
            self.assert_equal(receipt["n_spikes"],len(events),[prefix,s,"length"])
            self.assert_equal(receipt["spike_sha256"],sha256(events.astype("<i4").tobytes()).hexdigest(),
                              [prefix,s,"sha"])
            previous=(0,-1)
            for t,g in events.tolist():
                if not (1<=t<=last and 0<=g<n and (t,g)>previous):
                    raise ValueError(f"invalid event {prefix} {s} {t} {g}")
                trains[s][g].append(t)
                previous=(t,g)
        for start,window in summary["windows"].items():
            first=round(int(start)/dt)
            by_cell={s:np.asarray([find_endpoints(row,first,last,dt) for row in ts]) for s,ts in trains.items()}
            for s in states:
                for i,metric in enumerate(METRICS):
                    v=by_cell[s][:,i]
                    observed=archive[f"{s}_{start}_{metric}"]
                    self.raw_cell_values+=n
                    if observed.shape!=v.shape or not np.array_equal(np.isnan(v),np.isnan(observed)):
                        self.failures.append([[prefix,s,start,metric],"array shape or missingness mismatch"])
                        continue
                    good=np.isfinite(v)
                    err=float(np.max(np.abs(observed[good]-v[good]),initial=0))
                    self.assert_equal(err,0.,[prefix,s,start,metric,"cell"])
            for pop,(lo,hi) in groups.items():
                self.groups+=1
                for i,metric in enumerate(METRICS):
                    vals={s:by_cell[s][lo:hi,i].tolist() for s in states}
                    base=[prefix,start,pop,metric]
                    full={s:average(v,metric) for s,v in vals.items()}
                    for s,(value,count) in full.items():
                        ref=window["population"][s][pop]
                        self.assert_equal(ref[metric],value,base+[s,"available"])
                        self.assert_equal(ref["n_"+metric],count,base+[s,"denominator"])
                        self.assert_equal(ref["n_cells"],hi-lo,base+[s,"roster"])
                    if states!=ORDER:
                        continue
                    matched=[j for j in range(hi-lo) if all(isfinite(vals[s][j]) for s in states)]
                    subset={s:average([v[j] for j in matched],metric) for s,v in vals.items()}
                    for tag,group in (("all",full),("common",subset)):
                        ref=window["contrasts"][pop][metric][tag]
                        if tag=="common":
                            checksum=sha256(np.asarray([j+lo for j in matched],dtype="<i4").tobytes()).hexdigest()
                            self.assert_equal(ref["gid_sha256"],checksum,base+["matched"])
                        for s,(value,count) in group.items():
                            den=ref["n"][s] if tag=="all" else ref["n"]
                            self.assert_equal(den,count,base+[s,tag,"n"])
                            self.assert_equal(ref["readouts"][s],value,base+[s,tag,"value"])
                        for k,e in effects(*(group[s][0] for s in states)).items():
                            self.assert_equal(ref[k],e,base+[tag,k])


def audit(folder):
    hashes=json.loads((folder/"sha256.json").read_text())
    checks=Check()
    for path,expected in hashes.items():
        checks.assert_equal(digest(folder/path),expected["sha256"],path)
    protocol=json.loads((folder/"protocol.json").read_text())
    groups=protocol["roster_half_open"]
    flat=[i for a,b in groups.values() for i in range(a,b)]
    checks.assert_equal(sorted(flat),list(range(2576)),"all units")
    groups["total"]=(0,2576)
    cases=sorted(folder.glob("*_T*.npz"))
    checks.assert_equal(len(cases),21,"expected case count")
    seen=set()
    for case in cases:
        data=json.loads(case.with_suffix(".json").read_text())
        seen.add((data["fixture"],data["seed"],data["dt_ms"],data["duration_ms"]))
        with np.load(case,allow_pickle=False) as archive:
            checks.verify(data,archive,groups,case.stem)
    grid={(20261219,.1),(20261219,.05),(20261219,.025),*((s,.1) for s in range(20261220,20261224))}
    wanted={(key,seed,dt,500) for seed,dt in grid for key in ("primary","pc")}
    wanted.update((key,20261219,.1,d) for d in (20,500) for key in ("pc","mf","null","composite"))
    checks.assert_equal(seen,wanted,"registered grid")
    return dict(schema="independent-population-check/1",evidence_label="engineering",
                source_index_sha256=digest(folder/"sha256.json"),checker_sha256=digest(Path(__file__)),
                n_comparisons=checks.n,cell_values=checks.raw_cell_values,group_windows=checks.groups,
                largest_difference=checks.largest_error,failures=checks.failures,passed=not checks.failures,
                biological_validation=False,tolerance=TOL)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result=audit(args.input)
    with args.output.open("x") as h:
        json.dump(result,h,indent=2,allow_nan=False)
        h.write("\n")
    print({k:v for k,v in result.items() if k!="failures"})
    print(result["failures"][:2])
    raise SystemExit(int(not result["passed"]))
