#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_contract.json"
RESULT = ROOT / "results/pc_dn_common_input_controls_v2_corrected/common_input_control_result.json"
SEED_METRICS = ROOT / "results/pc_dn_common_input_controls_v2_corrected/seed_control_metrics.csv"
NULL_METRICS = ROOT / "results/pc_dn_common_input_controls_v2_corrected/null_permutation_metrics.csv"
WORKER_CONFIG = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/runs/enhancement/all-off/20260728T162528Z-research-open_data_dn_tus_hypothesis_v1/worker_config.json"
DEFAULT_OUTPUT = ROOT / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def spans_zero(interval: list[float]) -> bool:
    return interval[0] <= 0.0 <= interval[1]


def build_audit() -> dict[str, Any]:
    required = (CONTRACT, RESULT, SEED_METRICS, NULL_METRICS, WORKER_CONFIG)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(missing)
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    worker = json.loads(WORKER_CONFIG.read_text(encoding="utf-8"))
    if result.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("corrected result does not reference the frozen v16 contract")
    if float(contract["fixed_analysis"]["duration_ms"]) != float(worker["sim_duration"]):
        raise ValueError("corrected contract duration does not match worker_config")
    if result.get("seed_count") != 10 or result.get("permutations_per_control_per_seed") != 20:
        raise ValueError("corrected result does not contain the frozen seed/permutation counts")
    cis = result["bootstrap_95_ci_hz"]
    observed_null = spans_zero(cis["observed_hz"])
    time_null = spans_zero(cis["observed_minus_time_shift_hz"])
    topology_null = spans_zero(cis["observed_minus_topology_hz"])
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "failed_signed_specificity_time_and_topology_indistinguishable",
        "supersedes_invalid_audit": "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_audit.json",
        "input_validity": {
            "contracted_duration_ms": contract["fixed_analysis"]["duration_ms"],
            "actual_worker_duration_ms": worker["sim_duration"],
            "duration_matches": True,
            "valid_for_scientific_inference": True,
        },
        "source_hashes": {
            str(CONTRACT.relative_to(ROOT)): sha256(CONTRACT),
            str(RESULT.relative_to(ROOT)): sha256(RESULT),
            str(SEED_METRICS.relative_to(ROOT)): sha256(SEED_METRICS),
            str(NULL_METRICS.relative_to(ROOT)): sha256(NULL_METRICS),
            str(WORKER_CONFIG.relative_to(ROOT)): sha256(WORKER_CONFIG),
        },
        "frozen_gate_result": {
            **result["gates"],
            "all_signed_requirements_pass": all(result["gates"].values()),
        },
        "corrected_failure_characterization": {
            "observed_bootstrap_95_ci_hz": cis["observed_hz"],
            "observed_indistinguishable_from_zero": observed_null,
            "observed_minus_time_shift_bootstrap_95_ci_hz": cis["observed_minus_time_shift_hz"],
            "indistinguishable_from_independent_time_shift": time_null,
            "observed_minus_topology_bootstrap_95_ci_hz": cis["observed_minus_topology_hz"],
            "indistinguishable_from_permuted_topology": topology_null,
            "negative_seed_counts": result["negative_seed_counts"],
            "interpretation": "Using the authoritative 4250 ms duration, the observed association and both null-adjusted contrasts have confidence intervals spanning zero. The v14 positive association is neither a reliable signed inhibitory effect nor distinguishable from time-shifted or degree-matched topology controls.",
        },
        "model_decision": {
            "normal_pc_dn_signed_timing_mechanism_identified": False,
            "connection_specific_pc_dn_effect_demonstrated": False,
            "common_network_state_confound_excluded": False,
            "direct_dn_ultrasound_demonstrated": False,
            "auditory_somatosensory_pathway_excluded": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_testing_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False,
        },
        "required_next_validation": [
            "Freeze a paired zero-ultrasound intervention that sets only PC-to-DN_E synaptic transmission to zero while preserving the same ten seeds and all other parameters.",
            "Compare baseline and source-silenced DN_E rate, CV2, burst, pause and rebound using animal-equivalent seed-level paired confidence intervals.",
            "Treat this as a model causality test only; it cannot establish direct DN ultrasound, sensory exclusion or SCA efficacy.",
            "Do not retune PC-DN weights, delays, event thresholds or windows after this result."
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
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
