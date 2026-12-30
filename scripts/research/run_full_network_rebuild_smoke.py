#!/usr/bin/env python3
"""Run the four full-network engineering conditions and save receipts.

The pressure and gain defaults are deliberately synthetic plumbing values. They
are not a recommended ultrasound protocol and are not pressure-calibrated from
the uploaded mV field tables.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-ms", type=float, default=20.0)
    parser.add_argument("--seed", type=int, default=20261219)
    parser.add_argument("--dt-ms", type=float, default=0.1)
    parser.add_argument("--exchange-ms", type=float, default=0.5)
    parser.add_argument("--engineering-pressure-pa", type=float, default=500.0)
    parser.add_argument("--engineering-gain-ns-per-pa", type=float, default=1e-5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = build_default_manifest()
    runner = FullNetworkRunner(
        manifest,
        seed=args.seed,
        dt_ms=args.dt_ms,
        exchange_ms=args.exchange_ms,
        strict=True,
    )
    exposure = AcousticExposure(
        "direct_lcn",
        args.engineering_pressure_pa,
        480.0,
        1000.0,
        0.5,
        "Lat_E_L",
    )
    receipts = []
    for condition in ("H_sham", "D_sham", "H_TUS", "D_TUS"):
        kwargs = {"duration_ms": args.duration_ms}
        if condition.endswith("TUS"):
            kwargs.update(
                exposure=exposure,
                tus_gain_nS_per_pa=args.engineering_gain_ns_per_pa,
                synthetic_opt_in=True,
            )
        receipt = runner.run(condition, **kwargs)
        receipts.append(
            {
                **receipt.__dict__,
                "dt_ms": args.dt_ms,
                "exchange_ms": args.exchange_ms,
                "terminal_dose": dict(receipt.terminal_dose),
                "behavior": dict(receipt.behavior),
            }
        )
    payload = {
        "schema": "full-network-engineering-smoke/1",
        "claim_boundary": "Engineering smoke only. No animal, subtype, acoustic pressure calibration, or treatment efficacy validation.",
        "manifest": {
            "model_id": manifest.model_id,
            "version": manifest.version,
            "total_cells": manifest.total_cells,
            "registered_core_edges": manifest.registered_core_edges,
        },
        "engineering_exposure": {
            "pressure_pa": args.engineering_pressure_pa,
            "gain_nS_per_pa": args.engineering_gain_ns_per_pa,
            "carrier_frequency_khz": 480.0,
            "pulse_repetition_hz": 1000.0,
            "duty_cycle": 0.5,
        },
        "receipts": receipts,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
