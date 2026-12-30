#!/usr/bin/env python3
"""Audit time-step convergence and PRF/duty-cycle envelope bookkeeping."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_default_manifest()
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    convergence = []
    for dt_ms in (0.1, 0.05, 0.025):
        runner = FullNetworkRunner(manifest, seed=20261219, strict=True, dt_ms=dt_ms, exchange_ms=0.5)
        for condition in ("H_sham", "D_sham", "H_TUS", "D_TUS"):
            kwargs = {"duration_ms": 20.0}
            if condition.endswith("TUS"):
                kwargs.update(exposure=exposure, tus_gain_nS_per_pa=1e-5, synthetic_opt_in=True)
            receipt = runner.run(condition, **kwargs)
            convergence.append(
                {
                    "dt_ms": dt_ms,
                    "condition": condition,
                    "n_spikes": receipt.n_spikes,
                    "delivered_alpha_area_nS_ms": receipt.terminal_dose["delivered_alpha_area_nS_ms"],
                    "tus_active_blocks": receipt.tus_active_blocks,
                    "tus_active_time_fraction": receipt.tus_active_time_fraction,
                    "tus_active_fraction": receipt.tus_active_fraction,
                    "dynamic_backend_edges": receipt.dynamic_backend_edges,
                    "dynamic_backend_pathways": receipt.dynamic_backend_pathways,
                    "registered_backend_edges": receipt.registered_backend_edges,
                }
            )

    envelope = []
    for prf_hz, duty_cycle in ((1000.0, 0.5), (500.0, 0.5), (1000.0, 0.25), (2000.0, 0.5)):
        exposure = AcousticExposure("direct_lcn", 500.0, 480.0, prf_hz, duty_cycle, "Lat_E_L")
        receipt = FullNetworkRunner(manifest, seed=20261219, strict=True).run(
            "D_TUS",
            duration_ms=20.0,
            exposure=exposure,
            tus_gain_nS_per_pa=1e-5,
            synthetic_opt_in=True,
        )
        envelope.append(
            {
                "pulse_repetition_hz": prf_hz,
                "duty_cycle": duty_cycle,
                "active_blocks": receipt.tus_active_blocks,
                "active_time_fraction": receipt.tus_active_time_fraction,
                "active_fraction": receipt.tus_active_fraction,
                "effective_blocks": receipt.tus_effective_blocks,
                "expected_effective_blocks": 20.0 / 0.5 * duty_cycle,
            }
        )
    payload = {
        "schema": "full-network-numerical-audit/2",
        "convergence": convergence,
        "envelope": envelope,
        "claim_boundary": "Numerical and envelope bookkeeping only. No biological validation or acoustic dose claim.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x",encoding="utf-8") as stream:
        stream.write(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
