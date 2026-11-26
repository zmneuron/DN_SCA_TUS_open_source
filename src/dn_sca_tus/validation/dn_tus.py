from __future__ import annotations

import json
import csv
from pathlib import Path
from typing import Any

from ..paths import package_root
from ..registry import load_registry
from ..stimulation.dn_tus_protocol import FORMAL_PROTOCOL_STATUSES, load_dn_stimulation_protocol


CANDIDATE_MODEL_ID = "mainline.normal_v2_dn_tus_candidate"


def _json_payload(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def evaluate_dn_tus_candidate_readiness(root: Path | None = None) -> dict[str, Any]:
    root = (root or package_root()).expanduser().resolve()
    checks: list[dict[str, Any]] = []

    field_status_path = root / "assets/acoustic/real_field_status.json"
    field_status = _json_payload(field_status_path)
    checks.append(
        {
            "check": "real_kwave_field",
            "passed": bool(field_status and field_status.get("eligible_for_dn_tus_candidate") is True),
            "status": field_status.get("status") if field_status else "missing",
            "path": str(field_status_path),
        }
    )

    evidence_path = root / "research/dn_tus_cell_response/evidence_status.json"
    evidence = _json_payload(evidence_path)
    checks.append(
        {
            "check": "three_independent_dn_response_datasets",
            "passed": bool(evidence and evidence.get("candidate_gate_satisfied") is True),
            "status": evidence.get("overall_status") if evidence else "missing",
            "cell_types": evidence.get("cell_types", {}) if evidence else {},
            "path": str(evidence_path),
        }
    )

    protocol_dir = root / "assets/protocols/dn_tus"
    for direction in ("enhancement", "suppression"):
        protocol_path = protocol_dir / f"{direction}_protocol.json"
        try:
            protocol = load_dn_stimulation_protocol(protocol_path, verify_assets=False)
            status = protocol.status
            passed = status in FORMAL_PROTOCOL_STATUSES
        except Exception as exc:
            status = f"invalid:{type(exc).__name__}"
            passed = False
        checks.append(
            {
                "check": f"formal_{direction}_protocol",
                "passed": passed,
                "status": status,
                "path": str(protocol_path),
            }
        )

    adapters_dir = root / "assets/calibration/dn_tus/adapters"
    adapter_paths = [
        adapters_dir / f"{cell_type}_dn_tus_adapter.json"
        for cell_type in (
            "dn_excitatory_glutamatergic",
            "dn_inhibitory_local",
            "dn_inhibitory_nucleo_olivary",
        )
    ]
    checks.append(
        {
            "check": "three_formal_dn_adapters",
            "passed": all(path.is_file() for path in adapter_paths),
            "paths": [str(path) for path in adapter_paths],
        }
    )

    n1_path = root / "research/dn_tus_network_validation/n1_gate.json"
    n1_payload = _json_payload(n1_path)
    checks.append(
        {
            "check": "network_n1_gate",
            "passed": bool(n1_payload and n1_payload.get("passed") is True),
            "status": n1_payload.get("status") if n1_payload else "not_run",
            "path": str(n1_path),
        }
    )

    registered = CANDIDATE_MODEL_ID in load_registry()
    prerequisites_passed = all(row["passed"] for row in checks)
    registry_state_valid = registered if prerequisites_passed else not registered
    checks.append(
        {
            "check": "registry_gate_consistency",
            "passed": registry_state_valid,
            "registered": registered,
            "expected_registered": prerequisites_passed,
        }
    )
    blockers = [row["check"] for row in checks if not row["passed"]]
    return {
        "schema_version": 1,
        "candidate_model_id": CANDIDATE_MODEL_ID,
        "status": "candidate_creation_allowed" if prerequisites_passed else "blocked",
        "candidate_creation_allowed": prerequisites_passed,
        "registry_entry_present": registered,
        "checks": checks,
        "blockers": blockers,
        "boundary": (
            "A blocked report is a successful fail-closed outcome and must not be "
            "converted into a registry candidate by lowering evidence requirements."
        ),
    }


def dn_tus_run_checks(run_dir: Path, *, requested_runs: int, metrics_dir: Path | None = None) -> list[dict[str, Any]]:
    metrics_dir = metrics_dir or run_dir / "metrics"
    checks: list[dict[str, Any]] = [
        {
            "check": "dn_tus_n10_requested",
            "passed": requested_runs == 10,
            "requested_runs": requested_runs,
        }
    ]
    for filename in (
        "dn_tus_analysis_manifest.json",
        "dn_tus_window_metrics.csv",
        "dn_tus_effects.csv",
        "dn_tus_cross_seed_summary.csv",
    ):
        checks.append(
            {
                "check": f"dn_tus_metric:{filename}",
                "passed": (metrics_dir / filename).is_file(),
            }
        )
    worker_config = _json_payload(run_dir / "worker_config.json") or {}
    expected_direction = str(worker_config.get("dn_tus_expected_direction", ""))
    summary_path = metrics_dir / "dn_tus_cross_seed_summary.csv"
    dn_e_row = None
    if summary_path.is_file():
        with summary_path.open(encoding="utf-8", newline="") as handle:
            dn_e_row = next(
                (
                    row
                    for row in csv.DictReader(handle)
                    if row.get("population") == "dn_excitatory_glutamatergic"
                ),
                None,
            )
    run_count = int(dn_e_row["run_count"]) if dn_e_row else 0
    direction_runs = int(dn_e_row["direction_consistent_runs"]) if dn_e_row else 0
    ci_lower = float(dn_e_row["bootstrap_ci95_lower_hz"]) if dn_e_row else 0.0
    ci_upper = float(dn_e_row["bootstrap_ci95_upper_hz"]) if dn_e_row else 0.0
    ci_direction_pass = (
        ci_lower > 0 if expected_direction == "enhancement" else ci_upper < 0
    ) if expected_direction in {"enhancement", "suppression"} else False
    checks.append(
        {
            "check": "dn_tus_dn_e_direction_9_of_10",
            "passed": run_count == 10 and direction_runs >= 9,
            "run_count": run_count,
            "direction_consistent_runs": direction_runs,
            "expected_direction": expected_direction,
        }
    )
    checks.append(
        {
            "check": "dn_tus_dn_e_bootstrap_ci_excludes_zero",
            "passed": ci_direction_pass,
            "bootstrap_ci95_hz": [ci_lower, ci_upper],
            "expected_direction": expected_direction,
        }
    )
    control_path = metrics_dir / "dn_tus_control_summary.json"
    control = _json_payload(control_path)
    checks.append(
        {
            "check": "dn_tus_sham_off_focus_and_ablations",
            "passed": bool(control and control.get("passed") is True),
            "status": control.get("status") if control else "not_available",
            "path": str(control_path),
        }
    )
    field_path = metrics_dir / "dn_tus_field_audit.json"
    field = _json_payload(field_path)
    checks.append(
        {
            "check": "dn_tus_field_safety_and_pc_off_target",
            "passed": bool(field and field.get("passed") is True),
            "status": field.get("status") if field else "not_available",
            "path": str(field_path),
        }
    )
    return checks
