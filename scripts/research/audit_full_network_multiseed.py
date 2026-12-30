#!/usr/bin/env python3
"""Audit numerical seed sensitivity without treating seeds as animals."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_default_manifest()
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    rows = []
    for seed in (1, 2, 3, 4, 5):
        runner = FullNetworkRunner(manifest, seed=seed, strict=True, dt_ms=0.1, exchange_ms=0.5)
        for condition in ("H_sham", "D_sham", "H_TUS", "D_TUS"):
            kwargs = {"duration_ms": 20.0}
            if condition.endswith("TUS"):
                kwargs.update(exposure=exposure, tus_gain_nS_per_pa=1e-5, synthetic_opt_in=True)
            receipt = runner.run(condition, **kwargs)
            rows.append(
                {
                    "seed": seed,
                    "condition": condition,
                    "n_spikes": receipt.n_spikes,
                    "delivered_alpha_area_nS_ms": receipt.terminal_dose["delivered_alpha_area_nS_ms"],
                    "tus_active_time_fraction": receipt.tus_active_time_fraction,
                    "tus_active_fraction": receipt.tus_active_fraction,
                }
            )
    summary = {}
    for condition in ("H_sham", "D_sham", "H_TUS", "D_TUS"):
        values = np.asarray([row["n_spikes"] for row in rows if row["condition"] == condition], dtype=float)
        summary[condition] = {
            "seed_count": len(values),
            "spike_mean": float(np.mean(values)),
            "spike_sd": float(np.std(values, ddof=1)),
            "spike_min": int(np.min(values)),
            "spike_max": int(np.max(values)),
        }
    payload = {
        "schema": "full-network-multiseed-audit/1",
        "rows": rows,
        "summary": summary,
        "claim_boundary": "Seed sensitivity only. Seeds are numerical replicates and are not animal replicates or biological uncertainty estimates.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
