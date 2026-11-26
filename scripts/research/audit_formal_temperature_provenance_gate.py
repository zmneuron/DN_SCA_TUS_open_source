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
PACK_ROOT = ROOT / "research/open_data_v37_formal_temperature_provenance"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "formal_temperature_provenance_contract.json"
CONFIG_PATH = ROOT / "models/acoustic/rodent_dn_mechanistic_field.yaml"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/acoustics3d/mechanistic.py"
FIXTURE_PATH = ROOT / "assets/acoustic/mechanistic/synthetic_mechanistic_field_fixture.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "formal_temperature_provenance_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_audit() -> dict[str, Any]:
    for path in (CONTRACT_PATH, CONFIG_PATH, IMPLEMENTATION_PATH, FIXTURE_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_readiness_integration":
        raise ValueError("v37 contract must be frozen before readiness integration")
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    bundle = load_synthetic_mechanistic_fixture(FIXTURE_PATH)
    base = bundle["fields"]["dn_focus"]
    missing = replace(base, field_grade="formal", mask_evidence="registered", metadata={})
    missing_report = audit_mechanistic_field(missing, bundle["mapping"])
    complete = replace(
        base,
        field_grade="formal",
        mask_evidence="registered",
        metadata={
            "temperature_evidence_method": "measured_in_situ",
            "temperature_evidence_sha256": "a" * 64,
            "temperature_protocol_matched": True,
            "temperature_evidence_license": "CC-BY-4.0",
        },
    )
    complete_report = audit_mechanistic_field(complete, bundle["mapping"])
    expected_failures = {
        "formal_temperature_evidence_method_required",
        "formal_temperature_evidence_sha256_required",
        "formal_temperature_protocol_match_required",
        "formal_temperature_evidence_license_required",
    }
    missing_failures = set(missing_report.failures)
    complete_temperature_failures = sorted(
        failure for failure in complete_report.failures if failure.startswith("formal_temperature_")
    )
    config_contract = config["gates"]["formal_temperature_provenance"]
    fail_closed = expected_failures.issubset(missing_failures) and not complete_temperature_failures
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "formal_temperature_provenance_gate_enforced",
        "contract": contract,
        "configuration": config_contract,
        "missing_provenance_case": {
            "temperature_rise_c": missing.temperature_rise_c,
            "failures": list(missing_report.failures),
            "eligible_for_formal_use": missing_report.eligible_for_formal_use,
        },
        "complete_provenance_case": {
            "temperature_rise_c": complete.temperature_rise_c,
            "temperature_provenance_failures": complete_temperature_failures,
            "temperature_evidence_method": complete_report.metrics["temperature_evidence_method"],
            "temperature_protocol_matched": complete_report.metrics["temperature_protocol_matched"],
        },
        "gates": {
            "numeric_temperature_without_provenance_rejected": expected_failures.issubset(missing_failures),
            "complete_temperature_provenance_accepted": not complete_temperature_failures,
            "formal_temperature_gate_fail_closed": fail_closed,
            "current_formal_DN_field_temperature_provenance_available": False,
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
