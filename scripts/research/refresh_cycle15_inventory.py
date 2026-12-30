"""Refresh the cycle-14/15 evidence manifest and current source inventory."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import Mapping


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "research/full_network_rebuild_20261219"
MANIFEST = EVIDENCE / "cycle_15/current_working_tree_manifest.json"
INVENTORY = EVIDENCE / "cycle_14/current_source_inventory.json"


def digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_files() -> list[Path]:
    paths: list[Path] = []
    for cycle in (EVIDENCE / "cycle_14", EVIDENCE / "cycle_15"):
        for path in cycle.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(EVIDENCE).as_posix()
            if rel.startswith("raw/") or rel == "cycle_15/current_working_tree_manifest.json":
                continue
            paths.append(path)
    return sorted(paths, key=lambda p: p.relative_to(EVIDENCE).as_posix())


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_manifest() -> dict[str, object]:
    files = evidence_files()
    return {
        "schema": "full-network-current-working-tree-manifest/2",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "cycle_14 and cycle_15 evidence files excluding raw/ and manifest self",
        "file_count": len(files),
        "total_bytes": sum(path.stat().st_size for path in files),
        "network_runs": 327,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "files": [
            {"path": path.relative_to(EVIDENCE).as_posix(), "bytes": path.stat().st_size, "sha256": digest(path)}
            for path in files
        ],
    }


def update_inventory(manifest: Mapping[str, object]) -> None:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    tracked = (
        "src/dn_sca_tus/full_network/truth_recovery.py",
        "src/dn_sca_tus/full_network/clamp_quality.py",
        "src/dn_sca_tus/full_network/synaptic_replay.py",
        "src/dn_sca_tus/full_network/__init__.py",
        "tests/unit/test_truth_recovery.py",
        "tests/unit/test_clamp_quality.py",
        "scripts/research/audit_synthetic_truth_recovery.py",
        "scripts/research/audit_mechanism_identifiability.py",
        "scripts/research/audit_clamp_quality_gate.py",
        "scripts/research/audit_tus_transfer_gate.py",
        "scripts/research/refresh_cycle15_inventory.py",
    )
    modified = inventory.setdefault("modified_source_sha256", {})
    for relative in tracked:
        modified[relative] = digest(ROOT / relative)
    supplemental_tracked = (
        "MODEL_CARD.md",
        "docs/current_model_architecture.md",
        "research/full_network_rebuild_20261219/final_audit.md",
        "research/full_network_rebuild_20261219/optimization_log.md",
    )
    supplemental = inventory.setdefault("supplemental_source_sha256", {})
    for relative in supplemental_tracked:
        supplemental[relative] = digest(ROOT / relative)
    tests = inventory.setdefault("tests", {})
    tests["truth_recovery"] = (
        "tests/unit/test_truth_recovery.py (4 passed); "
        "research/full_network_rebuild_20261219/cycle_15/synthetic_truth_recovery_01/receipt.json"
    )
    tests["full_network_current"] = (
        "research/full_network_rebuild_20261219/cycle_15/full_network_regression_tus_numeric_01/receipt.json "
        "(2603 passed)"
    )
    tests["clamp_quality"] = (
        "tests/unit/test_clamp_quality.py (7 passed); non-synthetic common-axis records require "
        "a passing clamp-quality receipt"
    )
    inventory["last_full_network_regression"] = {
        "receipt": "research/full_network_rebuild_20261219/cycle_15/full_network_regression_tus_numeric_01/receipt.json",
        "result": "2603 passed, 0 failed, 0 errors",
        "post_change": "TUS numeric guards, canonical manifest state, TUS transfer provenance fail-closed validation, pending transfer guard, non-synthetic clamp-quality validation, synthetic truth-recovery interface and animal-level held-out tests",
        "network_runs_started": 0,
        "engineering_runner_calls_in_unit_tests": True,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    inventory["synthetic_truth_recovery"] = {
        "receipt": "research/full_network_rebuild_20261219/cycle_15/synthetic_truth_recovery_01/receipt.json",
        "script": "scripts/research/audit_synthetic_truth_recovery.py",
        "fit": "train-only PC short-term release probability and recovery time",
        "held_out_animals": 2,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "synthetic truth recovery and waveform charge closure only",
    }
    inventory["mechanism_identifiability_counterexample"] = {
        "receipt": "research/full_network_rebuild_20261219/cycle_15/mechanism_identifiability_counterexample_01/receipt.json",
        "independent_recheck": "research/full_network_rebuild_20261219/cycle_15/mechanism_identifiability_counterexample_01/independent_recheck.json",
        "network_runs_started": 2,
        "status": "non_identifiable_under_declared_readouts",
        "failed_attempt": "research/full_network_rebuild_20261219/cycle_15/mechanism_identifiability_counterexample_01/initial_grid_failure.log",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "fixed-seed synthetic counterexample only",
    }
    inventory["mechanism_identifiability_inventory_recheck"] = {
        "receipt": "research/full_network_rebuild_20261219/cycle_15/inventory_recheck_mechanism_01/receipt.json",
        "file_count": manifest["file_count"],
        "network_runs": 327,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    inventory["clamp_quality_gate"] = {
        "module": "src/dn_sca_tus/full_network/clamp_quality.py",
        "regression_receipt": "research/full_network_rebuild_20261219/cycle_15/full_network_regression_clamp_quality_01/receipt.json",
        "required_fields": [
            "holding_potential_mV", "liquid_junction_mV", "series_resistance_MOhm",
            "series_resistance_compensation_fraction", "temperature_C",
        ],
        "non_synthetic_common_axis_requires_pass": True,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "metadata quality gate only; no waveform correction or biological validation",
    }
    inventory["network_run_count_scope"] = (
        "network_runs_in_this_inventory=327 counts prior dedicated engineering receipts plus "
        "two fixed-profile mechanism-identifiability runs; incomplete grid attempts and unit-test "
        "synthetic runner calls are excluded; the independent recheck repeats those two profiles and "
        "is not double-counted."
    )
    inventory["network_run_note"] = (
        "The two mechanism-identifiability runs compare distinct synthetic profiles on seed=23. "
        "The initial larger grid was interrupted before a receipt and is retained as a failure log. "
        "The independent recheck repeats the same profiles and is excluded from the cumulative count. "
        "No real samples or biological validation are counted."
    )
    inventory["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    inventory["network_runs_in_this_inventory"] = 327
    inventory["real_samples_in_this_inventory"] = 0
    inventory["animal_count_in_this_inventory"] = 0
    inventory["biological_validation"] = False
    inventory["current_working_tree_manifest"] = {
        "path": "research/full_network_rebuild_20261219/cycle_15/current_working_tree_manifest.json",
        "file_count": manifest["file_count"],
        "total_bytes": manifest["total_bytes"],
        "network_runs": 327,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "scope": manifest["scope"],
    }
    write_json(INVENTORY, inventory)


def main() -> None:
    # Two passes close the hash relationship because the manifest includes the
    # source inventory, while the inventory records the manifest counts.
    provisional = build_manifest()
    update_inventory(provisional)
    final = build_manifest()
    write_json(MANIFEST, final)
    update_inventory(final)
    final = build_manifest()
    write_json(MANIFEST, final)
    # The inventory content is unchanged by the last manifest write. Verify the
    # self-reported counts against the final file list before returning.
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    if inventory["current_working_tree_manifest"]["file_count"] != final["file_count"]:
        raise RuntimeError("manifest count did not close")
    print(json.dumps({
        "manifest": str(MANIFEST),
        "inventory": str(INVENTORY),
        "file_count": final["file_count"],
        "total_bytes": final["total_bytes"],
        "network_runs": 327,
        "real_samples": 0,
        "biological_validation": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
