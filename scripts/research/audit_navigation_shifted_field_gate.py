#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import h5py

from dn_sca_tus.acoustics3d.navigation import audit_navigation_shifted_fields, sha256_file


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v52_navigation_shifted_field_gate"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "navigation_shifted_field_contract.json"
FIXTURE_ROOT = PACK_ROOT / "fixtures"
FIXTURE_MANIFEST = FIXTURE_ROOT / "navigation_shifted_fields.json"
SCHEMA_PATH = ROOT / "models/schemas/dn_tus_navigation_shifted_fields.schema.json"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/acoustics3d/navigation.py"
CONFIG_PATH = ROOT / "models/acoustic/rodent_dn_mechanistic_field.yaml"
DEFAULT_OUTPUT = DERIVED_ROOT / "navigation_shifted_field_gate_audit.json"
STATUS = "formal_navigation_shifted_field_file_hash_recompute_and_solver_provenance_gate_enforced"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def audit_arguments(manifest_path: Path) -> dict[str, Any]:
    manifest = load_json(manifest_path)
    return {
        "expected_manifest_sha256": sha256_file(manifest_path),
        "nominal_field_sha256": manifest["nominal_field_sha256"],
        "navigation_evidence_sha256": manifest["navigation_evidence_sha256"],
        "protocol_id": manifest["protocol_id"],
        "coordinate_frame": manifest["coordinate_frame"],
        "anatomy_sha256": manifest["anatomy_sha256"],
        "material_map_sha256": manifest["material_map_sha256"],
        "transducer_sha256": manifest["transducer_sha256"],
        "response_pressure_hull_kpa": (80.0, 120.0),
    }


def rewrite_manifest(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_audit() -> dict[str, Any]:
    required_paths = (CONTRACT_PATH, FIXTURE_MANIFEST, SCHEMA_PATH, IMPLEMENTATION_PATH, CONFIG_PATH)
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_navigation_shifted_field_file_gate_audit":
        raise ValueError("v52 contract must be frozen before audit")

    valid = audit_navigation_shifted_fields(FIXTURE_MANIFEST, **audit_arguments(FIXTURE_MANIFEST))
    missing = audit_navigation_shifted_fields(
        FIXTURE_ROOT / "missing.json",
        expected_manifest_sha256="0" * 64,
        nominal_field_sha256="a" * 64,
        navigation_evidence_sha256="b" * 64,
        protocol_id="missing",
        coordinate_frame="missing",
        anatomy_sha256="c" * 64,
        material_map_sha256="d" * 64,
        transducer_sha256="e" * 64,
        response_pressure_hull_kpa=(80.0, 120.0),
    )

    with tempfile.TemporaryDirectory(prefix="dnsca_v52_") as temporary_directory:
        temporary_root = Path(temporary_directory) / "fixtures"
        shutil.copytree(FIXTURE_ROOT, temporary_root)
        tampered_manifest_path = temporary_root / FIXTURE_MANIFEST.name
        tampered_payload = load_json(tampered_manifest_path)
        tampered_payload["shifted_fields"][0]["metrics"]["dn_coverage_fraction"] = 0.01
        rewrite_manifest(tampered_manifest_path, tampered_payload)
        tampered_summary = audit_navigation_shifted_fields(
            tampered_manifest_path, **audit_arguments(tampered_manifest_path)
        )

        proxy_root = Path(temporary_directory) / "proxy"
        shutil.copytree(FIXTURE_ROOT, proxy_root)
        proxy_manifest_path = proxy_root / FIXTURE_MANIFEST.name
        proxy_payload = load_json(proxy_manifest_path)
        proxy_entry = proxy_payload["shifted_fields"][0]
        proxy_field_path = proxy_root / proxy_entry["path"]
        with h5py.File(proxy_field_path, "r+") as handle:
            handle.attrs["solver_execution_mode"] = "array_roll"
        proxy_entry["sha256"] = sha256_file(proxy_field_path)
        rewrite_manifest(proxy_manifest_path, proxy_payload)
        proxy = audit_navigation_shifted_fields(proxy_manifest_path, **audit_arguments(proxy_manifest_path))

    valid_structure = valid.passed and len(valid.metrics.get("recalculated_fields", [])) == 12
    missing_rejected = "formal_navigation_shifted_field_manifest_file_required" in missing.failures
    tampered_summary_rejected = "formal_navigation_shifted_field_summary_metric_mismatch" in tampered_summary.failures
    array_roll_rejected = "formal_navigation_full_physics_resimulation_required" in proxy.failures
    fail_closed = valid_structure and missing_rejected and tampered_summary_rejected and array_roll_rejected
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": STATUS,
        "claim_boundary": contract["claim_boundary"],
        "contract": contract,
        "synthetic_validation_fixture": {
            "manifest": str(FIXTURE_MANIFEST.relative_to(ROOT)),
            "manifest_sha256": sha256_file(FIXTURE_MANIFEST),
            "audit_passed": valid.passed,
            "failures": list(valid.failures),
            "recalculated_metrics": valid.metrics,
            "formal_evidence": False,
        },
        "negative_controls": {
            "missing_manifest_failures": list(missing.failures),
            "tampered_summary_failures": list(tampered_summary.failures),
            "array_roll_proxy_failures": list(proxy.failures),
        },
        "gates": {
            "complete_file_backed_fixture_structure_accepted": valid_structure,
            "missing_manifest_rejected": missing_rejected,
            "tampered_summary_rejected": tampered_summary_rejected,
            "array_roll_proxy_rejected": array_roll_rejected,
            "navigation_shifted_field_gate_fail_closed": fail_closed,
            "current_real_rat_DN_shifted_field_manifest_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_real_assets": [
            "Licensed animal-specific registered rat DN and PC masks in the nominal field coordinate frame.",
            "Twelve or more protocol-matched full-physics shifted-field solver runs covering all preregistered 1 mm and 3 mm directions.",
            "File-backed solver-run manifests, calibrated pressure, validated temperature, and navigation-error evidence with SHA-256 provenance.",
            "A preregistered stop or reposition rule linked to the recalculated 3 mm failed directions.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256_file(path)
            for path in required_paths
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
