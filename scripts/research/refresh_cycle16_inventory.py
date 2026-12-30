"""Create an immutable cycle-16 evidence manifest without rewriting cycle-15."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CYCLE = ROOT / "research/full_network_rebuild_20261219/cycle_16"
MANIFEST = CYCLE / "current_working_tree_manifest.json"
INVENTORY = CYCLE / "current_source_inventory.json"


def digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def files() -> list[Path]:
    return sorted(
        p for p in CYCLE.rglob("*")
        if p.is_file() and p != MANIFEST and p != INVENTORY
        and "raw" not in p.relative_to(CYCLE).parts
    )


def main() -> None:
    CYCLE.mkdir(parents=True, exist_ok=True)
    entries = files()
    payload = {
        "schema": "full-network-cycle16-manifest/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "cycle_16 evidence files excluding raw and manifest self",
        "file_count": len(entries),
        "total_bytes": sum(p.stat().st_size for p in entries),
        "network_runs": 327,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "files": [
            {"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": digest(p)}
            for p in entries
        ],
    }
    MANIFEST.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    source_paths = [
        "src/dn_sca_tus/final_model/model_hierarchy.py",
        "src/dn_sca_tus/final_model/__init__.py",
        "tests/unit/test_final_model.py",
        "scripts/research/audit_model_hierarchy.py",
        "scripts/research/audit_model_hierarchy_timestep.py",
        "scripts/research/audit_calibration_contract.py",
        "scripts/research/build_parameter_status_report.py",
        "scripts/research/verify_parameter_status_report.py",
        "scripts/research/refresh_cycle16_inventory.py",
        "scripts/research/audit_common_synaptic_axis.py",
        "scripts/research/verify_common_synaptic_axis.py",
        "scripts/research/audit_common_axis_mechanism_exchange.py",
        "scripts/research/verify_common_axis_mechanism_exchange.py",
        "scripts/research/audit_mechanism_identifiability.py",
        "scripts/research/audit_tus_route_target_coverage.py",
        "scripts/research/audit_tus_fraction_consistency.py",
        "scripts/research/audit_tus_transfer_gate.py",
        "scripts/research/audit_bidirectional_route_control.py",
        "scripts/research/verify_bidirectional_route_control.py",
        "tests/unit/test_parameter_status_report.py",
        "tests/unit/test_mechanism_profiles.py",
        "tests/unit/test_calibration_contract.py",
        "tests/unit/test_synaptic_replay.py",
        "tests/unit/test_synaptic_timing.py",
        "tests/unit/test_tus_bidirectional.py",
        "src/dn_sca_tus/full_network/mechanism_profiles.py",
        "src/dn_sca_tus/full_network/calibration_contract.py",
        "src/dn_sca_tus/full_network/clamp_quality.py",
        "src/dn_sca_tus/full_network/synaptic_replay.py",
        "src/dn_sca_tus/full_network/synaptic_timing.py",
        "src/dn_sca_tus/full_network/tus_bidirectional.py",
        "docs/MODEL_HIERARCHY_AND_CALIBRATION.md",
        "README.md",
        "research/full_network_rebuild_20261219/cycle_16/model_optimization_status_20261228.md",
        "research/full_network_rebuild_20261219/final_audit.md",
        "research/full_network_rebuild_20261219/optimization_log.md",
    ]
    inventory = {
        "schema": "full-network-cycle16-inventory/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": "research/full_network_rebuild_20261219/cycle_16/current_working_tree_manifest.json",
        "file_count": payload["file_count"],
        "total_bytes": payload["total_bytes"],
        "network_runs": 327,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "source_sha256": {p: digest(ROOT / p) for p in source_paths},
        "claim_boundary": "Cycle-16 model-hierarchy engineering audit only. No biological validation.",
    }
    INVENTORY.write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Recompute after writing sidecar files. Their hashes are intentionally not
    # part of the manifest, so the manifest remains stable once written.
    print(json.dumps({k: payload[k] for k in ("file_count", "total_bytes", "network_runs", "real_samples", "animal_count")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

