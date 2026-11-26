#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_contract.json"
RESULT = ROOT / "results/pc_dn_common_input_controls_v1/common_input_control_result.json"
SEED_METRICS = ROOT / "results/pc_dn_common_input_controls_v1/seed_control_metrics.csv"
NULL_METRICS = ROOT / "results/pc_dn_common_input_controls_v1/null_permutation_metrics.csv"
DEFAULT_OUTPUT = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_audit.json"
WORKER_CONFIG = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/runs/enhancement/all-off/20260728T162528Z-research-open_data_dn_tus_hypothesis_v1/worker_config.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_audit() -> dict[str, Any]:
    required = (CONTRACT, RESULT, SEED_METRICS, NULL_METRICS, WORKER_CONFIG)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(missing)
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    worker_config = json.loads(WORKER_CONFIG.read_text(encoding="utf-8"))
    if result.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("control result does not reference the frozen contract")
    if result.get("seed_count") != 10 or result.get("permutations_per_control_per_seed") != 20:
        raise ValueError("control result does not contain the frozen seed/permutation counts")
    observed_ci = result["bootstrap_95_ci_hz"]["observed_hz"]
    shift_ci = result["bootstrap_95_ci_hz"]["observed_minus_time_shift_hz"]
    topology_ci = result["bootstrap_95_ci_hz"]["observed_minus_topology_hz"]
    independent_timing_null_rejected_positive = shift_ci[0] > 0
    topology_indistinguishable = topology_ci[0] <= 0 <= topology_ci[1]
    contracted_duration = float(contract["fixed_analysis"]["duration_ms"])
    actual_duration = float(worker_config["sim_duration"])
    duration_matches = contracted_duration == actual_duration
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "invalid_control_duration_mismatch" if not duration_matches else "failed_signed_specificity_topology_indistinguishable",
        "source_hashes": {
            str(CONTRACT.relative_to(ROOT)): sha256(CONTRACT),
            str(RESULT.relative_to(ROOT)): sha256(RESULT),
            str(SEED_METRICS.relative_to(ROOT)): sha256(SEED_METRICS),
            str(NULL_METRICS.relative_to(ROOT)): sha256(NULL_METRICS),
            str(WORKER_CONFIG.relative_to(ROOT)): sha256(WORKER_CONFIG),
        },
        "input_validity": {
            "contracted_duration_ms": contracted_duration,
            "actual_worker_duration_ms": actual_duration,
            "duration_matches": duration_matches,
            "valid_for_scientific_inference": duration_matches,
            "reason": "Circular shifts over 5000 ms introduce a 750 ms artificial silent interval because the recorded network simulation lasted 4250 ms."
            if not duration_matches
            else "matched",
        },
        "frozen_gate_result": {
            "observed_signed_negative": result["gates"]["observed_signed_negative"],
            "time_shift_specific_negative": result["gates"]["time_shift_specific_negative"],
            "topology_specific_negative": result["gates"]["topology_specific_negative"],
            "all_signed_requirements_pass": all(result["gates"].values()),
        },
        "failure_characterization": {
            "observed_bootstrap_95_ci_hz": observed_ci,
            "observed_negative_seed_count": result["negative_seed_counts"]["observed"],
            "observed_minus_time_shift_bootstrap_95_ci_hz": shift_ci,
            "independent_timing_null_rejected_in_positive_direction": independent_timing_null_rejected_positive,
            "observed_minus_topology_bootstrap_95_ci_hz": topology_ci,
            "actual_topology_indistinguishable_from_permuted_topology": topology_indistinguishable,
            "interpretation": "The association is not a signed inhibitory response. It exceeds independently time-shifted PC trains in the positive direction, but the actual PC-DN_E connectivity is indistinguishable from degree-matched PC identity permutations. This is compatible with broad network-state or common-drive selection rather than an identified PC-to-DN_E inhibitory mechanism.",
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
            "Freeze and rerun both negative controls using the actual 4250 ms worker duration before interpreting the v15 control contrasts.",
            "Only after the corrected control audit, freeze a zero-ultrasound paired full-network intervention that disables only PC-to-DN_E synaptic transmission while preserving seeds and all other parameters.",
            "Measure whether the event-locked positive association persists and separately quantify the causal change in DN_E rate, burst and rebound.",
            "Do not change PC-to-DN_E weight, delay, event threshold or analysis windows in response to this failed result.",
            "Even a source-silencing effect would establish only a normal model intervention, not direct DN ultrasound, sensory exclusion or SCA efficacy."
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
