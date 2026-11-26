from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


class PromotionError(ValueError):
    pass


DN_TUS_PROMOTION_GATES = (
    "formal_acoustic_field_pass",
    "tier_a_dn_e_pass",
    "tier_a_dn_i_local_pass",
    "tier_a_dn_i_no_pass",
    "enhancement_mechanism_pass",
    "suppression_mechanism_pass",
    "sensory_confound_pass",
    "off_focus_pass",
    "mechanism_ablations_pass",
    "paired_n10_pass",
    "dn54_dn59_pass",
    "normal_v2_frozen_pass",
    "independent_validation_pass",
)


def _load_report(path: Path | str) -> tuple[Path, Mapping[str, Any]]:
    report_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PromotionError(f"Cannot load DN-TUS readiness report: {report_path}") from exc
    if not isinstance(payload, Mapping):
        raise PromotionError("DN-TUS readiness report must be a JSON object")
    return report_path, payload


def evaluate_dn_tus_readiness(path: Path | str) -> dict[str, Any]:
    report_path, payload = _load_report(path)
    gates = payload.get("gates")
    if not isinstance(gates, Mapping):
        raise PromotionError("Readiness report must contain a gates object")
    checks = []
    for gate in DN_TUS_PROMOTION_GATES:
        value = gates.get(gate)
        checks.append(
            {
                "gate": gate,
                "passed": value is True,
                "reported_value": value,
            }
        )
    blockers = payload.get("blockers", [])
    if not isinstance(blockers, list) or not all(isinstance(item, str) for item in blockers):
        raise PromotionError("Readiness blockers must be a list of strings")
    evidence_mode = str(payload.get("evidence_mode", ""))
    formal_mode = evidence_mode == "formal"
    all_gates_pass = all(row["passed"] for row in checks)
    ready = formal_mode and all_gates_pass and not blockers
    return {
        "schema_version": 1,
        "readiness_report": str(report_path),
        "target_model": "mainline.normal_v2_dn_tus_candidate",
        "status": "candidate_ready" if ready else "blocked",
        "formal_candidate_ready": ready,
        "evidence_mode": evidence_mode,
        "checks": checks,
        "blockers": blockers,
        "claim_boundary": (
            "Promotion validation cannot replace missing Tier-A DN subtype data, "
            "formal acoustic targeting, or independent scientific validation."
        ),
    }


def promote_dn_tus(path: Path | str, *, target: str) -> dict[str, Any]:
    if target != "mainline.normal_v2_dn_tus_candidate":
        raise PromotionError("DN-TUS promotion target must be mainline.normal_v2_dn_tus_candidate")
    result = evaluate_dn_tus_readiness(path)
    result["registry_mutated"] = False
    if not result["formal_candidate_ready"]:
        result["promotion_action"] = "refused_fail_closed"
        return result
    result["promotion_action"] = "ready_for_reviewed_registry_patch"
    result["claim_boundary"] = (
        "All machine-readable gates passed. Registry mutation remains a reviewed, explicit action."
    )
    return result
