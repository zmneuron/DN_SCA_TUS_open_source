#!/usr/bin/env python3
"""Read-only integration audit for cycle-19 engineering additions."""
from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "research" / "full_network_rebuild_20261219"
BOUNDARY = {
    "disease_profile": "SCA_unspecified",
    "real_samples": 0,
    "animal_count": 0,
    "biological_validation": False,
}
MANIFEST_SHA = "0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check(path: Path, predicate: bool, checks: dict[str, bool]) -> None:
    checks[str(path.relative_to(ROOT))] = bool(path.is_file() and predicate)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--coordination-audit",
        default="coordination_audit_12",
        help="coordination audit directory under multi_window",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=RESEARCH / "cycle_19/integration_audit_01",
        help="output directory for the integration receipt",
    )
    args = parser.parse_args()
    checks: dict[str, bool] = {}
    wrapper = ROOT / "scripts" / "run_canonical_python.sh"
    test = ROOT / "tests" / "unit" / "test_canonical_python_wrapper.py"
    check(wrapper, wrapper.is_file() and wrapper.stat().st_mode & 0o111 != 0, checks)
    check(test, test.is_file(), checks)

    behavior = read_json(RESEARCH / "cycle_19/behavior_holdout_audit_01/receipt.json")
    check(RESEARCH / "cycle_19/behavior_holdout_audit_01/receipt.json",
          behavior.get("pytest_exit_code") == 0 and behavior.get("passed") == 309
          and behavior.get("failed") == 0 and behavior.get("errors") == 0
          and behavior.get("python") == "3.10.12", checks)

    environment = read_json(RESEARCH / "cycle_19/environment_audit_01/receipt.json")
    check(RESEARCH / "cycle_19/environment_audit_01/receipt.json",
          environment.get("exit_code") == 0 and environment.get("python") == "3.10.12"
          and not environment.get("output_contains_failure"), checks)

    wrapper_audit = read_json(RESEARCH / "cycle_19/environment_wrapper_audit_01/receipt.json")
    check(RESEARCH / "cycle_19/environment_wrapper_audit_01/receipt.json",
          wrapper_audit.get("passed") is True
          and wrapper_audit.get("unit_test_result") == "3 passed, 0 failed, 0 errors"
          and wrapper_audit.get("doctor_via_wrapper_passed") is True
          and wrapper_audit.get("models_assets_passed") is True, checks)

    cross = read_json(RESEARCH / "cycle_19/wrapper_cross_regression_01/receipt.json")
    check(RESEARCH / "cycle_19/wrapper_cross_regression_01/receipt.json",
          cross.get("pytest_exit_code") == 0 and cross.get("passed") == 110
          and cross.get("failed") == 0 and cross.get("errors") == 0, checks)

    literature = read_json(RESEARCH / "cycle_19/literature_recheck_01/selected_evidence.json")
    check(RESEARCH / "cycle_19/literature_recheck_01/selected_evidence.json",
          len(literature.get("records", [])) == 4
          and literature.get("decision_effect")
          == "strengthens_non_identifiability_and_TUS_competitor_controls_without_parameter_admission",
          checks)

    near_age = read_json(RESEARCH / "cycle_19/literature_recheck_01/pmc9367011_near_age_extract.json")
    check(RESEARCH / "cycle_19/literature_recheck_01/pmc9367011_near_age_extract.json",
          near_age.get("pmid") == "35660856"
          and near_age.get("evidence_boundary", {}).get("canonical_parameter_admission") is False
          and near_age.get("evidence_boundary", {}).get("direct_PC_evoked_DN_IPSC") is False
          and near_age.get("evidence_boundary", {}).get("direct_target")
          == "deep_cerebellar_nuclei_in_vivo_not_lateral_nucleus_specific", checks)

    coordination_path = RESEARCH / "multi_window" / args.coordination_audit / "receipt.json"
    coordination = read_json(coordination_path)
    check(coordination_path,
          coordination.get("passed") is True
          and all(v.get("passed") is True for v in coordination.get("windows", {}).values())
          and coordination.get("manifest_sha256") == MANIFEST_SHA, checks)

    docker_path = RESEARCH / "cycle_19/docker_audit_01/receipt.json"
    docker = read_json(docker_path)
    check(docker_path,
          docker.get("build", {}).get("exit_code") == 0
          and docker.get("runtime_checks", {}).get("doctor_exit_code") == 0
          and docker.get("runtime_checks", {}).get("doctor_passed_checks") == 13
          and docker.get("runtime_checks", {}).get("doctor_failed_checks") == 0
          and docker.get("runtime_checks", {}).get("independent_import_exit_code") == 0
          and all(docker.get("boundary", {}).get(key) == value for key, value in BOUNDARY.items()),
          checks)

    tus_drift_path = RESEARCH / "cycle_19/tus_preregistration_drift_01/receipt.json"
    tus_drift = read_json(tus_drift_path)
    check(tus_drift_path,
          tus_drift.get("passed") is False
          and tus_drift.get("decision") == "retain_historical_freeze_failure_do_not_overwrite"
          and len(tus_drift.get("failed_checks", [])) == 1
          and tus_drift.get("failed_checks", [])[0].get("path")
          == "src/dn_sca_tus/stimulation/mechanistic_runtime.py"
          and all(tus_drift.get("boundary", {}).get(key) == value for key, value in BOUNDARY.items()),
          checks)

    current_freeze_path = RESEARCH / "cycle_20/tus_preregistration_current_01/receipt.json"
    current_freeze = read_json(current_freeze_path)
    check(current_freeze_path,
          current_freeze.get("verification", {}).get("passed") is True
          and current_freeze.get("decision") == "keep_as_engineering_current_source_freeze"
          and current_freeze.get("verification", {}).get("preregistration_id")
          == "dn-tus-engineering-current-20261228"
          and len(current_freeze.get("verification", {}).get("checks", [])) == 9
          and all(row.get("hash_matches") is True for row in current_freeze.get("verification", {}).get("checks", []))
          and current_freeze.get("unit_test", {}).get("passed") == 2
          and current_freeze.get("unit_test", {}).get("failed") == 0
          and current_freeze.get("unit_test", {}).get("exit_code") == 0
          and all(current_freeze.get("boundary", {}).get(key) == value for key, value in BOUNDARY.items()),
          checks)

    manifest = read_json(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json")
    check(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json",
          hashlib.sha256((ROOT / "src/dn_sca_tus/full_network/manifest_v2.json").read_bytes()).hexdigest() == MANIFEST_SHA
          and all(manifest.get(k) == v for k, v in BOUNDARY.items())
          and manifest.get("dynamic_backend_edges") == 70876
          and manifest.get("dynamic_backend_pathways") == 50,
          checks)

    boundary_checks = {
        "disease_profile": coordination.get("global_boundary", {}).get("disease_profile"),
        "real_samples": coordination.get("global_boundary", {}).get("real_samples"),
        "animal_count": coordination.get("global_boundary", {}).get("animal_count"),
        "biological_validation": coordination.get("global_boundary", {}).get("biological_validation"),
    }
    checks["coordination_global_boundary"] = boundary_checks == BOUNDARY
    passed = all(checks.values())
    report = {
        "schema": "cycle19-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": passed,
        "checks": checks,
        "boundary": BOUNDARY,
        "manifest_sha256": MANIFEST_SHA,
        "scientific_status": "engineering_only_no_biological_validation",
        "network_simulation_started": False,
    }
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
