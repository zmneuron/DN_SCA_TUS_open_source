#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_contract.json"
RUN_MANIFEST = ROOT / "results/pc_dn_source_silencing_v1/source_silencing_run_manifest.json"
RESULT = ROOT / "results/pc_dn_source_silencing_v1/analysis/source_silencing_result.json"
SEED_METRICS = ROOT / "results/pc_dn_source_silencing_v1/analysis/source_silencing_seed_metrics.csv"
DEFAULT_OUTPUT = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def spans_zero(interval: list[float]) -> bool:
    return interval[0] <= 0.0 <= interval[1]


def build_audit() -> dict[str, Any]:
    required = (CONTRACT, RUN_MANIFEST, RESULT, SEED_METRICS)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(missing)
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    manifest = json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if manifest.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("run manifest does not reference frozen contract")
    if result.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("analysis does not reference frozen contract")
    if result.get("run_manifest_sha256") != sha256(RUN_MANIFEST):
        raise ValueError("analysis does not reference current run manifest")
    if manifest.get("status") != "completed_and_readback_verified" or not all(manifest["checks"].values()):
        raise ValueError("source-silencing worker readback failed")
    primary = result["primary_causal_gate"]
    burst = result["secondary_metric_summaries"]["delta_burst_fraction"]
    pause_modulation = result["secondary_metric_summaries"]["delta_pc_pause_delta_hz"]
    rebound_modulation = result["secondary_metric_summaries"]["delta_pc_pause_rebound_delta_hz"]
    rate_pass = bool(primary["passed"])
    burst_increase = burst["bootstrap_95_ci"][0] > 0
    pause_unidentified = spans_zero(pause_modulation["bootstrap_95_ci"])
    rebound_unidentified = spans_zero(rebound_modulation["bootstrap_95_ci"])
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "passed_model_rate_causality_with_burst_destabilization_and_unidentified_timing"
        if rate_pass
        else "failed_model_pc_dn_rate_causality",
        "source_hashes": {
            str(CONTRACT.relative_to(ROOT)): sha256(CONTRACT),
            str(RUN_MANIFEST.relative_to(ROOT)): sha256(RUN_MANIFEST),
            str(RESULT.relative_to(ROOT)): sha256(RESULT),
            str(SEED_METRICS.relative_to(ROOT)): sha256(SEED_METRICS),
        },
        "execution_validity": {
            "paired_seed_count": result["paired_seed_count"],
            "all_worker_readback_checks_pass": all(manifest["checks"].values()),
            "sim_param_overrides": manifest["sim_param_overrides"],
            "zero_ultrasound_all_off": manifest["checks"]["tus_all_off"],
            "valid_for_model_causality_inference": True,
        },
        "primary_causal_result": primary,
        "secondary_results": {
            "cv2": result["secondary_metric_summaries"]["delta_cv2"],
            "burst_fraction": burst,
            "pause_fraction": result["secondary_metric_summaries"]["delta_pause_fraction"],
            "pc_pause_absolute_rate": result["secondary_metric_summaries"]["delta_pc_pause_rate_hz"],
            "pc_pause_absolute_rebound_rate": result["secondary_metric_summaries"]["delta_pc_pause_rebound_rate_hz"],
            "pc_pause_relative_modulation": pause_modulation,
            "pc_pause_rebound_relative_modulation": rebound_modulation,
        },
        "mechanistic_interpretation": {
            "gross_inhibitory_rate_causality_supported": rate_pass,
            "source_silencing_rate_increase_hz": primary["mean"],
            "burst_destabilization_detected": burst_increase,
            "source_silencing_burst_fraction_increase": burst["mean"],
            "pc_pause_timing_modulation_identified": not pause_unidentified,
            "pc_pause_rebound_modulation_identified": not rebound_unidentified,
            "interpretation": "The frozen model PC-to-DN_E pathway causally suppresses DN_E gross firing rate and limits short-ISI bursting. However, source silencing does not identify a connection-specific PC-pause or rebound timing transfer, consistent with the corrected v16 null-control failure."
        },
        "model_decision": {
            "frozen_model_pc_to_dn_e_inhibitory_rate_causality_demonstrated": rate_pass,
            "frozen_model_pc_to_dn_e_burst_stabilization_supported": burst_increase,
            "millisecond_signed_timing_identified": False,
            "experimental_pc_dn_causality_demonstrated": False,
            "direct_dn_ultrasound_demonstrated": False,
            "auditory_somatosensory_pathway_excluded": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_testing_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False,
        },
        "required_next_validation": [
            "Obtain an experimental PC-pathway intervention with direct DN recording and stable animal identity to test rate and burst causality outside the model.",
            "Use controlled PC stimulation or silencing timestamps to test millisecond DN inhibition and rebound rather than spontaneous population-event selection.",
            "Retain rate, CV2, burst, pause and rebound jointly; do not optimize only mean firing rate.",
            "Keep direct-DN ultrasound optimization, SCA efficacy and candidate promotion blocked."
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build_audit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["primary_causal_result"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
