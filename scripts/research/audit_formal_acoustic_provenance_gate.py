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
PACK_ROOT = ROOT / "research/open_data_v38_formal_acoustic_provenance"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "formal_acoustic_provenance_contract.json"
CONFIG_PATH = ROOT / "models/acoustic/rodent_dn_mechanistic_field.yaml"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/acoustics3d/mechanistic.py"
FIXTURE_PATH = ROOT / "assets/acoustic/mechanistic/synthetic_mechanistic_field_fixture.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "formal_acoustic_provenance_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def temperature_metadata() -> dict[str, Any]:
    return {
        "temperature_evidence_method": "measured_in_situ",
        "temperature_evidence_sha256": "a" * 64,
        "temperature_protocol_matched": True,
        "temperature_evidence_license": "CC-BY-4.0",
    }


def complete_metadata(field_sha256: str) -> dict[str, Any]:
    return {
        **temperature_metadata(),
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


def build_audit() -> dict[str, Any]:
    for path in (CONTRACT_PATH, CONFIG_PATH, IMPLEMENTATION_PATH, FIXTURE_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_readiness_integration":
        raise ValueError("v38 contract must be frozen before readiness integration")
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    bundle = load_synthetic_mechanistic_fixture(FIXTURE_PATH)
    base = bundle["fields"]["dn_focus"]
    missing = replace(
        base,
        field_grade="formal",
        mask_evidence="registered",
        metadata=temperature_metadata(),
    )
    missing_report = audit_mechanistic_field(missing, bundle["mapping"])
    complete = replace(
        base,
        field_grade="formal",
        mask_evidence="registered",
        metadata=complete_metadata(base.condition.field_sha256),
    )
    complete_report = audit_mechanistic_field(complete, bundle["mapping"])
    expected_failures = {
        "formal_anatomy_license_required",
        "formal_anatomy_license_reuse_verification_required",
        "formal_anatomy_evidence_kind_required",
        "formal_anatomy_subject_specific_required",
        "formal_dn_mask_provenance_sha256_required",
        "formal_pc_mask_provenance_sha256_required",
        "formal_anatomy_registration_transform_sha256_required",
        "formal_anatomy_registration_audit_sha256_required",
        "formal_anatomy_registration_protocol_match_required",
        "formal_material_map_license_required",
        "formal_material_map_license_reuse_verification_required",
        "formal_transducer_license_required",
        "formal_transducer_license_reuse_verification_required",
        "formal_calibration_evidence_sha256_required",
        "formal_calibration_evidence_license_required",
        "formal_calibration_license_reuse_verification_required",
        "formal_calibration_protocol_match_required",
        "formal_calibration_pressure_error_limit_required",
        "formal_kwave_backend_required",
        "formal_simulation_backend_version_required",
        "formal_field_generation_manifest_sha256_required",
        "formal_grid_convergence_audit_sha256_required",
        "formal_raw_field_sha256_mismatch",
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
    missing_failures = set(missing_report.failures)
    prefixes = (
        "formal_anatomy_",
        "formal_material_map_",
        "formal_transducer_",
        "formal_calibration_",
        "formal_kwave_",
        "formal_simulation_",
        "formal_field_generation_",
        "formal_grid_convergence_",
        "formal_raw_field_",
    )
    complete_provenance_failures = sorted(
        failure for failure in complete_report.failures if failure.startswith(prefixes)
    )
    fail_closed = expected_failures.issubset(missing_failures) and not complete_provenance_failures
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "formal_acoustic_license_calibration_backend_and_convergence_provenance_gate_enforced",
        "contract": contract,
        "configuration": config["gates"]["formal_acoustic_provenance"],
        "missing_provenance_case": {
            "failures": list(missing_report.failures),
            "eligible_for_formal_use": missing_report.eligible_for_formal_use,
        },
        "complete_provenance_case": {
            "acoustic_provenance_failures": complete_provenance_failures,
            "source_licenses_complete": complete_report.metrics["formal_acoustic_source_licenses_complete"],
            "calibration_pressure_error_fraction": complete_report.metrics["calibration_pressure_error_fraction"],
            "simulation_backend": complete_report.metrics["simulation_backend"],
            "raw_field_sha256_matches_condition": complete_report.metrics["raw_field_sha256_matches_condition"],
        },
        "gates": {
            "opaque_hashes_without_licenses_and_calibration_rejected": expected_failures.issubset(missing_failures),
            "complete_formal_acoustic_provenance_structure_accepted": not complete_provenance_failures,
            "formal_acoustic_provenance_gate_fail_closed": fail_closed,
            "current_formal_DN_acoustic_provenance_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "formal_candidate_promotion_allowed": False,
        },
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (CONTRACT_PATH, CONFIG_PATH, IMPLEMENTATION_PATH, FIXTURE_PATH)
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
