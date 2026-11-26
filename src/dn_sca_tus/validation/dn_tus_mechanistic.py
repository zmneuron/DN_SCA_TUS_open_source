from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..paths import package_root
from ..promotion.dn_tus import DN_TUS_PROMOTION_GATES
from ..registry import load_registry


MECHANISTIC_MODEL_ID = "research.normal_v2_dn_tus_mechanistic"
CANDIDATE_MODEL_ID = "mainline.normal_v2_dn_tus_candidate"
CALIBRATION_STAGES = (
    "fast-channel",
    "potassium",
    "tonic-gaba",
    "sensory",
    "auditory",
    "vestibular",
    "somatosensory",
    "protocol",
    "network",
)
MECHANISTIC_BENCHMARK_PROTOCOLS = (
    "enhancement",
    "suppression",
    "biphasic",
    "sensory",
    "auditory",
    "vestibular",
    "somatosensory",
    "sensory-decomposition",
    "mechanism-ablation",
    "network",
)


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _reported_gate(root: Path, relative_path: str) -> tuple[bool, str, str]:
    path = root / relative_path
    payload = _load_json(path)
    passed = bool(payload and payload.get("passed") is True)
    status = str(payload.get("status", "passed")) if payload else "missing"
    return passed, status, str(path)


def evaluate_mechanistic_dn_tus_readiness(
    root: Path | None = None,
    *,
    model_id: str = MECHANISTIC_MODEL_ID,
    strict: bool = True,
    output_path: Path | None = None,
) -> dict[str, Any]:
    root = (root or package_root()).expanduser().resolve()
    registry = load_registry()
    model_present = model_id in registry
    candidate_present = CANDIDATE_MODEL_ID in registry

    field_path = root / "assets/acoustic/real_field_status.json"
    field = _load_json(field_path)
    formal_acoustic = bool(field and field.get("eligible_for_dn_tus_candidate") is True)

    evidence_path = root / "research/dn_tus_real_evidence_20260717/audit_report.json"
    evidence = _load_json(evidence_path)
    counts = evidence.get("counts", {}) if evidence else {}
    tier_a_counts = {
        "dn_excitatory_glutamatergic": int(counts.get("qualifying_dn_e_points", 0)),
        "dn_inhibitory_local": int(counts.get("qualifying_dn_i_local_points", 0)),
        "dn_inhibitory_nucleo_olivary": int(counts.get("qualifying_dn_i_no_points", 0)),
    }

    report_specs = {
        "enhancement_mechanism_pass": "research/dn_tus_mechanistic_validation/enhancement_gate.json",
        "suppression_mechanism_pass": "research/dn_tus_mechanistic_validation/suppression_gate.json",
        "sensory_confound_pass": "research/dn_tus_mechanistic_validation/sensory_confound_gate.json",
        "off_focus_pass": "research/dn_tus_mechanistic_validation/off_focus_gate.json",
        "mechanism_ablations_pass": "research/dn_tus_mechanistic_validation/mechanism_ablations_gate.json",
        "paired_n10_pass": "research/dn_tus_mechanistic_validation/paired_n10_gate.json",
        "dn54_dn59_pass": "research/dn_tus_mechanistic_validation/dn54_dn59_gate.json",
        "normal_v2_frozen_pass": "research/dn_tus_mechanistic_validation/normal_v2_frozen_gate.json",
        "independent_validation_pass": "research/dn_tus_mechanistic_validation/independent_validation_gate.json",
    }
    reported = {gate: _reported_gate(root, path) for gate, path in report_specs.items()}

    gates = {
        "formal_acoustic_field_pass": formal_acoustic,
        "tier_a_dn_e_pass": tier_a_counts["dn_excitatory_glutamatergic"] >= 2,
        "tier_a_dn_i_local_pass": tier_a_counts["dn_inhibitory_local"] >= 2,
        "tier_a_dn_i_no_pass": tier_a_counts["dn_inhibitory_nucleo_olivary"] >= 2,
        **{gate: result[0] for gate, result in reported.items()},
    }
    missing_gates = [gate for gate in DN_TUS_PROMOTION_GATES if not gates.get(gate, False)]
    blocker_by_gate = {
        "formal_acoustic_field_pass": "blocked_acoustic_targeting",
        "tier_a_dn_e_pass": "blocked_missing_dn_subtype_ultrasound_data:dn_excitatory_glutamatergic",
        "tier_a_dn_i_local_pass": "blocked_missing_dn_subtype_ultrasound_data:dn_inhibitory_local",
        "tier_a_dn_i_no_pass": "blocked_missing_dn_subtype_ultrasound_data:dn_inhibitory_nucleo_olivary",
        "enhancement_mechanism_pass": "blocked_formal_enhancement_mechanism",
        "suppression_mechanism_pass": "blocked_formal_suppression_mechanism",
        "sensory_confound_pass": "blocked_sensory_confound_validation",
        "off_focus_pass": "blocked_off_focus_validation",
        "mechanism_ablations_pass": "blocked_mechanism_ablations",
        "paired_n10_pass": "blocked_paired_n10_mechanistic_matrix",
        "dn54_dn59_pass": "blocked_dn54_dn59_gate",
        "normal_v2_frozen_pass": "blocked_normal_v2_freeze_audit",
        "independent_validation_pass": "blocked_independent_validation",
    }
    blockers = [blocker_by_gate[gate] for gate in missing_gates]
    formal_ready = model_present and not candidate_present and not blockers
    checks = [
        {
            "gate": gate,
            "passed": bool(gates.get(gate, False)),
            "status": (
                field.get("status", "missing")
                if gate == "formal_acoustic_field_pass" and field
                else evidence.get("formal_status", "missing")
                if gate.startswith("tier_a_") and evidence
                else reported[gate][1]
                if gate in reported
                else "missing"
            ),
            "path": (
                str(field_path)
                if gate == "formal_acoustic_field_pass"
                else str(evidence_path)
                if gate.startswith("tier_a_")
                else reported[gate][2]
                if gate in reported
                else None
            ),
        }
        for gate in DN_TUS_PROMOTION_GATES
    ]
    payload = {
        "schema_version": 2,
        "as_of_date": "2026-07-17",
        "model_id": model_id,
        "target_model": CANDIDATE_MODEL_ID,
        "strict": strict,
        "evidence_mode": "formal",
        "status": "candidate_ready" if formal_ready else "blocked",
        "passed": formal_ready,
        "formal_candidate_ready": formal_ready,
        "candidate_creation_allowed": formal_ready,
        "registry": {
            "research_model_present": model_present,
            "formal_candidate_present": candidate_present,
            "fail_closed_registry_state": model_present and not candidate_present,
        },
        "gates": gates,
        "checks": checks,
        "tier_a_qualifying_points": tier_a_counts,
        "blockers": blockers,
        "claim_boundary": (
            "The mechanistic research model may run with hypothesis-only assets, but formal "
            "candidate promotion remains blocked until every evidence and validation gate passes."
        ),
    }
    if output_path is not None:
        resolved = output_path if output_path.is_absolute() else root / output_path
        _write_json(resolved, payload)
        payload["report_path"] = str(resolved)
    return payload


