"""One continuous engineering trajectory per frozen numerical setting and exchange state."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import NetworkState, build_default_manifest, four_network_exchange_raw
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PROTOCOL = RESEARCH / "cycle_10/late_protocol.md"
PC = "purkinje_to_dn_excitatory_glutamatergic"
SEED = 202612271
CASES = [(m, h) for m in ("euler", "exponential_midpoint") for h in (.1, .05, .025)]


def run_case(folder, method, h):
    name = f"{method}_{round(10000*h)}"
    path = fresh(folder / name)
    metadata = dict(seed=SEED, solver=method, dt_ms=h, directory=name)
    save(path/"start.json", metadata)
    try:
        result, raw = four_network_exchange_raw(
            build_default_manifest(), seed=SEED, dt_ms=h, exchange_ms=.5, membrane_solver=method,
            start_ms=2000., duration_ms=5000., metric="firing_rate_hz", record_inputs=True,
            disease_input=NetworkState("D", {PC: 1.1}, {}),
            tus_input=NetworkState("U", {PC: .9}, {}),
            disease_intrinsic={"Lat_E_L": {"bias_pA": 185.}},
            tus_intrinsic={"Lat_E_L": {"bias_pA": 190.}})
        for key, record in raw.items():
            events = np.column_stack((np.rint(record["spike_times"]/h), record["spike_ids"])).astype("<i4")
            npz(path/f"{key}.npz", events=events, stats=record["port_stats"], **record["port_sources"])
        # Preserve full precision and all nulls. Compress identical keys across the 23 groups.
        body = json.dumps(result.to_dict(), allow_nan=False, separators=(",", ":")).encode("utf-8")
        with (path/"exchange.json.gz").open("xb") as f:
            f.write(gzip.compress(body, compresslevel=6, mtime=0))
        record = dict(**metadata, complete=True,
                      n_spikes={k: v["n_spikes"] for k, v in result.state_receipts.items()},
                      max_q=max(v["numerics"]["max_hG_over_C"] for v in result.state_receipts.values()))
    except Exception:
        record = dict(**metadata, complete=False, failure=traceback.format_exc())
    save(path/"status.json", record)
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 7), default=1)
    args = p.parse_args()
    out = fresh(args.output)
    start = context(__file__, PROTOCOL)
    save(out/"plan.json", dict(start, grid=CASES, seed=SEED, first_observed_ms=2000, end_ms=5000))
    completed = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run_case, out, *case): case for case in CASES}
        for job in as_completed(jobs):
            setting = jobs[job]
            try:
                row = job.result()
            except Exception:
                row = dict(complete=False, solver=setting[0], dt_ms=setting[1], failure=traceback.format_exc())
            completed[setting] = row
            print(row, flush=True)
    unchanged = context(__file__, PROTOCOL) == start
    ok = unchanged and all(completed[x]["complete"] for x in CASES)
    save(out/"receipt.json", dict(start, all_computed=ok, code_unchanged=unchanged,
         grid=[completed[x] for x in CASES], synthetic_only=True, acoustic_exposure=False,
         independent_rescore=False, across_seed_generalization=False, numerical_convergence_established=False))
    index(out)
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())
