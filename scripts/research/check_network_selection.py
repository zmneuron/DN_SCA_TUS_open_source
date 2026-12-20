"""Post-hoc decomposition of the frozen support contrast. Uses no simulation code."""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from statistics import median, stdev

import numpy as np

from scripts.research.network_artifacts import context, RESEARCH, fresh, index, npz, save
from scripts.research import network_spike_support as util, network_rescore as audit
from scripts.research.network_spike_support import STATES, CONTRASTS, require, write_table

BASE = RESEARCH / "cycle_10"
GRID = [(m,h) for m in ("euler","exponential_midpoint") for h in (.1,.05,.025)]
PLAN = BASE / "selection_protocol.md"
INPUT = BASE / "late_01"
PRIOR = BASE / "late_check_02"
DIGEST = "8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3"
REFERENCE = "ba398a7fd11557825c92c3c32217efd0908c0cac1a56fa68dad02b79b276aa35"
METRICS = ("isi_cv", "cv2")
EPS = 1.e-12


def read_train(path, h, first, stop):
    with np.load(path, allow_pickle=False) as raw:
        spikes = raw["events"]
    times = [[] for _ in range(stop-first)]
    pool = spikes[(spikes[:,1] >= first) & (spikes[:,1] < stop) & (spikes[:,0] > round(2000/h))]
    for tick, gid in pool.tolist():
        times[gid-first].append(tick)
    require(all(all(0 < a < b <= round(5000/h) for a,b in zip(t,t[1:])) for t in times), "tick order")
    return times


def windows(train, h):
    return len(train), sum(t <= round(2400/h) for t in train)


def estimates(t, side, width):
    if len(t) < width+1 or len(t) < 3:
        return math.nan, math.nan
    if side == "first":
        t = t[:width+1]
    elif side == "last":
        t = t[-width-1:]
    elif side != "entire" or width:
        raise ValueError("unknown gap subset")
    d = [b-a for a,b in zip(t,t[1:])]
    return (stdev(d)*len(d)/sum(d),
            math.fsum(2*abs(a-b)/(a+b) for a,b in zip(d,d[1:]))/(len(d)-1))


def sets(low, earlier):
    require(np.all(earlier <= low), "counts cannot decline in the longer interval")
    return dict(all_cells=low>=0, below3=low<3, ge3=low>=3, ge11=low>=11, ge31=low>=31,
                band3_10=(low>=3)&(low<11), band11_30=(low>=11)&(low<31),
                first400=earlier>=3, additional=(earlier<3)&(low>=3))


def describe(x):
    """Rows are cells, columns follow DD,UD,DU,UU. Express the leave-one-out range exactly."""
    n = len(x)
    if not n or not np.isfinite(x).all():
        return {k:None for k in (*STATES, *CONTRASTS, "negative", "zero", "positive", "median",
                                  "loo_min","loo_max","loo_crosses_or_touches_zero")}
    vals = [math.fsum(v)/n for v in x.T]
    effects = util.contrasts(vals)
    interaction = [math.fsum((dd, uu, -ud, -du)) for dd,ud,du,uu in x]
    s = math.fsum(interaction)
    util.compare_optional(s/n, effects[3])
    lo, hi = ((s-max(interaction))/(n-1), (s-min(interaction))/(n-1)) if n > 1 else (None,None)
    flip = None if n == 1 else (lo <= EPS if s/n > EPS else hi >= -EPS if s/n < -EPS else None)
    return {**dict(zip(STATES, vals)), **dict(zip(CONTRASTS, effects)),
            "negative":sum(v < -EPS for v in interaction), "zero":sum(abs(v)<=EPS for v in interaction),
            "positive":sum(v>EPS for v in interaction), "median":median(interaction),
            "loo_min":lo, "loo_max":hi, "loo_crosses_or_touches_zero":flip}


def validate_profiles(records, masks, ids):
    errors = []
    with (PRIOR/"lat_windows.csv").open() as f:
        for row in csv.DictReader(f):
            if row["roster"] not in ("window","fixed_start_length"):
                continue
            when = (int(row["start_ms"]), int(row["stop_ms"]))
            if when not in ((2000,5000), (2000,2400)):
                continue
            threshold = int(row["min_spikes"])
            if row["roster"] == "fixed_start_length" and threshold != 3:
                continue
            if when[1] == 2400 and threshold != 3:
                continue
            if when[1] == 2400 or row["roster"]=="fixed_start_length":
                key = "first400"
            else:
                key = "ge"+str(threshold) if threshold else "all_cells"
            entry = records[row["solver"], float(row["dt_ms"]), key, row["metric"], when[1]]
            require(int(row["n_common"]) == entry["n"] and
                    row["gid_sha256"] == util.gid_digest(ids[masks[key]]), "GID list")
            for field in (*STATES,*CONTRASTS):
                errors.append(util.compare_optional(entry[field], float(row[field]) if row[field] else None))
    require(len(errors)==(7+2+2+2)*6*8, "missing frozen comparison")
    return errors


