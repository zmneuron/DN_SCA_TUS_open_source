"""Run only the 28 missing four-switch cases specified by the cycle 13 relay protocol."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import DiseaseProfile, FullNetworkRunner, build_default_manifest
from scripts.research import audit_network_mf_switches as original, network_rescore
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save
from scripts.research.network_spike_support import require

BASE = RESEARCH/"cycle_13"
ARCHIVE = RESEARCH/"cycle_12/mf_01"
LOCK = "86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5"
CELLS = ("1110", "1010", "1101", "1001")
OLD = (20261219, "euler", 1000)
SETTINGS = [(20261219, scheme, code) for scheme in ("euler", "exponential_midpoint")
            for code in (1000, 500, 250)] + [(seed, "euler", 1000) for seed in (20261220, 20261221)]


def design():
    network_rescore.verify_inputs(ARCHIVE, LOCK)
    rows = []
    for seed, solver, code in SETTINGS:
        for bits in CELLS:
            prior = None
            if (seed, solver, code) == OLD:
                folder = ARCHIVE/("driven_"+bits)
                record = json.loads((folder/"record.json").read_bytes())
                require(record["dt_ms"] == .1 and record["seed"] == seed and
                        record["numerics"]["membrane_solver"] == solver and
                        record["overrides"]["pathways"] == original.overrides(bits), "prior cell differs")
                prior = str(folder.relative_to(RESEARCH))
            rows.append(dict(key=f"{seed}_{solver}_{code}_{bits}", seed=seed, solver=solver,
                             dt_ms=code/10000, bits=bits, paths=original.overrides(bits), prior=prior))
    require(len({x["key"] for x in rows}) == 32 and sum(r["prior"] is None for r in rows) == 28, "design")
    return rows


def simulate(folder, row):
    require(row["prior"] is None and row["bits"] in CELLS and
            (row["seed"], row["solver"], round(row["dt_ms"]*10000)) in SETTINGS[1:], "no replay")
    base = fresh(folder/row["key"])
    save(base/"start.json", row)
    try:
        profile = DiseaseProfile("mf_switches_"+row["bits"], row["paths"])
        runner = FullNetworkRunner(build_default_manifest(), dt_ms=row["dt_ms"], exchange_ms=.5,
            mode="MP", seed=row["seed"], membrane_solver=row["solver"],
            disease_profiles={"SCA_unspecified":profile})
        r, raw = runner.run_raw("D_sham", duration_ms=2000., observation_start_ms=1000.,
            input_provider=original.command, input_sampling="exchange_hold", record_inputs=True)
        events = np.column_stack((np.rint(raw["spike_times"]/row["dt_ms"]), raw["spike_ids"])).astype("<i4")
        npz(base/"ports.npz", events=events, stats=raw["port_stats"], **raw["port_sources"])
        save(base/"record.json", raw["receipt"])
        require(r.disease_status == "profiled_hypothesis" and not r.animal_count and
                r.behavior["incomplete"] and r.behavior["valid_steps"] == 0 and r.tus_route == "sham" and
                not r.biological_validation and not r.numerics["updates_over_one"] and
                r.terminal_projection["checked_from_spikes"], "scope or numerical guard")
        status = dict(complete=True, events=len(events), peak_hG_C=r.numerics["max_hG_over_C"],
                      event_digest=r.spike_sha256)
    except Exception:
        status = dict(complete=False, failure=traceback.format_exc())
    save(base/"status.json", status)
    return status


def run(folder, workers):
    rows = design()
    inputs = (__file__, original.__file__, original.reference.__file__, network_rescore.__file__,
              BASE/"mf_grid_protocol.md", original.PLAN, ARCHIVE/"sha256.json")
    frozen = context(*inputs)
    save(folder/"design.json", dict(frozen, rows=rows, workers=workers, prior_digest=LOCK))
    results = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(simulate, folder, row):row["key"] for row in rows if row["prior"] is None}
        for task in as_completed(jobs):
            try:
                status = task.result()
            except Exception:
                status = dict(complete=False, failure=traceback.format_exc())
            results[jobs[task]] = status
            print(jobs[task], status["complete"], status.get("events"), status.get("failure", ""), flush=True)
    same = context(*inputs) == frozen
    n = sum(r["complete"] for r in results.values())
    save(folder/"receipt.json", dict(frozen, results=dict(sorted(results.items())),
        unchanged=same, new_success=n, prior=4, requested_new=28, acoustic_intervention=False,
        default_disease_unchanged=True, generated_behavior=False, independent_recalculation=False))
    index(folder)
    print("completed", n, "new only; unchanged", same, flush=True)
    return 0 if same and n == 28 else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    opt = p.parse_args()
    raise SystemExit(run(fresh(opt.output), opt.workers))
