"""Independent receipt and sentinel rerun for the public-neighbor screen."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest, cell_endpoints, roster, summarize_cells
from dn_sca_tus.full_network.mechanism_profiles import sca3_like_low_rate_irregularity_from_manifest


METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
SENTINEL = {"seed": 29, "pc_factor": 1.0, "lat_e_bias_factor": 0.9}


def finite_or_none(value):
    if value is None or not np.isfinite(float(value)):
        return None
    return float(value)


def rerun_sentinel(duration_ms: float):
    manifest = build_default_manifest()
    hypothesis = sca3_like_low_rate_irregularity_from_manifest(
        manifest, pc_factor=SENTINEL["pc_factor"],
        lat_e_bias_factor=SENTINEL["lat_e_bias_factor"],
    )
    profile = hypothesis.to_profile(manifest)
    runner = FullNetworkRunner(
        manifest, seed=SENTINEL["seed"], dt_ms=0.1, exchange_ms=0.5,
        disease_profiles={"SCA_unspecified": profile},
    )
    receipt, raw = runner.run_raw("D_sham", duration_ms=duration_ms)
    summary = summarize_cells(cell_endpoints(raw), roster(raw))["Lat_E_L"]
    return {
        "metrics": {metric: finite_or_none(summary.get(metric)) for metric in METRICS},
        "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
        "biological_validation": bool(receipt.biological_validation),
        "animal_count": int(receipt.animal_count),
    }


def verify(receipt_path: Path, output_path: Path, *, duration_ms: float = 1000.0) -> int:
    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    rows = payload["rows"]
    grouped = payload["cells"]
    checks = {}
    checks["schema"] = payload.get("schema") == "cycle17-public-neighbor-direction-screening/1"
    checks["row_count"] = len(rows) == 60
    checks["unique_grid_seed_rows"] = len({(r["pc_factor"], r["lat_e_bias_factor"], r["seed"]) for r in rows}) == len(rows)
    checks["fixed_graph"] = all(r["dynamic_backend_cells"] == 2576 for r in rows)
    checks["boundary"] = (
        payload["real_samples"] == 0 and payload["animal_count"] == 0
        and payload["biological_validation"] is False
        and all(r["animal_count"] == 0 and r["biological_validation"] is False for r in rows)
    )
    recomputed = {}
    for key, group in grouped.items():
        subset = [r for r in rows if r["pc_factor"] == group["pc_factor"]
                  and r["lat_e_bias_factor"] == group["lat_e_bias_factor"]]
        valid = True
        recomputed[key] = {}
        for metric in METRICS:
            values = [r["metrics"][metric] for r in subset if r["metrics"][metric] is not None]
            if not values:
                expected = {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
            else:
                arr = np.asarray(values, dtype=float)
                expected = {
                    "n": int(arr.size), "mean": float(np.mean(arr)),
                    "sd": float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
                    "min": float(np.min(arr)), "max": float(np.max(arr)),
                }
            observed = group["aggregate"][metric]
            if expected["n"] != observed["n"]:
                valid = False
            for field in ("mean", "sd", "min", "max"):
                a, b = expected[field], observed[field]
                if a is None or b is None:
                    valid = valid and a is None and b is None
                else:
                    valid = valid and np.isclose(a, b, rtol=0, atol=1e-12)
            recomputed[key][metric] = expected
        valid = valid and len(subset) == 3
        recomputed[key]["valid"] = valid
    checks["aggregate_recomputation"] = all(value["valid"] for value in recomputed.values())

    sentinel_row = next(
        r for r in rows
        if r["seed"] == SENTINEL["seed"]
        and r["pc_factor"] == SENTINEL["pc_factor"]
        and r["lat_e_bias_factor"] == SENTINEL["lat_e_bias_factor"]
    )
    rerun = rerun_sentinel(duration_ms)
    checks["sentinel_fixed_graph"] = rerun["dynamic_backend_cells"] == 2576
    checks["sentinel_boundary"] = not rerun["biological_validation"] and rerun["animal_count"] == 0
    checks["sentinel_exact_readout"] = all(
        (rerun["metrics"][metric] is None and sentinel_row["metrics"][metric] is None)
        or np.isclose(rerun["metrics"][metric], sentinel_row["metrics"][metric], rtol=0, atol=1e-12)
        for metric in METRICS
    )
    result = {
        "schema": "cycle17-public-neighbor-direction-screening-verification/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "receipt": str(receipt_path),
        "sentinel": SENTINEL,
        "checks": checks,
        "recomputed_aggregates": recomputed,
        "sentinel_rerun": rerun,
        "claim_boundary": "Independent engineering receipt check only. No biological or treatment validation.",
    }
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-ms", type=float, default=1000.0)
    args = parser.parse_args()
    raise SystemExit(verify(args.receipt, args.output, duration_ms=args.duration_ms))
