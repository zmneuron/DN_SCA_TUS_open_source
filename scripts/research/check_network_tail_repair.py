"""Two locked replays on the revised kernel, plus the unique affected receiver histories."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import traceback

import numpy as np

from scripts.research import (check_network_alpha_tails as tails, check_network_mf_switches as design,
                              audit_network_mf_switches as switches, audit_network_mf_bridge as bridge,
                              network_isolated_alpha as single, network_rescore as archive,
                              network_path_activity as replay)
from scripts.research.network_artifacts import context, fresh, index, save
from scripts.research.network_spike_support import require, write_table

PLAN = design.HERE/"tail_repair.md"
TRACE = design.HERE/"tail_01"
LOCKS = {TRACE:"b9782cc551736a62113081f3a10d8b49a5e712ffd9a9a4622ba5bc3ae8de0d0b",
         **{p:tails.SOURCES[p] for p in (tails.NEW,design.BRIDGE,tails.FAILED)}}
CASES = {"rest_0000":tails.NEW,"driven_1111":design.BRIDGE}


def probe(out):
    with (TRACE/"release_trains.csv").open() as f:
        trains = list(csv.DictReader(f))
    with (TRACE/"diagnoses.csv").open() as f:
        values = list(csv.DictReader(f))
    repeated,rows = {},[]
    for row in values:
        hist = tuple((int(x["arrival"]),float(x["peak"])) for x in trains
                     if x["key"]==row["key"] and x["target"]==row["gid"] and float(x["peak"])>0)
        a,b = int(row["start_tick"]),int(row["stop_tick"])
        tau,h = float(row["tau_ms"]),float(row["dt_ms"])
        identity = h,tau,a,b,hist
        if identity not in repeated:
            result = single.assay(h,tau,a,b,hist,restarted=True)
            expected = float(tails.exact_area(hist,h,tau,a,b)[0])
            match = all(math.isclose(v,expected,rel_tol=1e-10,abs_tol=0.) for v in
                        (result.merged[0,2],result.delivered[1,0,2]))
            repeated[identity] = dict(id=len(repeated),expected=expected,merged=result.merged[0,2],
                injected=result.delivered[1,0,2],contacts=int(result.contacts[:,:,0].sum()),
                passed=match and not result.contacts.any() and expected==float(row["rounded_reference"]))
        rows.append(dict(case=row["key"],target=row["gid"],arrival=hist[-1][0],peak=hist[-1][1],
                         old_area=row["native_area"],**repeated[identity]))
    write_table(out/"single.csv",rows)
    return len(repeated),sum(bool(x["passed"]) for x in rows),len(rows)


def compare(out,key,ref,failed):
    folder = out/key
    r = json.loads((folder/"record.json").read_bytes())
    old = json.loads((ref/key/"record.json").read_bytes())
    control = ["mode","seed","dt_ms","duration_ms","exchange_ms","disease_status","disease_profile",
               "overrides","condition","tus_route","terminal_window_ms","external_input_sha256",
               "behavior","population_spike_counts","spike_sha256","n_spikes"]
    checks = {k:r[k]==old[k] for k in control}
    checks["clock"] = r["command_clock"]["expanded_sha256"]==old["command_clock"]["expanded_sha256"]
    for field in ["effective_cells_sha256","topology_sha256","effective_synapses_sha256"]:
        checks[field] = r["graph"][field]==old["graph"][field]
    with np.load(ref/key/"ports.npz",allow_pickle=False) as z:
        past = dict(z)
    with np.load(folder/"ports.npz",allow_pickle=False) as z:
        current = dict(z)
    graph,groups,_,edges,paths = archive.read_graph()
    ev = current["events"]
    replay.verify_events(r,ev,graph,groups)
    actual = replay.port_outputs()
    for hist in replay.prepare(ev,groups,edges,paths,r,replay.parameters()):
        replay.coverage(hist,.1,10000,20000,actual)
    err,mismatch = design.observations(folder/"ports.npz",r,ev,*actual)
    save(folder/"port_errors.json",mismatch)
    checks["original_strict_checks"] = not mismatch
    checks["raster"] = np.array_equal(ev,past["events"])
    checks["raw_contacts"] = np.array_equal(current["arrivals"][:,:,:,0],past["arrivals"][:,:,:,0])
    checks["numerics"] = (r["numerics"]["updates_over_one"]==0 and
                          r["numerics"]["membrane_updates"]==old["numerics"]["membrane_updates"])
    delta = {}
    for tag in ("arrivals","stats","delivered"):
        v = current[tag]
        prev = past[tag].copy()
        expected = 0
        for q in failed:
            if q["key"]==key and tag!="arrivals":
                loc = (q["gid"],q["port"],2)
                if tag=="delivered":
                    loc = (0,*loc)
                require(prev[loc]==q["native"] and q["reference"]==0.,"historical low area")
                prev[loc] = 0.
                expected += 1
        diff = np.abs(v-prev)/np.maximum(1.,np.abs(prev))
        bad = (diff>1e-10)|((v>0)!=(prev>0))
        if tag!="arrivals":
            bad[...,[0,3,4,5]] |= v[...,[0,3,4,5]]!=prev[...,[0,3,4,5]]
        delta[tag] = dict(checked=int(v.size),expected_corrections=expected,
                          corrected=int(np.count_nonzero((prev!=past[tag])&(prev==v))),
                          other_byte_differences=int(np.count_nonzero(v.view("<u8")!=prev.view("<u8"))),
                          max_scaled=float(np.max(diff)),violations=int(bad.sum()),
                          first_violations=np.argwhere(bad)[:5].tolist())
        checks[tag] = not bad.any()
    return dict(key=key,checks=checks,events=len(ev),native_vs_old=delta,
                max_port_scaled_error=err,passed=all(checks.values()))


def audit(out):
    sources = (__file__,PLAN,design.__file__,switches.__file__,bridge.__file__,tails.__file__,single.__file__,
               replay.__file__,archive.__file__,archive.ARCHIVE,*(p/"sha256.json" for p in LOCKS))
    fixed = context(*sources)
    counts = {p.name:archive.verify_inputs(p,h) for p,h in LOCKS.items()}
    save(out/"design.json",dict(fixed,inputs=counts,cases=list(CASES)))
    n,passed,total = probe(out)
    failed = json.loads((tails.FAILED/"port_failures.json").read_bytes())
    results = []
    for key,ref in CASES.items():
        try:
            drive,bits = key.split("_")
            if key=="rest_0000":
                state = switches.simulate(out,drive,bits)
                require(state["complete"],"rest_0000 failed")
            else:
                state = bridge.run_one((out,drive,bits))
                require(state["matched"],"active control failed")
            result = compare(out,key,ref,failed)
        except Exception:
            result = dict(key=key,passed=False,failure=traceback.format_exc())
        results.append(result)
        print(result,flush=True)
    ok = all(r["passed"] for r in results) and passed==total==len(failed) and fixed==context(*sources)
    save(out/"receipt.json",dict(fixed,passed=ok,comparisons=results,unique_receiver_histories=n,
          reproduced_ports=passed,affected_ports=total,legacy_receipts_changed=False,additional_conditions=0))
    index(out)
    return ok


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(int(not audit(fresh(p.parse_args().output))))
