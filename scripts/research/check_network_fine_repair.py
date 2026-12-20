"""Long active controls for updated decay at two frozen submillisecond grids."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import build_default_manifest, DiseaseProfile, FullNetworkRunner
from scripts.research import network_rescore as audit, check_network_late as legacy
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save
from scripts.research.network_spike_support import require

PLAN = RESEARCH/"cycle_12/fine_decay.md"
OLD = RESEARCH/"cycle_10/late_01"
LOCK = "8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3"
CASES = (("euler",.025,"DD"),("exponential_midpoint",.05,"UU"))


def difference(previous,current,exact):
    require(previous.shape==current.shape and previous.dtype==current.dtype,"shape or dtype changed")
    dx = np.abs(previous-current)
    change = dx/np.maximum(1.,np.abs(previous))
    active = previous!=0
    relative = dx[active]/np.abs(previous[active])
    presence = (previous>0)!=(current>0)
    changed = previous.view("<u8")!=current.view("<u8")
    mismatch = (change>1e-10)|presence|~np.isfinite(current)
    mismatch[...,exact] |= changed[...,exact]
    return dict(values=dx.size,byte_changes=int(changed.sum()),violations=int(mismatch.sum()),
                max_scaled=float(np.max(change)),max_relative_nonzero=float(np.max(relative,initial=0.)),
                max_absolute=float(np.max(dx)),presence_changes=int(presence.sum()),
                first_violations=np.argwhere(mismatch)[:5].tolist())


def control(folder,method,h,state):
    label = f"{method}_{round(10000*h)}"
    with gzip.open(OLD/label/"exchange.json.gz") as f:
        r = json.load(f)["state_receipts"][state]
    with np.load(OLD/label/(state+".npz"),allow_pickle=False) as z:
        old = dict(z)
    topo,groups,links,_,_ = audit.read_graph()
    legacy.check_axes(state,r,{})
    audit.verify_run(r,old["events"],groups,topo,h,2000,5000,method,legacy.SEED)
    audit.check_ports(r,old["stats"],old["delivered"],old["arrivals"],h,2000,5000)
    overrides = r["overrides"]
    profile = DiseaseProfile(state,overrides["pathways"],"hypothesis",overrides["intrinsic"])
    runner = FullNetworkRunner(build_default_manifest(),seed=legacy.SEED,dt_ms=h,exchange_ms=.5,
                  mode="MP",membrane_solver=method,disease_profiles={"SCA_unspecified":profile})
    _,x = runner.run_raw("D_sham",duration_ms=5000.,record_inputs=True,observation_start_ms=2000.)
    y = x["receipt"]
    save(folder/"record.json",y)
    ev = np.column_stack((np.rint(x["spike_times"]/h),x["spike_ids"])).astype("<i4")
    raw = dict(events=ev,stats=x["port_stats"],**x["port_sources"])
    npz(folder/"ports.npz",**raw)
    legacy.check_axes(state,y,{})
    audit.verify_run(y,ev,groups,topo,h,2000,5000,method,legacy.SEED)
    audit.check_ports(y,raw["stats"],raw["delivered"],raw["arrivals"],h,2000,5000)
    result = audit.verify_projection(y,ev,links,h,2000,5000,raw["arrivals"])
    changes = {k:difference(old[k],raw[k],[0] if k=="arrivals" else [0,3,4,5])
               for k in ("arrivals","stats","delivered")}
    equal = np.array_equal(ev,old["events"])
    first = None
    if not equal:
        n = min(len(ev),len(old["events"]))
        delta = np.nonzero(np.any(ev[:n]!=old["events"][:n],axis=1))[0]
        i = int(delta[0]) if len(delta) else n
        first = dict(index=i,old=old["events"][i:i+5].tolist(),new=ev[i:i+5].tolist())
    checks = dict(same_events=equal,clock=y["command_clock"]==r["command_clock"],
        exact_counts=y["population_spike_counts"]==r["population_spike_counts"],
        parameters=y["overrides"]==overrides and all(y["graph"][k]==r["graph"][k] for k in
            ("topology_sha256","effective_synapses_sha256","effective_cells_sha256")),
        loss_checked=y["graph"]["native_low_histories_verified"] and y["graph"]["native_loss_terms"]==2576*3,
        arrays=not any(row["violations"] for row in changes.values()))
    return dict(solver=method,dt_ms=h,state=state,events=len(ev),previous_events=len(old["events"]),
                raster_sha256=y["spike_sha256"],first_difference=first,observations=changes,
                projection=result,checks=checks,passed=all(checks.values()))


def run(out):
    audit.verify_inputs(OLD,LOCK)
    fixed = (__file__,PLAN,OLD/"sha256.json",legacy.__file__,audit.__file__,audit.ARCHIVE)
    before = context(*fixed)
    save(out/"design.json",dict(before,cases=CASES,seed=legacy.SEED))
    rows = []
    for method,h,arm in CASES:
        label = f"{method}_{round(h*10000)}_{arm}"
        folder = fresh(out/label)
        save(folder/"start.json",dict(solver=method,h=h,state=arm,seed=legacy.SEED))
        print(label,"started",flush=True)
        try:
            r = control(folder,method,h,arm)
        except Exception:
            r = dict(label=label,passed=False,failure=traceback.format_exc())
        save(folder/"status.json",r)
        rows.append(r)
        print(label,r,flush=True)
    ok = context(*fixed)==before and all(x["passed"] for x in rows)
    save(out/"receipt.json",dict(before,controls=rows,passed=ok,extra_seeds=0,convergence_claim=False))
    index(out)
    return ok


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(int(not run(fresh(p.parse_args().output))))