def prepare_dn_tus_calibration_request(
    *,
    stage: str,
    evidence_mode: str,
    until_pass: bool,
    max_rounds: int,
    output_dir: Path,
    root: Path | None = None,
) -> dict[str, Any]:
    if stage not in CALIBRATION_STAGES:
        raise ValueError(f"Unsupported mechanistic DN-TUS calibration stage: {stage}")
    if evidence_mode not in {"formal", "hypothesis-only"}:
        raise ValueError("evidence_mode must be formal or hypothesis-only")
    if max_rounds < 1 or max_rounds > 3:
        raise ValueError("max_rounds must be between 1 and 3")
    root = (root or package_root()).expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    readiness = evaluate_mechanistic_dn_tus_readiness(root)
    formal_blocked = evidence_mode == "formal" and not readiness["formal_candidate_ready"]
    payload = {
        "schema_version": 1,
        "request_type": "dn_tus_mechanistic_calibration",
        "stage": stage,
        "evidence_mode": evidence_mode,
        "until_pass": until_pass,
        "max_rounds": max_rounds,
        "status": "blocked" if formal_blocked else "ready_to_execute",
        "passed": not formal_blocked,
        "blockers": readiness["blockers"] if formal_blocked else [],
        "normal_v2_mutation_allowed": False,
        "claim_boundary": "This interface schedules bounded calibration; it does not relax evidence hulls.",
    }
    _write_json(output_dir / "dn_tus_calibration_request.json", payload)
    return payload


def preflight_dn_tus_benchmark(
    *,
    protocol: str,
    stimulation_config: Path,
    output_dir: Path,
) -> dict[str, Any]:
    if protocol not in MECHANISTIC_BENCHMARK_PROTOCOLS:
        raise ValueError(f"Unsupported mechanistic DN-TUS benchmark protocol: {protocol}")
    config_path = stimulation_config.expanduser().resolve()
    config = _load_json(config_path)
    if config is None:
        raise ValueError(f"Cannot load stimulation config: {config_path}")
    protocol_schema_version = int(config.get("schema_version", 0))
    if protocol_schema_version not in {2, 3}:
        raise ValueError(
            "Mechanistic DN-TUS benchmarks require protocol schema_version 2 or 3"
        )
    if "phenomenological_i_stim" in json.dumps(config):
        raise ValueError(
            "Mechanistic DN-TUS v2/v3 protocols cannot reference phenomenological_i_stim"
        )
    status = str(config.get("status", "missing"))
    research_only = status in {"blocked_hypothesis_only", "hypothesis_only"}
    payload = {
        "schema_version": 1,
        "request_type": "dn_tus_mechanistic_benchmark",
        "protocol": protocol,
        "protocol_id": config.get("protocol_id"),
        "protocol_schema_version": protocol_schema_version,
        "stimulation_config": str(config_path),
        "evidence_status": status,
        "status": "preflight_passed_research_only" if research_only else "preflight_passed",
        "passed": True,
        "formal_result_allowed": not research_only,
        "normal_v2_mutation_allowed": False,
        "claim_boundary": "A successful preflight is not a completed simulation or scientific validation.",
    }
    output_dir = output_dir.expanduser().resolve()
    _write_json(output_dir / "dn_tus_benchmark_preflight.json", payload)
    return payload
