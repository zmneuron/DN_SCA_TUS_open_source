#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_contract.json"
RESULT = ROOT / "results/full_network_timing_v1/full_network_timing_result.json"
DEFAULT_OUTPUT = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_audit() -> dict[str, Any]:
    if not CONTRACT.is_file() or not RESULT.is_file():
        raise FileNotFoundError("full-network contract or result is missing")
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if result.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("full-network result does not reference current contract")
    if result.get("repeat_count") != 10:
        raise ValueError("full-network result does not contain the frozen ten repeats")
    gates = result["gates"]
    ci = result["bootstrap_ci_hz"]
    signed_gate = bool(
        gates["mapping_complete"]
        and gates["event_informative"]
        and ci[0] < 0.0
        and ci[1] < 0.0
        and result["same_sign_seed_count"] >= 7
    )
    dynamic_gate = bool(gates["dynamic_timing"])
    status = (
        "passed_event_locked_timing_but_signed_pc_dn_incompatible"
        if dynamic_gate and not signed_gate
        else "passed_signed_normal_pc_dn_timing_constraint"
        if signed_gate
        else "failed_or_uninformative_full_network_timing"
    )
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": status,
        "contract_sha256": sha256(CONTRACT),
        "result_sha256": sha256(RESULT),
        "contract": str(CONTRACT.relative_to(ROOT)),
        "result": str(RESULT.relative_to(ROOT)),
        "raw_gates": gates,
        "signed_pc_dn_gate": {
            "expected_direction": "negative",
            "observed_bootstrap_95_ci_hz": ci,
            "same_sign_seed_count": result["same_sign_seed_count"],
            "passed": signed_gate,
            "reason": "The normal network event-triggered response is positive, whereas the source-defined normal PC-to-DCN short-latency constraint is inhibitory/negative."
        },
        "model_decision": {
            "event_locked_normal_network_structure_detected": dynamic_gate,
            "signed_normal_pc_to_dn_inhibitory_timing_compatible": signed_gate,
            "normal_pc_dcn_mechanism_identified": signed_gate,
            "direct_dn_ultrasound_demonstrated": False,
            "auditory_somatosensory_pathway_excluded": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_testing_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False
        },
        "interpretation": "The frozen full-network analysis is informative but not mechanistically compatible with the signed normal PC-to-DN inhibitory constraint. The positive event-locked effect may reflect common-input or network-state selection; it cannot be used to calibrate direct DN ultrasound or to rescue the failed isolated timing probe.",
        "required_next_validation": [
            "Obtain or construct a preregistered event-shuffled and source-silenced control using the same recorded network data.",
            "Do not tune PC-DN weight, delay, threshold, or windows to reverse the observed sign.",
            "Keep direct DN, auditory, somatosensory, SCA, and candidate gates blocked until signed timing and pathway separation are demonstrated."
        ]
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build_audit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["status"] == "passed_signed_normal_pc_dn_timing_constraint" else 1


if __name__ == "__main__":
    raise SystemExit(main())
