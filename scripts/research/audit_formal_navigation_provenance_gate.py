#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from dn_sca_tus.acoustics3d import audit_mechanistic_field, load_synthetic_mechanistic_fixture


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v51_formal_navigation_provenance"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "formal_navigation_provenance_contract.json"
V50_EVIDENCE_PATH = ROOT / "research/open_data_v50_human_dcn_targeting_design/derived/human_dcn_targeting_design_evidence.json"
CONFIG_PATH = ROOT / "models/acoustic/rodent_dn_mechanistic_field.yaml"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/acoustics3d/mechanistic.py"
FIXTURE_PATH = ROOT / "assets/acoustic/mechanistic/synthetic_mechanistic_field_fixture.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "formal_navigation_provenance_audit.json"

EXPECTED_NAVIGATION_FAILURES = {
    "formal_navigation_evidence_sha256_required",
    "formal_navigation_evidence_license_required",
    "formal_navigation_license_reuse_verification_required",
    "formal_navigation_protocol_match_required",
    "formal_navigation_uncertainty_limit_required",
    "formal_navigation_shifted_field_manifest_sha256_required",
    "formal_navigation_shifted_field_manifest_file_required",
    "formal_navigation_protocol_id_required",
    "formal_navigation_1mm_audit_sha256_required",
    "formal_navigation_3mm_audit_sha256_required",
    "formal_navigation_1mm_dn_coverage_required",
    "formal_navigation_1mm_pc_selectivity_required",
    "formal_navigation_3mm_failure_characterization_required",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def base_formal_metadata(field_sha256: str) -> dict[str, Any]:
    return {
        "temperature_evidence_method": "validated_bioheat_simulation",
        "temperature_evidence_sha256": "a" * 64,
        "temperature_protocol_matched": True,
        "temperature_evidence_license": "CC-BY-4.0",
        "anatomy_license_id": "CC-BY-4.0",
        "anatomy_license_reuse_verified": True,
        "anatomy_evidence_kind": "subject_specific_ct_mri_registered",
        "anatomy_subject_specific": True,
        "dn_mask_source_sha256": "5" * 64,
        "pc_mask_source_sha256": "6" * 64,
        "anatomy_registration_transform_sha256": "7" * 64,
        "anatomy_registration_audit_sha256": "8" * 64,
        "anatomy_registration_protocol_matched": True,
        "material_map_license_id": "CC-BY-4.0",
        "material_map_license_reuse_verified": True,
        "transducer_license_id": "CC-BY-4.0",
        "transducer_license_reuse_verified": True,
        "calibration_evidence_sha256": "b" * 64,
        "calibration_evidence_license_id": "CC-BY-4.0",
        "calibration_license_reuse_verified": True,
        "calibration_protocol_matched": True,
        "calibration_pressure_error_fraction": 0.10,
        "simulation_backend": "kwave_python_cpu",
        "simulation_backend_version": "1.4.0",
        "field_generation_manifest_sha256": "c" * 64,
        "grid_convergence_audit_sha256": "d" * 64,
        "raw_field_file_sha256": field_sha256,
    }


def complete_navigation_metadata() -> dict[str, Any]:
    return {
        "navigation_evidence_sha256": "e" * 64,
        "navigation_evidence_license_id": "CC-BY-4.0",
        "navigation_license_reuse_verified": True,
        "navigation_protocol_matched": True,
        "navigation_uncertainty_mm": 1.0,
        "navigation_shifted_field_manifest_sha256": "f" * 64,
        "navigation_sensitivity_1mm_audit_sha256": "1" * 64,
        "navigation_sensitivity_3mm_audit_sha256": "2" * 64,
        "navigation_worst_case_1mm_dn_coverage_fraction": 0.90,
        "navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio": 0.25,
        "navigation_3mm_failure_mode_characterized": True,
    }


def invalid_navigation_metadata() -> dict[str, Any]:
    return {
        "navigation_evidence_sha256": "not-a-hash",
        "navigation_evidence_license_id": "unknown",
        "navigation_license_reuse_verified": False,
        "navigation_protocol_matched": False,
        "navigation_uncertainty_mm": 1.01,
        "navigation_shifted_field_manifest_sha256": "not-a-hash",
        "navigation_sensitivity_1mm_audit_sha256": "not-a-hash",
        "navigation_sensitivity_3mm_audit_sha256": "not-a-hash",
        "navigation_worst_case_1mm_dn_coverage_fraction": 0.899,
        "navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio": 0.251,
        "navigation_3mm_failure_mode_characterized": False,
    }


def navigation_failures(report) -> list[str]:
    return sorted(
        failure
        for failure in report.failures
        if failure.startswith("formal_navigation_")
    )


def build_audit() -> dict[str, Any]:
    source_paths = (
        CONTRACT_PATH,
        V50_EVIDENCE_PATH,
        CONFIG_PATH,
        IMPLEMENTATION_PATH,
        FIXTURE_PATH,
    )
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_navigation_gate_audit":
        raise ValueError("v51 contract must be frozen before navigation gate audit")
    v50 = load_json(V50_EVIDENCE_PATH)
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    bundle = load_synthetic_mechanistic_fixture(FIXTURE_PATH)
    base = bundle["fields"]["dn_focus"]
    common = base_formal_metadata(base.condition.field_sha256)

    missing_report = audit_mechanistic_field(
        replace(base, field_grade="formal", mask_evidence="registered", metadata=common),
        bundle["mapping"],
    )
    invalid_report = audit_mechanistic_field(
        replace(
            base,
            field_grade="formal",
            mask_evidence="registered",
            metadata={**common, **invalid_navigation_metadata()},
        ),
        bundle["mapping"],
    )
    complete_report = audit_mechanistic_field(
        replace(
            base,
            field_grade="formal",
            mask_evidence="registered",
            metadata={**common, **complete_navigation_metadata()},
        ),
        bundle["mapping"],
    )
    missing_failures = set(navigation_failures(missing_report))
    invalid_failures = set(navigation_failures(invalid_report))
    complete_failures = navigation_failures(complete_report)
    v50_gate = v50.get("gates", {})
    evidence_basis_valid = (
        v50_gate.get("navigation_misalignment_sensitivity_declared") is True
        and v50_gate.get("raw_3d_acoustic_field_available") is False
        and v50_gate.get("formal_rat_DN_acoustic_use_allowed") is False
    )
    summary_only_failures = {
        "formal_navigation_shifted_field_manifest_file_required",
        "formal_navigation_protocol_id_required",
    }
    fail_closed = (
        EXPECTED_NAVIGATION_FAILURES.issubset(missing_failures)
        and EXPECTED_NAVIGATION_FAILURES.issubset(invalid_failures)
        and summary_only_failures.issubset(set(complete_failures))
    )
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": "formal_navigation_summary_gate_superseded_by_file_backed_v52",
        "contract": contract,
        "configuration": config["gates"]["formal_acoustic_provenance"],
        "v50_evidence_basis": {
            "status": v50.get("status"),
            "navigation_misalignment_sensitivity_declared": v50_gate.get("navigation_misalignment_sensitivity_declared"),
            "raw_3d_acoustic_field_available": v50_gate.get("raw_3d_acoustic_field_available"),
            "formal_rat_DN_acoustic_use_allowed": v50_gate.get("formal_rat_DN_acoustic_use_allowed"),
        },
        "missing_navigation_case": {
            "failures": navigation_failures(missing_report),
            "eligible_for_formal_use": missing_report.eligible_for_formal_use,
        },
        "invalid_navigation_case": {
            "inputs": invalid_navigation_metadata(),
            "failures": navigation_failures(invalid_report),
            "eligible_for_formal_use": invalid_report.eligible_for_formal_use,
        },
        "complete_navigation_case": {
            "inputs": complete_navigation_metadata(),
            "navigation_failures": complete_failures,
            "navigation_metrics": {
                key: value
                for key, value in complete_report.metrics.items()
                if key.startswith("navigation_")
            },
        },
        "gates": {
            "v50_navigation_constraint_basis_verified": evidence_basis_valid,
            "missing_navigation_provenance_rejected": EXPECTED_NAVIGATION_FAILURES.issubset(missing_failures),
            "invalid_or_over_limit_navigation_provenance_rejected": EXPECTED_NAVIGATION_FAILURES.issubset(invalid_failures),
            "complete_navigation_provenance_structure_accepted": False,
            "complete_navigation_summary_rejected_without_files": summary_only_failures.issubset(set(complete_failures)),
            "formal_navigation_provenance_gate_fail_closed": fail_closed,
            "current_formal_DN_navigation_provenance_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_real_assets": [
            "Protocol-matched optical, stereotactic or image-guided navigation validation with reusable license and SHA-256.",
            "Machine-readable shifted fields for all preregistered plus/minus 1 mm and plus/minus 3 mm directions.",
            "Animal-specific worst-case DN coverage and PC-selectivity metrics computed from the shifted fields.",
            "Documented 3 mm failure mode and experimental stop or repositioning rule.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in source_paths
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
