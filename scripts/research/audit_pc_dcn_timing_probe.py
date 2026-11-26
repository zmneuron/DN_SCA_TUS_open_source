#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_contract.json"
RESULT_ROOT = ROOT / "results/pc_dcn_timing_probe_v1"
RESULT_PATH = RESULT_ROOT / "pc_dcn_timing_probe_result.json"
CONDITION_PATH = RESULT_ROOT / "pc_dcn_timing_condition_metrics.csv"
PAIRED_PATH = RESULT_ROOT / "pc_dcn_timing_paired_metrics.csv"
DEFAULT_OUTPUT = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build_audit() -> dict[str, Any]:
    required = (CONTRACT_PATH, RESULT_PATH, CONDITION_PATH, PAIRED_PATH)
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(missing)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    result = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
    conditions = read_csv(CONDITION_PATH)
    paired = read_csv(PAIRED_PATH)
    if result["contract_sha256"] != sha256(CONTRACT_PATH):
        raise ValueError("result does not reference the current frozen contract")
    if len(paired) != int(contract["frozen_probe"]["paired_seed_count"]):
        raise ValueError("paired seed count does not match frozen contract")

    active_deltas = [float(row["sync_minus_async_active_rate_hz"]) for row in paired]
    primary_deltas = [float(row["sync_minus_async_primary_2_5ms_hz"]) for row in paired]
    asynchronous_primary_zero = sum(
        row["condition"] == "matched_asynchronous"
        and float(row["primary_2_5ms_rate_hz"]) == 0.0
        for row in conditions
    )
    synchronous_primary_zero = sum(
        row["condition"] == "matched_synchronous"
        and float(row["primary_2_5ms_rate_hz"]) == 0.0
        for row in conditions
    )
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "failed_primary_event_locked_gate_gross_rate_suppression_only",
        "primary_gate_passed": False,
        "primary_gate": {
            "metric": "paired synchronous-minus-asynchronous DN_E rate in the frozen 2-5 ms response window",
            "median_hz": result["summary"]["median_sync_minus_async_primary_2_5ms_hz"],
            "bootstrap_95_ci_hz": result["summary"]["bootstrap_median_95_ci_hz"],
            "negative_seed_count": result["summary"]["negative_seed_count"],
            "paired_seed_count": result["summary"]["paired_seed_count"],
            "decision": "failed",
        },
        "post_hoc_failure_characterization": {
            "gross_active_rate_negative_seed_count": sum(delta < 0 for delta in active_deltas),
            "gross_active_rate_median_sync_minus_async_hz": statistics.median(active_deltas),
            "asynchronous_primary_window_zero_seed_count": asynchronous_primary_zero,
            "synchronous_primary_window_zero_seed_count": synchronous_primary_zero,
            "primary_delta_values_hz": primary_deltas,
            "interpretation": (
                "The frozen implementation shows coarse mean-rate suppression under synchronous PC input, but the low-spiking isolated DN_E probe "
                "does not reproduce the source-defined millisecond event-locked inhibitory signature. The post-hoc mean-rate direction cannot rescue the primary failure."
            ),
        },
        "model_decision": {
            "static_pc_to_dn_e_sign_and_delay_compatible": True,
            "dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated": False,
            "normal_pc_dcn_timing_mechanism_identified": False,
            "parameter_retuning_allowed": False,
            "direct_dn_tus_optimization_allowed": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failed_attempts": [
            "Non-grid spike times were rejected by NEST; input generation was corrected to the fixed 0.1 ms simulation grid without changing scientific settings.",
            "Direct spike-generator to Tsodyks connection was rejected; a parrot-neuron relay was added to represent a neuronal spike source while preserving the frozen Tsodyks synapse.",
            "The resulting completed frozen probe failed the event-locked direction and confidence gates.",
        ],
        "required_next_validation": [
            "Pre-register a full-network, zero-ultrasound event-triggered analysis using actual PC and DN_E spike trains and scaffold connectivity.",
            "Use connected PC-DN pairs or microzone-resolved ensembles rather than population-wide event mixing.",
            "Preserve the existing model and evaluate the new analysis on held-out seeds; do not tune weights, delays or windows to the current failed result.",
            "Even a future pass would establish normal network timing compatibility only, not direct ultrasound or SCA efficacy.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in required},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_audit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        args.output.chmod(0o644)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output.chmod(0o444)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
