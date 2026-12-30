#!/usr/bin/env python3
"""Coordinator-side cycle-20 audit for subtype intake and three-window handoff."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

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


def add(checks: dict[str, bool], path: Path, predicate: bool) -> None:
    checks[str(path.relative_to(ROOT))] = bool(path.is_file() and predicate)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coordination-audit", default="coordination_audit_16")
    parser.add_argument(
        "--output",
        type=Path,
        default=RESEARCH / "cycle_20/integration_audit_01",
    )
    args = parser.parse_args()

    checks: dict[str, bool] = {}
    coordination_path = RESEARCH / "multi_window" / args.coordination_audit / "receipt.json"
    coordination = read_json(coordination_path)
    add(
        checks,
        coordination_path,
        coordination.get("passed") is True
        and all(row.get("passed") is True for row in coordination.get("windows", {}).values())
        and coordination.get("manifest_sha256") == MANIFEST_SHA,
    )

    intake_path = RESEARCH / "cycle_20/subtype_intake_gate_01_run2/receipt.json"
    intake = read_json(intake_path)
    template = intake.get("template", {})
    synthetic = intake.get("synthetic", {})
    add(
        checks,
        intake_path,
        intake.get("engineering_checks") is True
        and intake.get("failures") == []
        and len(intake.get("rejected", {})) == 23
        and template.get("status") == "pending_metadata"
        and synthetic.get("status") == "synthetic_interface_only"
        and all(
            row.get(key) == value
            for row in (template, synthetic)
            for key, value in (
                ("runtime_profile", "SCA_unspecified"),
                ("disease_status", "unparameterized_neutral"),
                ("automatic_activation", False),
                ("biological_validation", False),
            )
        )
        and intake.get("evidence_label") == "engineering",
    )

    freeze_path = RESEARCH / "cycle_20/tus_preregistration_current_01/receipt.json"
    freeze = read_json(freeze_path)
    add(
        checks,
        freeze_path,
        freeze.get("verification", {}).get("passed") is True
        and freeze.get("verification", {}).get("preregistration_id")
        == "dn-tus-engineering-current-20261228"
        and freeze.get("unit_test", {}).get("passed") == 2
        and freeze.get("unit_test", {}).get("failed") == 0,
    )

    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    manifest = read_json(manifest_path)
    add(
        checks,
        manifest_path,
        hashlib.sha256(manifest_path.read_bytes()).hexdigest() == MANIFEST_SHA
        and all(manifest.get(key) == value for key, value in BOUNDARY.items())
        and manifest.get("dynamic_backend_edges") == 70876
        and manifest.get("dynamic_backend_pathways") == 50,
    )

    checks["coordination_global_boundary"] = {
        key: coordination.get("global_boundary", {}).get(key) for key in BOUNDARY
    } == BOUNDARY
    checks["intake_never_upgrades_boundary"] = all(
        row.get(key) == value
        for row in (template, synthetic)
        for key, value in BOUNDARY.items()
        if key in row
    )

    passed = all(checks.values())
    report = {
        "schema": "cycle20-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": passed,
        "checks": checks,
        "boundary": BOUNDARY,
        "manifest_sha256": MANIFEST_SHA,
        "scientific_status": "engineering_only_no_biological_validation",
        "network_simulation_started": False,
        "subtype_activation": False,
    }
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