def contributions(masks, records):
    output = []
    errors = []
    for target, children in [("ge3", ("band3_10", "band11_30", "ge31")),
                             ("ge11", ("band11_30", "ge31")),
                             ("ge3", ("first400", "additional")),
                             ("all_cells", ("below3", "band3_10", "band11_30", "ge31"))]:
        require(np.array_equal(sum(masks[k] for k in children), masks[target].astype(int)), "partition")
        for method,h in GRID:
            for metric in ("firing_rate_hz",) if target == "all_cells" else (*METRICS,"firing_rate_hz"):
                ref = records[method,h,target,metric,5000]
                totals = {k:[] for k in (*STATES, *CONTRASTS)}
                for band in children:
                    r = records[method,h,band,metric,5000]
                    row = dict(solver=method, dt_ms=h, metric=metric, parent=target, child=band,
                               partition="+".join(children), n=r["n"], denominator=ref["n"])
                    for field in totals:
                        v = (r[field]*r["n"]/ref["n"]) if r["n"] else 0.
                        totals[field].append(v)
                        row[field+"_weighted"] = v
                    output.append(row)
                for key, parts in totals.items():
                    errors.append(util.compare_optional(math.fsum(parts), ref[key]))
    return output, errors


def run(folder):
    nraw = audit.verify_inputs(INPUT, DIGEST)
    nprior = audit.verify_inputs(PRIOR, REFERENCE)
    ids = audit.read_graph()[1]["Lat_E_L"]
    trains = {}
    numbers = np.empty((len(GRID),4,len(ids),2),dtype=np.int32)
    for row,(m,h) in enumerate(GRID):
        location = INPUT/f"{m}_{round(h*10000)}"
        for col,s in enumerate(STATES):
            t = read_train(location/f"{s}.npz", h, int(ids[0]), int(ids[-1])+1)
            trains[m,h,s] = t
            numbers[row,col] = [windows(seq,h) for seq in t]
    low, earlier = numbers.min(axis=(0,1)).T
    masks = sets(low, earlier)
    roster = [dict(gid=int(g), min_spikes=int(low[i]), min_first400=int(earlier[i]),
                   **{k:bool(x[i]) for k,x in masks.items()}) for i,g in enumerate(ids)]
    write_table(folder/"roster.csv", roster)
    raw_values = np.empty((len(GRID),len(ids),4,3))
    rows, records, sign_flips = [], {}, []
    for row,(m,h) in enumerate(GRID):
        main = [trains[m,h,s] for s in STATES]
        for end,side,width in [(5000,"entire",0), (2400,"entire",0),
                               *((5000, side, size) for side in ("first","last") for size in (2,10,30))]:
            source = main if end==5000 else [[[t for t in seq if t<=round(2400/h)] for seq in state]
                                             for state in main]
            values = np.array([[estimates(tr,side,width) for tr in state] for state in source]).transpose(1,0,2)
            observed = {metric:values[:,:,k] for k,metric in enumerate(METRICS)}
            if not width:
                observed["firing_rate_hz"] = numbers[row,:,:,0 if end==5000 else 1].T * (1000/(end-2000))
                if end==5000:
                    raw_values[row] = np.stack(list(observed.values()),axis=-1)
            for label, mask in masks.items():
                if end==2400 and label!="first400":
                    continue
                for metric, v in observed.items():
                    usable = np.isfinite(v).all(axis=1)
                    result = describe(v[mask])
                    item = dict(solver=m,dt_ms=h,stop_ms=end,subset=label,n=int(mask.sum()),
                                n_finite=int((mask&usable).sum()),metric=metric,side=side,gaps=width or None,**result)
                    rows.append(item)
                    if not width:
                        records[m,h,label,metric,end] = item
                    elif result["interaction"] is not None:
                        ref = records[m,h,label,metric,end]["interaction"]
                        require(ref is not None, "incomplete reference")
                        changed = min(ref,result["interaction"]) < -EPS and max(ref,result["interaction"]) > EPS
                        sign_flips.append(dict(solver=m,dt_ms=h,metric=metric,subset=label,
                                side=side,gaps=width,n=int(mask.sum()),original=ref,
                                revised=result["interaction"],opposite=changed))
    errors = validate_profiles(records,masks,ids)
    parts, err = contributions(masks,records)
    write_table(folder/"summary.csv", rows)
    write_table(folder/"contributions.csv", parts)
    write_table(folder/"gap_comparisons.csv", sign_flips)
    npz(folder/"cells.npz", gid=ids, states=np.array(STATES), method=np.array([g[0] for g in GRID]),
        dt_ms=np.array([g[1] for g in GRID]), spike_counts=numbers, stop_ms=np.array([5000,2400]),
        metrics=np.array([*METRICS,"firing_rate_hz"]), per_cell=raw_values)
    summary = {k:int(mask.sum()) for k,mask in masks.items()}
    save(folder/"receipt.json", dict(context(__file__,audit.__file__,util.__file__,PLAN,
                  INPUT/"sha256.json",PRIOR/"sha256.json"), mode="post_hoc_selection_diagnostic",
                  source_hashes=[DIGEST,REFERENCE], input_files=nraw+nprior, simulations_executed=0,
                  groups=summary, checked_references=len(errors), checked_contributions=len(err),
                  maximum_scaled_error=max(errors+err), complete=True, interpretation="output-selected GIDs",
                  cell_metrics_layout="setting, GID, state, metric; count layout setting, state, GID, stop",
                  incomplete_groups_not_pooled=True, inference=False, independent_validation=False))
    index(folder)
    print(summary, "checks",len(err)+len(errors), "max error",max(errors+err))
    for label in ("band3_10","band11_30","ge31","ge3","ge11","first400","additional"):
        x = [records[m,h,label,"isi_cv",5000] for m,h in GRID]
        print(label, summary[label], min(r["interaction"] for r in x), max(r["interaction"] for r in x),
              sum(r["loo_crosses_or_touches_zero"] for r in x))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(fresh(parser.parse_args().output))
