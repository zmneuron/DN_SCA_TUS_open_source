"""Independent aggregate and sentinel check for competing-mechanism receipt."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest, cell_endpoints, roster, summarize_cells
from dn_sca_tus.full_network.mechanism_profiles import pc_inhibitory_release_loss


POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")


def _rerun(duration_ms: float):
    manifest = build_default_manifest()
    profile = pc_inhibitory_release_loss(factor=0.80).to_profile(manifest)
    runner = FullNetworkRunner(
        manifest, seed=29, dt_ms=0.1, exchange_ms=0.5,
        disease_profiles={"SCA_unspecified": profile},
    )
    receipt, raw = runner.run_raw("D_sham", duration_ms=duration_ms)
    summary = summarize_cells(cell_endpoints(raw), roster(raw))
    return {
        "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
        "biological_validation": bool(receipt.biological_validation),
        "animal_count": int(receipt.animal_count),
        "populations": {
            pop: {
                metric: None if summary[pop].get(metric) is None or not np.isfinite(float(summary[pop][metric]))
                else float(summary[pop][metric])
                for metric in METRICS
            } for pop in POPS
        },
    }


def verify(receipt_path: Path, output_path: Path, *, duration_ms: float = 1000.0) -> int:
    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    rows = payload["rows"]
    checks = {
        "schema": payload.get("schema") == "cycle17-competing-mechanisms/1",
        "row_count": len(rows) == 15,
        "condition_seed_unique": len({(r["condition"], r["seed"]) for r in rows}) == 15,
        "fixed_graph": all(r["dynamic_backend_cells"] == 2576 for r in rows),
        "boundary": payload["real_samples"] == 0 and payload["animal_count"] == 0
        and payload["biological_validation"] is False
        and all(r["animal_count"] == 0 and not r["biological_validation"] for r in rows),
    }
    # Recompute all means without trusting the script's aggregate function.
    recomputed = {}
    for condition in payload["conditions"]:
        subset = [r for r in rows if r["condition"] == condition]
        recomputed[condition] = {}
        for pop in POPS:
            recomputed[condition][pop] = {}
            for metric in METRICS:
                values = [r["populations"][pop][metric] for r in subset if r["populations"][pop][metric] is not None]
                observed = payload["aggregates"][condition][pop][metric]
                if not values:
                    expected = {"n": 0, "mean": None, "sd": None}
                else:
                    arr = np.asarray(values, dtype=float)
                    expected = {"n": int(arr.size), "mean": float(arr.mean()),
                                "sd": float(arr.std(ddof=1)) if arr.size > 1 else 0.0}
                ok = expected["n"] == observed["n"]
                for field in ("mean", "sd"):
                    a, b = expected[field], observed[field]
                    ok = ok and ((a is None and b is None) or (a is not None and b is not None and np.isclose(a, b, rtol=0, atol=1e-12)))
                recomputed[condition][pop][metric] = {**expected, "match": bool(ok)}
    checks["aggregate_recomputation"] = all(
        item["match"]
        for condition in recomputed.values()
        for pop in condition.values()
        for item in pop.values()
    )
    sentinel = next(r for r in rows if r["condition"] == "PC_loss_only" and r["seed"] == 29)
    rerun = _rerun(duration_ms)
    checks["sentinel_fixed_graph"] = rerun["dynamic_backend_cells"] == 2576
    checks["sentinel_boundary"] = not rerun["biological_validation"] and rerun["animal_count"] == 0
    checks["sentinel_exact_readout"] = all(
        (rerun["populations"][pop][metric] is None and sentinel["populations"][pop][metric] is None)
        or np.isclose(rerun["populations"][pop][metric], sentinel["populations"][pop][metric], rtol=0, atol=1e-12)
        for pop in POPS for metric in METRICS
    )
    result = {
        "schema": "cycle17-competing-mechanisms-verification/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "receipt": str(receipt_path),
        "checks": checks,
        "recomputed": recomputed,
        "sentinel": rerun,
        "claim_boundary": "Independent engineering receipt check only. No subtype or TUS validation.",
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
