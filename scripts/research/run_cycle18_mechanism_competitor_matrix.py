#!/usr/bin/env python3
"""Run a small, predeclared engineering matrix including the IO competitor.

The output is a mechanism-direction probe. It is not a disease fit and never
changes the canonical manifest or activates a subtype profile.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import (
    NetworkState,
    build_default_manifest,
    four_network_exchange,
    io_intrinsic_excitability_candidate,
    pc_inhibitory_release_loss,
    pc_loss_intrinsic_compensation_candidate,
    pc_loss_with_local_compensation,
    sca3_like_low_rate_irregularity_from_manifest,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-ms", type=float, default=100.0)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = build_default_manifest()

    candidates = {
        "neutral": None,
        "pc_loss_only": pc_inhibitory_release_loss(factor=0.65).to_profile(manifest),
        "pc_loss_local_compensation": pc_loss_with_local_compensation(
            pc_factor=0.65, local_inhibitory_factor=1.25
        ).to_profile(manifest),
        "pc_loss_intrinsic_compensation": pc_loss_intrinsic_compensation_candidate(
            manifest, pc_factor=0.80, lat_e_bias_factor=0.90, local_inhibitory_factor=1.10
        ).to_profile(manifest),
        "low_rate_competitor": sca3_like_low_rate_irregularity_from_manifest(
            manifest, pc_factor=1.0, lat_e_bias_factor=0.70
        ).to_profile(manifest),
        "io_intrinsic_competitor": io_intrinsic_excitability_candidate(
            manifest, io_bias_factor=1.10
        ).to_profile(manifest),
    }
    seeds = (23, 29, 31)
    populations = ("IO_L", "Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
    rows = []
    for name, profile in candidates.items():
        pathways = {} if profile is None else dict(profile.pathway_overrides)
        intrinsic = {} if profile is None else {
            pop: dict(values) for pop, values in profile.intrinsic_overrides.items()
        }
        for seed in seeds:
            result = four_network_exchange(
                manifest,
                disease_input=NetworkState(name, pathways, {}),
                tus_input=NetworkState("neutral", {}, {}),
                disease_intrinsic=intrinsic,
                tus_intrinsic={},
                seed=seed,
                duration_ms=args.duration_ms,
                metric="firing_rate_hz",
                readout_population="Lat_E_L",
                readout_sample="common",
            )
            per_state = {
                state: {
                    pop: result.population_readouts[state][pop]["firing_rate_hz"]
                    for pop in populations
                }
                for state in ("DD", "UD", "DU", "UU")
            }
            rows.append({
                "candidate": name,
                "seed": seed,
                "duration_ms": args.duration_ms,
                "pathway_overrides": pathways,
                "intrinsic_overrides": intrinsic,
                "readouts": result.readouts,
                "population_firing_rate_hz": per_state,
                "evidence_label": result.evidence_label,
                "biological_validation": result.biological_validation,
                "animal_count": result.animal_count,
            })
    receipt = {
        "schema": "cycle18-mechanism-competitor-matrix/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "candidates": list(candidates),
        "seeds": list(seeds),
        "duration_ms": args.duration_ms,
        "metric": "firing_rate_hz",
        "readout_populations": list(populations),
        "rows": rows,
        "disease_profile": "SCA_unspecified",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "decision": "engineering_direction_screen_only",
        "warning": "No candidate is a fitted SCA subtype or a treatment effect.",
    }
    (args.output / "receipt.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "output": str(args.output),
        "candidate_count": len(candidates),
        "row_count": len(rows),
        "biological_validation": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
