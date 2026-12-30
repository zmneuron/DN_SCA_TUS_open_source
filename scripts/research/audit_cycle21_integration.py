#!/usr/bin/env python3
"""Coordinator-side cycle-21 audit for the SCA-to-DN-TUS bridge gate."""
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coordination-audit", default="coordination_audit_21")
    parser.add_argument(
        "--output",
        type=Path,
        default=RESEARCH / "cycle_21/integration_audit_01",
    )
    args = parser.parse_args()

    checks: dict[str, bool] = {}
    coordination_path = RESEARCH / "multi_window" / args.coordination_audit / "receipt.json"
    coordination = read_json(coordination_path)
    checks[str(coordination_path.relative_to(ROOT))] = bool(
        coordination_path.is_file()
        and coordination.get("passed") is True
        and all(row.get("passed") is True for row in coordination.get("windows", {}).values())
        and coordination.get("manifest_sha256") == MANIFEST_SHA
    )

    bridge_path = RESEARCH / "cycle_21/sca_dn_tus_state_bridge_audit_01/receipt.json"
    bridge = read_json(bridge_path)
    required_classes = {"dn_inhibitory_local", "dn_inhibitory_nucleo_olivary"}
    state_models = bridge.get("state_models", [])
    checks[str(bridge_path.relative_to(ROOT))] = bool(
        bridge_path.is_file()
        and bridge.get("status") == "blocked_incompatible_disease_and_dn_tus_scaffolds"
        and bridge.get("independent_recompute_byte_equal") is True
        and bridge.get("parameter_promotion_allowed") is False
        and len(state_models) == 2
        and all(required_classes <= set(row.get("missing_required_dn_classes", [])) for row in state_models)
        and all(row.get("state_dependent_tus_run_allowed") is False for row in state_models)
    )

    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    manifest = read_json(manifest_path)
    checks[str(manifest_path.relative_to(ROOT))] = bool(
        hashlib.sha256(manifest_path.read_bytes()).hexdigest() == MANIFEST_SHA
        and all(manifest.get(key) == value for key, value in BOUNDARY.items())
        and manifest.get("dynamic_backend_edges") == 70876
        and manifest.get("dynamic_backend_pathways") == 50
    )
    checks["coordination_global_boundary"] = {
        key: coordination.get("global_boundary", {}).get(key) for key in BOUNDARY
    } == BOUNDARY
    checks["bridge_boundary"] = bridge.get("boundary") == BOUNDARY
    checks["state_dependent_tus_blocked"] = all(
        bridge.get("bridge_gates", {}).get(key) is False
        for key in ("state_dependent_tus_mechanism_matrix_allowed", "state_dependent_tus_efficacy_testing_allowed")
    )

    passed = all(checks.values())
    report = {
        "schema": "cycle21-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": passed,
        "checks": checks,
        "boundary": BOUNDARY,
        "manifest_sha256": MANIFEST_SHA,
        "scientific_status": "engineering_only_no_biological_validation",
        "network_simulation_started": False,
        "state_dependent_tus_run_allowed": False,
    }
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
