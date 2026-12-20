"""Cross-version positive controls at the previously unobserved PC terminals."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import DiseaseProfile, FullNetworkRunner, build_default_manifest
from scripts.research import audit_network_mf_switches as planned, network_rescore as archive
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save
from scripts.research.network_spike_support import require

HERE = RESEARCH/"cycle_12"
REF = HERE/"mf_01"
SHA = "86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5"
CELLS = [(drive,bits) for drive in ("rest","driven") for bits in ("1111","0111")]


def run_one(work):
    out,drive,bits = work
    require((drive,bits) in CELLS, "outside the fixed positive controls")
    folder = fresh(out/(drive+"_"+bits))
    label = f"{planned.ARCHIVED[bits]}_{drive}_20261219_0.1_2000"
    meta = dict(old=label,drive=drive,bits=bits)
    save(folder/"start.json",meta)
    try:
        old = json.loads((planned.HIST/(label+".json")).read_bytes())["receipt"]
        paths = {} if bits=="1111" else {"mossy_fibers_to_purkinje":0.}
        override = {"SCA_unspecified":DiseaseProfile("bridge_0111",paths)} if paths else None
        runner = FullNetworkRunner(build_default_manifest(),disease_profiles=override,mode="MP",dt_ms=.1,
                                   exchange_ms=.5,seed=20261219,membrane_solver="euler")
        r,x = runner.run_raw("D_sham",duration_ms=2000.,observation_start_ms=1000.,
                             input_provider=planned.command if drive=="driven" else None,
                             input_sampling="exchange_hold",record_inputs=True)
        events = np.column_stack([np.rint(x["spike_times"]/.1),x["spike_ids"]]).astype("<i4")
        save(folder/"record.json",x["receipt"])
        npz(folder/"ports.npz",events=events,stats=x["port_stats"],**x["port_sources"])
        with np.load(planned.HIST/(label+".npz"),allow_pickle=False) as a:
            e = a["events"]
        n = min(len(e),len(events))
        diff = np.flatnonzero(np.any(e[:n]!=events[:n],axis=1))
        first = int(diff[0]) if len(diff) else n if len(e)!=len(events) else None
        checks = dict(raster=first is None, population=r.population_spike_counts==old["population_spike_counts"],
            digest=r.spike_sha256==old["spike_sha256"], commands=r.external_input_sha256==old["external_input_sha256"],
            initial=r.graph["effective_cells_sha256"]==old["graph"]["effective_cells_sha256"],
            weights=r.graph["effective_synapses_sha256"]==old["graph"]["effective_synapses_sha256"],
            topology=r.graph["topology_sha256"]==old["graph"]["topology_sha256"],
            profile=(r.disease_status==old["disease_status"] and paths==old["overrides"]["pathways"]),
            measurement=r.terminal_projection["checked_from_spikes"] and r.terminal_window_ms==[1000.,2000.],
            scope=not r.animal_count and not r.biological_validation and r.behavior["incomplete"]
                  and r.behavior["valid_steps"]==0)
        detail = {} if first is None else dict(first_difference=first,old_events=e[first:first+5].tolist(),
                                                new_events=events[first:first+5].tolist())
        status = dict(**meta,checks=checks,matched=all(checks.values()),events=len(events),**detail)
    except Exception:
        status = dict(**meta,matched=False,failure=traceback.format_exc())
    save(folder/"status.json",status)
    return status


def run(out):
    planned.prepare()
    archive.verify_inputs(REF,SHA)
    sources = (__file__,HERE/"bridge_protocol.md",planned.PLAN,planned.__file__,
               planned.reference.__file__,REF/"sha256.json",planned.HIST/"sha256.json")
    start = context(*sources)
    save(out/"design.json",dict(start,controls=CELLS))
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run_one,[(out,a,b) for a,b in CELLS]))
    for r in results:
        print(r)
    unchanged = start==context(*sources)
    ok = unchanged and all(x["matched"] for x in results)
    save(out/"receipt.json",dict(start,version_controls=results,unchanged=unchanged,
         all_events_matched=ok,new_interventions=0,tests_with_new_port_observation=len(results),
         independent_input_reconstruction=False))
    index(out)
    return ok


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(int(not run(fresh(p.parse_args().output))))
