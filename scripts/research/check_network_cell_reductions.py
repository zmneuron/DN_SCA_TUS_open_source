"""Replay frozen sham event arrays and moments without simulating or unsealing outcomes."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from fractions import Fraction as Q
import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import cell_endpoints, decompose_cells, interval_support, summarize_cells
from dn_sca_tus.full_network.ports import port_endpoints
from dn_sca_tus.full_network.refinement import matched_refinement
from dn_sca_tus.full_network.source_ports import source_endpoints
from scripts.research import network_rescore as audit, check_network_late as late
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save, hash_file
from scripts.research.network_spike_support import STATES, CONTRASTS, require, gid_digest, write_table

HISTORY = RESEARCH/"cycle_10"
PLAN = RESEARCH/"cycle_14/archive_protocol.md"
PINS = {
    "late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
    "late_check_02":"ba398a7fd11557825c92c3c32217efd0908c0cac1a56fa68dad02b79b276aa35",
    "interface_02":"97937251c64f0eabacaa48e0294be7ca82973473098d05371854e0518858f433",
}
POINTS = ("positive_bins","sum_peaks_nS","area_nS_ms","positive_bin_rate_hz",
          "mean_peak_per_positive_bin_nS","interval_mean_ms","interval_cv","clamp_proxy_pC")
AXES = ("ex","in","slow","latin")
MS = (2000,5000)
N = 2576
NULL = math.nan


def write_gzip(path, rows):
    with path.open("xb") as raw, gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as z:
        with io.TextIOWrapper(z,encoding="utf8",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def port_reference(h, groups, merged, by_source, raw, physical):
    """Independent formulas from integer moments, including cells with no positive bin."""
    dt = Q(str(h))
    start,end = (int(Q(k)/dt) for k in MS)
    span = MS[1]-MS[0]
    membrane = np.setdiff1d(groups["total"],np.r_[groups["Ia"],groups["Skin"]])
    vl = groups["VL_R"]
    support = (membrane,membrane,groups["Lat_E_L"],vl)
    refs = {}
    for p,nm in enumerate(("","graph_","injected_","surrogate_")):
        block = merged if p==0 else by_source[p-1]
        for j,(port,rev) in enumerate(zip(AXES,(0,-80,0))):
            if p==3 and j:
                require(not np.any(block[:,j]),"unexpected surrogate")
                continue
            use = vl if p==3 else support[j]
            absent = np.setdiff1d(groups["total"],use)
            require(not np.any(block[absent,j]),"unsupported membrane or receptor")
            values = np.full((8,N),np.nan)
            for i in use.tolist():
                c,peak,area,t,s,q,mx = block[i,j].tolist()
                require(all(v.is_integer() for v in (c,t,s,q)),"fractional moment")
                c,t,s,q = map(int,(c,t,s,q))
                k = c-1
                require(0<=c<=end-start and (c>0)==(peak>0)==(mx>0),"port support")
                if c:
                    require(start<=t-s<=t<end and mx<=peak<=c*mx*(1+1.e-10),"port coordinate")
                else:
                    require(t==s==q==0,"history with positive clock")
                    physical["positive_tail_without_bins"] += int(area>0)
                if k>=1:
                    v,r = divmod(s,k)
                    require(v>0 and (s+q)%2==0 and
                            k*v*v+(2*v+1)*r<=q<=(s-k+1)**2+k-1,"integer moments")
                    physical["max_product"] = max(physical["max_product"],k*q,s*s)
                    physical["max_sum_squares"] = max(physical["max_sum_squares"],q)
                    physical["over_53"] += int(max(k*q,s*s)>2**53)
                else:
                    require(s==q==0,"gaps without two events")
                values[:,i] = (c,peak,area,float(Q(1000*c,span)),peak/c if c else NULL,
                               float(dt*s/k) if k>=1 else NULL,
                               math.sqrt(float(Q(k*(k*q-s*s),(k-1)*s*s))) if k>=2 else NULL,
                               area*((-60-rev)/1000))
            for label,v in zip(POINTS if p==0 else POINTS[:-1],values):
                refs[nm+port+"_"+label] = v
    for x,(name,suffix) in enumerate((("graph","contacts"),("injected","calls"))):
        for j,port in enumerate(AXES):
            v = raw[x,:,j,0]
            require(not np.any(v%1) and not np.any(raw[x,np.setdiff1d(groups["total"],support[j]),j]),
                    "invalid raw contacts")
            counts = np.full(N,np.nan)
            counts[support[j]] = v[support[j]]
            refs[f"{name}_{port}_{suffix}"] = counts
    require(len(refs)==81,"source metric count")
    return refs


def compare_vectors(state, cells, reference, table):
    require(len(cells)==88 and set(cells)==set(reference),"cell axes")
    for key,vals in cells.items():
        y = reference[key]
        mask = np.isfinite(vals)
        require(not np.any(np.isinf(vals)) and np.array_equal(mask,np.isfinite(y)),"missingness "+key)
        a,b = vals[mask],y[mask]
        require(np.array_equal(np.sign(a),np.sign(b)),"per-cell sign "+key)
        error = np.abs(a-b)
        scaled = error/np.maximum(1.,np.abs(b))
        counts = key=="spike_count" or key.endswith(("_contacts","_calls","_positive_bins"))
        require(np.max(scaled,initial=0.) <= (0 if counts else 1.e-10), "cell drift "+key)
        table.append(dict(**state,metric=key,defined=len(a),missing=N-len(a),zeros=int((a==0).sum()),
                          bit_differences=int((a!=b).sum()),max_abs=float(np.max(error,initial=0.)),
                          max_scaled=float(np.max(scaled,initial=0.))))


def scalar(v):
    if v is None or v=="" or isinstance(v,float) and math.isnan(v):
        return None
    value = float(v)
    require(math.isfinite(value),"infinite aggregate")
    return value


def direction(v):
    return None if v is None else (v>0)-(v<0)


def exact_mean(values, is_count):
    if not len(values):
        return None
    # Count repeated float values, then add exact rational multiples.
    items = Counter(values.tolist())
    total = sum(Q(x)*m for x,m in items.items() if x)
    return Q(total,1 if is_count else len(values))


def exact_results(states):
    terms = tuple(states[k] for k in STATES)
    ref = {k:None if q is None else float(q) for k,q in states.items()}
    for k,form in zip(CONTRASTS,((-1,1,0,0),(-1,0,1,0),(-1,0,0,1),(1,-1,-1,1))):
        use = [(v,i) for v,i in zip(terms,form) if i]
        ref[k] = None if any(v is None for v,i in use) else float(sum(i*v for v,i in use))
    return ref


def field(row, key):
    block = row["readouts"] if key in STATES and "readouts" in row else row
    return scalar(block[key])


def compare_row(new,old,source,meta,book,drift,expected=None):
    counts = book.setdefault(source,Counter())
    counts["rows"]+=1
    record = dict(source=source,**meta)
    for key in (*STATES,*CONTRASTS):
        a = field(new,key)
        b = field(old,key)
        if expected is not None:
            require(a==expected[key], f"rounded value {key} {source} {meta} {a} {expected[key]}")
        missing = (a is None)!=(b is None)
        counts["availability_changed"]+=int(missing)
        signed = direction(a)!=direction(b) and not missing
        if key in CONTRASTS:
            counts["contrast_finite"]+=int(a is not None)
            counts["contrast_exact_zero"]+=int(a==0)
            counts["contrast_sign_or_zero_changed"]+=int(signed)
        else:
            counts["state_sign_or_zero_changed"]+=int(signed)
        counts["different"]+=int(a!=b)
        gap = 0. if a is None or b is None else abs(a-b)
        scale = gap/max(1.,abs(b or 0.))
        counts["max_abs"] = max(counts["max_abs"],gap)
        counts["max_scaled"] = max(counts["max_scaled"],scale)
        if missing or signed or scale>1.e-10:
            drift.append(dict(**record,key=key,old=b,new=a,absolute=gap,scaled=scale,
                              availability=missing,direction=signed))
    result = {**record}
    for label,row in (("old",old),("new",new)):
        for k in (*STATES,*CONTRASTS):
            result[label+"_"+k] = field(row,k)
    return result


def check_effects(cells, previous, groups, meta, results, book, drift):
    current = decompose_cells(cells,groups)
    require(current.keys()==previous["decompositions"].keys(),"population axes")
    summaries = {s:summarize_cells(cells[s],groups) for s in STATES}
    for pop,series in current.items():
        ids = groups[pop]
        require(series.keys()==previous["decompositions"][pop].keys(),"endpoint axes")
        for metric,rows in series.items():
            vectors = {s:cells[s][metric] for s in STATES}
            selected = {s:ids[np.isfinite(v[ids])] for s,v in vectors.items()}
            common = np.asarray(sorted(set.intersection(*(set(v.tolist()) for v in selected.values()))),
                                dtype=np.int64)
            for scope in ("all","common"):
                a = rows[scope]
                b = previous["decompositions"][pop][metric][scope]
                use = selected if scope=="all" else dict.fromkeys(STATES,common)
                sizes = {s:len(use[s]) for s in STATES}
                n = sizes if scope=="all" else len(common)
                require(a["n"]==b["n"]==n,"roster size")
                if scope=="common":
                    require(a["gid_sha256"]==b["gid_sha256"]==gid_digest(common),"roster identity")
                exact = {s:exact_mean(v[use[s]],metric=="spike_count") for s,v in vectors.items()}
                ref = exact_results(exact)
                sub = dict(**meta,population=pop,metric=metric,sample=scope)
                row = compare_row(a,b,"decomposition",sub,book,drift,ref)
                if None in exact.values():
                    require(scalar(a["closure_error"]) is None,"undefined closure")
                else:
                    x,y,t,i = (Q(ref[k]) for k in CONTRASTS)
                    residual = t-x-y-i
                    require(2*abs(residual)<=sum(Q(math.ulp(ref[k])) for k in CONTRASTS)
                            and float(residual)==a["closure_error"],"closure")
                if scope=="all":
                    for s in STATES:
                        z = summaries[s][pop]
                        require(z["n_"+metric]==sizes[s] and scalar(z[metric])==ref[s],"current group")
                        if pop!="total":
                            y = previous["population_readouts"][s][pop]
                            require(y["n_"+metric]==sizes[s] and y[metric]==b["readouts"][s],"old group")
                    if pop=="total" and metric==previous["metric"]:
                        require(all(previous[k]==b[k] for k in (*CONTRASTS,"readouts")),"old headline")
                results.append(dict(**row,**{"n_"+s:v for s,v in sizes.items()},
                            n_common=len(common),gid_sha256=gid_digest(common),
                            old_closure=b["closure_error"],new_closure=scalar(a["closure_error"])))


def compare_grids(grid,groups,book,drift):
    with (HISTORY/"late_check_02/fixed.csv").open() as f:
        old = {(d["solver"],float(d["dt_ms"]),d["population"],d["metric"]):d for d in csv.DictReader(f)}
    previous = json.loads((HISTORY/"interface_02/joint.json").read_bytes())["populations"]
    rows,_ = matched_refinement(grid,groups)
    table = []
    for row in rows:
        if row["scope"]!="joint":
            continue
        m,h,p,k = (row[f] for f in ("solver","dt_ms","population","metric"))
        prior = old.pop((m,h,p,k))
        require(int(prior["n_common"])==row["n_common"] and
                prior["gid_sha256"]==row["gid_sha256"], "fixed roster")
        meta = dict(solver=m,dt_ms=h,population=p,metric=k,sample="fixed")
        known = [groups[p][i] for i in range(len(groups[p]))
                 if all(np.isfinite(c[k][groups[p][i]]) for t in grid.values() for c in t.values())]
        require(gid_digest(known)==row["gid_sha256"],"actual fixed GIDs")
        ref = exact_results({s:exact_mean(grid[m,h][s][k][known],k=="spike_count") for s in STATES})
        table.append(dict(**compare_row(row,prior,"fixed",meta,book,drift,ref),
                          n=row["n_common"],gid_sha256=row["gid_sha256"]))
    require(not old and len(table)==966, "incomplete fixed rows")
    joint = interval_support(grid,groups)["populations"]
    flags = []
    for p,levels in joint.items():
        for key,f in levels["screens"].items():
            for effect,indicators in f.items():
                for field,now in indicators.items():
                    before = previous[p]["screens"][key][effect][field]
                    flags.append(dict(population=p,metric=key,effect=effect,flag=field,
                                      old=before,new=now,changed=before!=now))
        ids = groups[p]
        minima = np.stack([[c["spike_count"][ids] for c in r.values()] for r in grid.values()])
        for k,block in levels["levels"].items():
            gids = ids[minima.min(axis=(0,1))>=int(k)]
            prior = previous[p]["levels"][k]
            for item in ("min_spikes","min_complete_isis","available_by_state","n_common","gid_sha256"):
                require(block[item]==prior[item],"support roster change")
            require(gid_digest(gids)==prior["gid_sha256"],"actual joint GIDs")
            for newrow,oldrow in zip(block["settings"],prior["settings"],strict=True):
                m,h = newrow["solver"],newrow["dt_ms"]
                require((m,h)==(oldrow["solver"],oldrow["dt_ms"]),"setting order")
                for key in ("isi_cv","cv2"):
                    meta = dict(solver=m,dt_ms=h,population=p,metric=key,sample="min_"+k)
                    ref = exact_results({s:exact_mean(grid[m,h][s][key][gids],False) for s in STATES})
                    table.append(dict(**compare_row(newrow[key],oldrow[key],"joint",meta,book,drift,ref),
                                      n=len(gids),gid_sha256=gid_digest(gids)))
    require(len(table)==966+828 and len(flags)==736,"incomplete sensitivity matches")
    return table,flags


def run(out):
    pins = {k:audit.verify_inputs(HISTORY/k,v) for k,v in PINS.items()}
    archive = HISTORY/"late_01"
    plan = json.loads((archive/"plan.json").read_bytes())
    require(plan["git_base"]=="896efb6946f48ed71f3a3cead32fa79c6b9b6e7d","older solve")
    graph,groups,_,_,_ = audit.read_graph()
    base = context(__file__,PLAN,late.__file__,audit.__file__,Path(__file__).with_name("network_spike_support.py"))
    save(out/"plan.json",dict(**base,archive_base=plan["git_base"],archive_hashes=PINS,
                             checked_files=pins,simulations=0,source="historical_sham_hypotheses"))
    grid,signature,book = {},{},{}
    ranges,rows,per_cell,drift,subwindows = [],[],[],[],[]
    for method,h in late.GRID:
        meta = dict(solver=method,dt_ms=h)
        folder = archive/f"{method}_{round(10000*h)}"
        with gzip.open(folder/"exchange.json.gz") as f:
            old = json.load(f)
        require(old["analysis_window_ms"]==list(MS) and old["input_comparison"]["both_sham"]
                and not old["biological_validation"] and not old["animal_count"],"incorrect exchange")
        cells,grid[method,h] = {},{}
        for s in STATES:
            r = old["state_receipts"][s]
            late.check_axes(s,r,signature)
            with np.load(folder/f"{s}.npz",allow_pickle=False) as arrays:
                events,stats,delivered,arrivals = (arrays[k] for k in ("events","stats","delivered","arrivals"))
            audit.verify_run(r,events,groups,graph,h,*MS,method,late.SEED)
            audit.check_ports(r,stats,delivered,arrivals,h,*MS)
            require(r["graph"]["structure_seed"]==20261219 and old["terminal_dose"][s]==r["terminal_window"],
                    "graph or terminal record")
            raw = dict(n_cells=N, spike_times=events[:,0]*h, spike_ids=events[:,1],
                       receipt=r,duration_ms=5000.,spike_count=len(events),
                       population_gids={k:v for k,v in groups.items() if k!="total"})
            spike = cell_endpoints(raw,*MS)
            if (method,h)==("euler",.1) and s in ("DD","DU"):
                for b in (2100.1,2100.2):
                    ids = groups[late.LAT]
                    hit = cell_endpoints(raw,2000.,b)
                    ref = audit.complete_scores(events,h,2000.,b)
                    n = int(np.count_nonzero(hit["spike_count"][ids]>=2))
                    exposed = int(np.count_nonzero(np.isfinite(hit["long_pause_fraction"][ids])))
                    for k in audit.SPIKES[-2:]:
                        require(np.array_equal(hit[k],ref[k],equal_nan=True),"short window")
                    if b==2100.1:
                        require(n=={"DD":92,"DU":113}[s] and not exposed,"short window coverage")
                    else:
                        require(exposed==n,"first eligible window")
                    subwindows.append(dict(**meta,state=s,population=late.LAT,start_ms=2000.,stop_ms=b,
                                           two_spikes=n,pause_estimable=exposed))
            grid[method,h][s] = spike
            span = MS[1]-MS[0]
            src = dict(delivered=delivered,arrivals=arrivals)
            current = {**spike, **port_endpoints(stats,groups,h,span), **source_endpoints(src,groups,h,span)}
            independent = audit.complete_scores(events,h,*MS)
            independent.pop("third_tick")
            physical = Counter()
            independent.update(port_reference(h,groups,stats,delivered,arrivals,physical))
            compare_vectors(dict(**meta,state=s),current,independent,per_cell)
            ranges.append(dict(**meta,state=s,seed=r["seed"],events=len(events),event_sha256=r["spike_sha256"],
                               graph_sha256=graph,**physical))
            cells[s] = current
        check_effects(cells,old,groups,meta,rows,book,drift)
        print(method,h,len(rows),"signed rows",len(drift),"exceptions",flush=True)
    require(len(set(signature.values()))==4 and len(rows)==24288 and len(per_cell)==24*88,"all cases")
    table,flags = compare_grids(grid,groups,book,drift)
    outputs = {"inputs":ranges,"windows":subwindows,"cells":per_cell,"direction_flags":flags}
    for name,content in outputs.items():
        write_table(out/(name+".csv"),content)
    write_gzip(out/"decomposition.csv.gz",rows)
    write_gzip(out/"sensitivity.csv.gz",table)
    save(out/"exceptions.json",drift)
    changed = sum(row["changed"] for row in flags)
    result = dict(**base,archive=plan["git_base"],hashes=PINS,seed=late.SEED,window=list(MS),
                  recorded_trajectories=len(ranges),simulations=0,fields=88,populations_including_total=len(groups),
                  cell_positions=len(per_cell)*N,missing=sum(r["missing"] for r in per_cell),
                  max_scaled_error=max(r["max_scaled"] for r in per_cell),
                  max_abs_error=max(r["max_abs"] for r in per_cell),
                  different=sum(r["bit_differences"] for r in per_cell),
                  max_variance_product=max(r["max_product"] for r in ranges),
                  over_53=sum(r["over_53"] for r in ranges),rows=book,flags=len(flags),
                  flags_changed=changed,exceptions=len(drift),pass_represented_values=not drift and not changed,
                  verified_exact_continuous_physiology=False, event_direction_certified=False,
                  exact_aggregation_input="post-estimation floating cell values, before population averaging")
    save(out/"receipt.json",result)
    index(out)
    print(json.dumps({k:v for k,v in result.items() if k not in base},indent=2))
    require(not drift and not changed,"affected legacy results require adjudication")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    run(fresh(parser.parse_args().output))
