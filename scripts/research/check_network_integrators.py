"""Re-score the two frozen solver archives, without importing or running a neural solver."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

import numpy as np

from dn_sca_tus.full_network.refinement import matched_refinement
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, index, hash_file, save

BASE = RESEARCH / "cycle_07"
ARCHIVE = BASE / "solver_peer_cache.zip"
META = ARCHIVE.with_suffix(".json")
SEED = 20261219
GRIDS = (.1, .05, .025, .0125)
STATES = ("DD","UD","DU","UU")
METRICS = ("spike_count","firing_rate_hz","active_fraction","isi_cv","cv2",
           "long_pause_fraction","long_pause_time_fraction")
MID = "exponential_midpoint"
PC = "purkinje_to_dn_excitatory_glutamatergic"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def output_csv(path, rows):
    with path.open("x", newline="") as fp:
        w=csv.DictWriter(fp, fieldnames=rows[0].keys(),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def digest(data):
    return sha256(data).hexdigest()


def compare(actual, target, source):
    if target is None:
        require(actual is None, source+" expected missing value")
        return 0.
    require(actual is not None and math.isfinite(actual), source+" missing/non-finite")
    discrepancy = abs(actual-target)/max(1.,abs(target))
    require(discrepancy<=1e-10, f"{source} discrepancy {actual} versus {target}")
    return discrepancy


def verify_files(new, z):
    expected = json.loads(META.read_bytes())
    require(hash_file(ARCHIVE)==expected["sha256"], "peer archive changed")
    require(len(z.namelist())==len(set(z.namelist()))==len(expected["members"]), "duplicate/missing cache")
    for f, info in expected["members"].items():
        require(digest(z.read(f))==info["sha256"], "peer cache changed "+f)
    entries = json.loads((new/"sha256.json").read_bytes())
    require(set(entries)=={p.name for p in new.iterdir() if p.name!="sha256.json"}, "solver archive contents")
    for f, info in entries.items():
        require(hash_file(new/f)==info["sha256"], "solver archive changed "+f)


def score(events, h, n):
    """Integer moments and strictly complete ISIs. Separate all cells, including zero counts."""
    trains=[[] for _ in range(n)]
    start=round(100/h)
    for t,i in events[events[:,0]>start].tolist():
        trains[i].append(t)
    result=np.full((len(METRICS),n),np.nan)
    for i,times in enumerate(trains):
        count=len(times)
        result[:3,i]=(count, count*2.5, int(count>0))
        gaps=[b-a for a,b in zip(times,times[1:])]
        k=len(gaps)
        if k:
            total=sum(gaps)
            pauses=[d for d in gaps if d>start]
            result[5:,i]=(len(pauses)/k,sum(pauses)/total)
        if k>1:
            result[3,i]=math.sqrt((k*sum(t*t for t in gaps)-total*total)/(k*(k-1)))*k/total
            result[4,i]=math.fsum(2*abs(b-a)/(a+b) for a,b in zip(gaps,gaps[1:]))/(k-1)
    cells = dict(zip(METRICS,result))
    cells["spike_count"] = np.asarray([len(train) for train in trains],dtype=np.int64)
    return cells


def projection(events, h, weights):
    """Sum independent analytical alpha tails in MP mode with tau=1 ms, delay=3 ms."""
    n=round(500/h)
    split=round(100/h)
    arrivals=events[:,0]+round(3./h)
    counts=weights[events[:,1]]
    valid=(arrivals<n)&(counts>0)
    at, amplitude=arrivals[valid],counts[valid]
    ages=np.arange(n+1)*h
    # Reverse sums avoid subtracting nearly equal full areas for tiny carryover tails.
    tail=np.r_[np.cumsum((ages*np.exp(1.-ages)*h)[::-1])[::-1],0.]
    def part(start,stop):
        keep=at<stop
        age0=np.maximum(1,start-at[keep]+1)
        age1=stop-at[keep]
        each=amplitude[keep]*(tail[age0]-tail[age1+1])
        peak=float(amplitude[keep & (at>=start)].sum())
        return dict(native_arrived_peak_sum_nS=peak,delivered_peak_sum_nS=peak,
                    delivered_alpha_area_nS_ms=math.fsum(each))
    return part(0,split),part(split,n),part(0,n)


def differences(vals):
    dd,ud,du,uu=[vals[s] for s in STATES]
    if any(v is None for v in vals.values()):
        return dict(delta_input=None,delta_intrinsic=None,delta_total=None,interaction=None)
    return dict(delta_input=ud-dd,delta_intrinsic=du-dd,delta_total=uu-dd,interaction=(uu-du)-(ud-dd))


def verify_summaries(data, record, groups):
    errs=[]
    for pop,ids in groups.items():
        for key in METRICS:
            vectors={s:data[s][key][ids] for s in STATES}
            common=np.all(np.isfinite(list(vectors.values())),axis=0)
            for label in ("common","all"):
                report=record["decompositions"][pop][key][label]
                estimates={}
                if label=="common":
                    require(digest(ids[common].astype("<i4").tobytes())==report["gid_sha256"],"common roster")
                for s,v in vectors.items():
                    used=v[common] if label=="common" else v[np.isfinite(v)]
                    expected=report["n"] if label=="common" else report["n"][s]
                    require(len(used)==expected, "cell denominator")
                    target=None
                    if len(used):
                        target=math.fsum(used)/(1 if key=="spike_count" else len(used))
                    estimates[s]=target
                    errs.append(compare(report["readouts"][s],target, f"{pop} {s} {key}"))
                for effect,v in differences(estimates).items():
                    errs.append(compare(report[effect], v, f"{pop} {key} {effect}"))
    return max(errs),len(errs)


def verify_case(ev, stats, r, solver, seed, h, state, topology):
    require(r["seed"]==seed and r["dt_ms"]==h and r["duration_ms"]==500 and r["exchange_ms"]==.5
            and r["mode"]=="MP" and not r["animal_count"] and r["biological_validation"] is False,
            "inconsistent identity, time or evidence")
    require(r["graph"]["topology_sha256"]==topology and r["graph"]["verified"], "topology mismatch")
    port=r["port_observation"]
    require(port["start_ms"]==100. and port["stop_ms"]==500. and
            digest(stats.astype("<f8").tobytes())==port["stats_sha256"],"port time or payload")
    require(r["tus_route"]=="sham" and r["condition"]=="D_sham" and r["waveform_drive"] is None
            and r["tus_active_blocks"]==0 and r["command_clock"]["sampling"]=="constant_zero"
            and r["command_clock"]["expanded_sha256"]==digest(bytes(29*8*round(500/h))),"unexpected input")
    require(r["overrides"]["pathways"]=={PC:(1.1 if state[0]=="D" else .9)}
            and r["overrides"]["intrinsic"]=={"Lat_E_L":{"bias_pA":185. if state[1]=="D" else 190.}}
            and r["overrides"]["profile_name"]==state and r["disease_status"]=="profiled_hypothesis",
            "unregistered four-state contrast")
    require(ev.dtype.kind in "iu" and ev.shape==(r["n_spikes"],2)
            and digest(ev.astype("<i4").tobytes())==r["spike_sha256"]
            and np.all((ev[:,0]>0)&(ev[:,0]<=round(500/h))&(ev[:,1]>=0)&(ev[:,1]<2576))
            and np.all(np.diff(ev[:,0].astype(np.int64)*2576+ev[:,1])>0),"event identity")
    if solver is not None:
        require(r["numerics"]["membrane_solver"]==solver and r["terminal_window_ms"]==[100,500]
                and r["command_clock"]["native_end_tick"]==round(500/h)
                and r["command_clock"]["native_events_verified"]==len(ev),"numerical provenance")


def run(new, folder):
    z=zipfile.ZipFile(ARCHIVE)
    verify_files(new,z)
    meta=json.loads(z.read("graph.json"))
    groups={p:np.asarray(g) for p,g in meta["groups"].items()}
    n=2576
    groups["total"]=np.arange(n)
    with np.load(io.BytesIO(z.read("graph.npz")),allow_pickle=False) as f:
        edges=f["edges"]
        require(np.all(f["params"][groups["VL_R"],7]==1.),"unexpected VL excitatory tau")
    topology=digest(edges[:,[0,1,2,4]].astype("<i4").tobytes())
    require(topology==json.loads((SOURCE/"manifest_v2.json").read_bytes())["default_graph_sha256"],"topology")
    line,=[p for p in meta["pathways"] if p["receptor"]=="LATIN"]
    require(line["peak_nS"]==1 and line["delay_ms"]==3 and not line["tau_rec_ms"],"hidden release")
    weights=np.bincount(edges[edges[:,2]==line["path_id"],0],minlength=n)
    require(weights.sum()==768 and np.count_nonzero(weights)==64,"Lat projection mask")
    screens, detail, windows, errors, anchor = [],[],[],[],{}
    for seed in range(SEED, SEED+3):
        signatures={}
        grid={}
        for h in (GRIDS if seed==SEED else GRIDS[:3]):
            methods=("legacy", MID, "euler") if seed==SEED and h==.1 else ("legacy", MID)
            for method in methods:
                old=method=="legacy"
                label=f"{seed}-{round(10000*h)}" if old else f"{method}_{seed}_{round(10000*h)}"
                record=json.loads(z.read(label+"-exchange.json") if old else (new/f"{label}.json").read_bytes())
                require(record["analysis_window_ms"]==[100,500],"exchange window")
                values={}
                for state in STATES:
                    r=record["state_receipts"][state]
                    if old:
                        require(r==json.loads(z.read(f"{label}-{state}.json")), "legacy state changed")
                        with np.load(io.BytesIO(z.read(f"{label}-{state}.npz")),allow_pickle=False) as f:
                            ev=np.column_stack((f["tick"],f["gid"]))
                            st=f["stats"]
                    else:
                        with np.load(new/f"{label}_{state}.npz",allow_pickle=False) as f:
                            ev,st=f["events"],f["stats"]
                    verify_case(ev,st,r,None if old else method,seed,h,state,topology)
                    for axis,key in ((state[0],"effective_synapses_sha256"),(state[1],"effective_cells_sha256")):
                        sig=r["graph"][key]
                        require(signatures.setdefault((axis,key),sig)==sig,"hidden parameter mismatch")
                    if seed==SEED and h==.1:
                        if old:
                            anchor[state]=r["spike_sha256"],r["port_observation"]["stats_sha256"]
                        if method=="euler":
                            require(anchor[state]==(r["spike_sha256"],r["port_observation"]["stats_sha256"]),
                                    "guarded Euler anchor differs from old events or ports")
                    early,window,full=projection(ev,h,weights)
                    diffs=[]
                    for key in full:
                        diffs.append(compare(early[key]+window[key],full[key],"additivity"))
                        diffs.append(compare(r["terminal_dose"][key],full[key],"full"))
                        if not old:
                            diffs.append(compare(r["terminal_window"][key],window[key],"window"))
                        diffs.append(compare(record["terminal_dose"][state][key],(full if old else window)[key],
                                             "exchange terminal"))
                    area="delivered_alpha_area_nS_ms"
                    require(window[area]<=0. or old or r["terminal_window"][area]>0., "lost history")
                    windows.append(dict(solver=method,seed=seed,dt_ms=h,state=state,
                        full_peak_nS=full["delivered_peak_sum_nS"],full_area_nS_ms=full[area],
                        observation_peak_nS=window["delivered_peak_sum_nS"],observation_area_nS_ms=window[area],
                        previous_area_nS_ms=early[area],new_window_counter=not old,max_scaled_error=max(diffs)))
                    values[state]=score(ev,h,n)
                err,numeric=verify_summaries(values,record,groups)
                errors.append(dict(solver=method,seed=seed,dt_ms=h,values_checked=numeric,max_scaled_error=err))
                if method!="euler":
                    grid["euler" if old else MID,h]=values
        rows,diag=matched_refinement(grid,groups)
        detail.extend(dict(seed=seed,**row) for row in rows)
        screens.extend(dict(seed=seed,**row) for row in diag)
        print(seed,"joint",[(x["contrast"],x["direction"]) for x in diag if x["population"]=="total"
                        and x["solver"]=="euler+"+MID and x["metric"]=="spike_count"],flush=True)
    z.close()
    output_csv(folder/"fixed_rosters.csv",detail)
    output_csv(folder/"screens.csv",screens)
    output_csv(folder/"terminal.csv",windows)
    output_csv(folder/"checks.csv",errors)
    save(folder/"receipt.json",dict(context(__file__,META,BASE/"protocol.md",new/"sha256.json"),
            legacy_commit="db8fef56206967fb6f21d28b80a44100e3791c32", analysis="offline_synthetic",
            grid_seed_count=3,old_states=40,midpoint_states=40,guarded_euler_window_references=4,
            independent_spike_values=sum(r["values_checked"] for r in errors),
            max_scaled_error=max(r["max_scaled_error"] for r in errors),
            max_scaled_projection_error=max(r["max_scaled_error"] for r in windows),
            common_rosters="Each seed separately. Within a solver and jointly over both solvers.",
            signed_contrast_convergence_certified=False,simulations_executed=0,
            arithmetic_checks=True,observations=len(detail),screens=len(screens)))
    index(folder)
    print(len(windows),"states checked",len(detail),"observations",len(screens),"direction checks")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    opts=parser.parse_args()
    run(opts.input,fresh(opts.output))
