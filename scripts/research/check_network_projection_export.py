"""Reconcile the runner's projection observer with independent frozen records."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import terminal
from scripts.research import (check_network_rate_arrivals as fixed, check_network_rate_limit as early,
                              network_rescore as archive, network_spike_support as tables)
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table, validate_events

HOME = RESEARCH/"cycle_11"
ARCHIVED = HOME/"arrival_01"
DIGEST = "6b26425a0d83b0accb710c68ab153c3d462cb14d64acfb765cc97834d876af7b"
FIELDS = {"right":"area_right_nS_ms", "peaks":"delivered_peak_nS", "exact_impulses":"area_exact_nS_ms"}


def examples():
    for tag,arm,key,r,path in fixed.trajectories():
        yield tag,key,r,path
    for mode in fixed.MODES:
        for h in fixed.DT:
            key = f"{mode}-{round(1000*h)}us"
            yield "cold",key,json.loads((early.RAW/(key+".json")).read_bytes()),early.RAW/(key+".npz")


def read_events(path,h,r):
    with np.load(path,allow_pickle=False) as v:
        if "events" in v:
            result = v["events"]
        else:
            k = np.rint(v["times"]/h)
            require(np.allclose(v["times"],k*h,atol=1e-13,rtol=0.),"off-grid archive")
            result = np.column_stack((k,v["gids" if "gids" in v else "ids"])).astype("<i4")
    validate_events(result,2576,round(r["duration_ms"]/h),r["spike_sha256"])
    return result


def compare(actual,want):
    err = abs(actual-want)/max(1.,abs(want))
    require(np.isfinite(err) and err<=1e-10, "observer differs from independent reference")
    return err


def measure(out):
    inputs = fixed.read_archives()+[archive.verify_inputs(ARCHIVED,DIGEST),
                                    archive.verify_inputs(early.RAW,early.RAW_HASH)]
    with (ARCHIVED/"areas.csv").open() as f:
        rows = {(r["case"],r["window"]):r for r in csv.DictReader(f) if r["as_recorded"]=="True"}
    require(len(rows)==86,"expected all recorded post-arrival windows")
    gid,groups,links,_,_ = archive.read_graph()
    targets = groups["VL_R"]
    fanout = tuple(np.bincount(links[:,0],minlength=2576).tolist())
    errors = []
    results = {}
    for tag,key,r,path in examples():
        mode,h = r["mode"],r["dt_ms"]
        a,b = (round(x/h) for x in r["terminal_window_ms"])
        require(gid==r["graph"]["topology_sha256"] and r["animal_count"]==0
                and not r["biological_validation"] and r["behavior"]["incomplete"]
                and r["behavior"]["valid_steps"]==0,"wrong graph or evidence")
        events = read_events(path,h,r)
        # Construct the small linear observer directly. No native initialization or simulation.
        plan = terminal.Projection(mode,h,round(3/h),1.,1.,60.,100.,len(targets),fanout,
                                   "frozen_projection_addresses_checked_via_archive")
        current = plan.evaluate(events,a,b,r["terminal_dose"],r["terminal_window"])
        require(key not in results,"duplicate case")
        results[key] = current
        for name,slot in (("terminal_window","window"),("terminal_dose","full")):
            data = current[slot]
            checkpoints = {}
            native = r[name]
            for p,field in (("arrived_peak_nS","native_arrived_peak_sum_nS"),
                            ("delivered_peak_nS","delivered_peak_sum_nS"),
                            ("area_right_nS_ms","delivered_alpha_area_nS_ms")):
                checkpoints["native_"+p] = compare(data[p],native[field])
            if tag=="cold":
                q = early.decompose(early.DRIVES[mode],h,a*h if slot=="window" else 0.)
                checkpoints["exact"] = compare(data["area_exact_nS_ms"],q["integrated_sampled_mass"])
                require(data["arrived_contacts"]==0 and data["initial_fraction"]==
                        (None if mode=="MP" else 1.),"wrong source for pre-arrival reference")
                for origin in ("before","within"):
                    require(not any(data["origins"][origin].values()),"premature graph delivery")
            else:
                ref = rows[key,name]
                require(ref["mode"]==mode and int(ref["at_end_nS"])==current["pending_at_stop"] and
                        int(ref["pending_nS"])==current["pending_contacts"] and
                        int(ref["at_start_nS"])==data["contacts_at_start"] and
                        int(ref["arrived_nS"])==data["arrived_contacts"], "pending or delivered contact count")
                for k,field in FIELDS.items():
                    checkpoints[k] = compare(data[field],float(ref[k]))
                    for origin in fixed.ORIGINS:
                        label = k+"_"+origin
                        checkpoints[label] = compare(data["origins"][origin][field],float(ref[label]))
            errors.append(dict(case=key,slot=slot,mode=mode,dt_ms=h,n_checks=len(checkpoints),
                               max_scaled_error=max(checkpoints.values()),**{k:data[k] for k in
                               ("area_exact_nS_ms","area_right_nS_ms","initial_fraction")}))
    require(len(results)==52 and len(errors)==104,"partial audit")
    write_table(out/"checks.csv",errors)
    save(out/"offline_projection.json",results)
    summary = dict(context(__file__,fixed.__file__,early.__file__,archive.__file__,tables.__file__,
                   HOME/"terminal_protocol.md",ARCHIVED/"sha256.json",early.RAW/"sha256.json",
                   fixed.SHORT/"sha256.json",fixed.LONG/"sha256.json",fixed.PEER/"SHA256SUMS"),
        archived_files=inputs,cases=len(results),periods=len(errors),simulations_executed=0,
        floating_comparisons=sum(x["n_checks"] for x in errors),
        max_scaled_error=max(x["max_scaled_error"] for x in errors),passed=True,
        standalone_observer=True,uses_same_graph_and_events=True,
        native_run_repeated=False,trajectory_convergence_verified=False)
    save(out/"receipt.json",summary)
    index(out)
    print("cases",len(results),"periods",len(errors),"comparisons",summary["floating_comparisons"],
          "max scaled error",summary["max_scaled_error"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    measure(fresh(parser.parse_args().output))
