"""Refresh the isolated cycle-17 evidence manifest and source inventory."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CYCLE = ROOT / "research/full_network_rebuild_20261219/cycle_17"
MANIFEST = CYCLE / "current_working_tree_manifest.json"
INVENTORY = CYCLE / "current_source_inventory.json"


def digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def refresh() -> dict[str, object]:
    CYCLE.mkdir(parents=True, exist_ok=True)
    entries = sorted(
        path for path in CYCLE.rglob("*")
        if path.is_file() and path not in {MANIFEST, INVENTORY}
    )
    payload = {
        "schema": "full-network-cycle17-manifest/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "cycle_17 evidence files excluding raw and manifest self",
        "file_count": len(entries),
        "total_bytes": sum(path.stat().st_size for path in entries),
        # 32 prior cycle-17 states, 61 direction-screening runs, 15 competing
        # mechanism runs, 27 TUS-matrix runs and sentinel reruns for each screen.
        "network_runs": 140,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "files": [
            {
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for path in entries
        ],
    }
    MANIFEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tracked = (
        "src/dn_sca_tus/full_network/cohort.py",
        "src/dn_sca_tus/full_network/clamp_quality.py",
        "src/dn_sca_tus/full_network/synaptic_replay.py",
        "src/dn_sca_tus/full_network/truth_recovery.py",
        "src/dn_sca_tus/full_network/mechanism_profiles.py",
        "src/dn_sca_tus/full_network/tus_bidirectional.py",
        "src/dn_sca_tus/full_network/mechanism.py",
        "scripts/research/run_cycle17_engineering_readouts.py",
        "scripts/research/run_cycle17_public_neighbor_screening.py",
        "scripts/research/verify_public_neighbor_screening.py",
        "scripts/research/run_cycle17_competing_mechanisms.py",
        "scripts/research/verify_competing_mechanisms.py",
        "scripts/research/plot_competing_mechanisms.py",
        "scripts/research/run_cycle17_tus_competitor_matrix.py",
        "scripts/research/verify_tus_competitor_matrix.py",
        "scripts/research/audit_tus_route_target_coverage.py",
        "scripts/research/verify_tus_route_target_coverage.py",
        "scripts/research/audit_open_data_pc_dn_bridge.py",
        "scripts/research/audit_open_data_pc_dn_common_input_bridge.py",
        "scripts/research/audit_open_data_dn_inhibitory_identity_bridge.py",
        "scripts/research/audit_open_data_normal_pc_dcn_bridge.py",
        "scripts/research/audit_golgi_upstream_candidate.py",
        "scripts/research/verify_golgi_upstream_candidate.py",
        "scripts/research/run_golgi_upstream_sensitivity.py",
        "scripts/research/audit_multi_window_coordination.py",
        "scripts/research/refresh_cycle17_inventory.py",
        "scripts/research/audit_network_cohort.py",
        "scripts/research/audit_clamp_quality_gate.py",
        "scripts/research/audit_synthetic_truth_recovery.py",
        "tests/unit/test_full_network_cohort.py",
        "tests/unit/test_full_network_holdout_access.py",
        "tests/unit/test_full_network_measurements.py",
        "tests/unit/test_truth_recovery.py",
        "tests/unit/test_synaptic_replay.py",
        "tests/unit/test_clamp_quality.py",
        "tests/unit/test_tus_bidirectional.py",
        "tests/unit/test_mechanism_profiles.py",
    )
    inventory = {
        "schema": "full-network-cycle17-inventory/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": "research/full_network_rebuild_20261219/cycle_17/current_working_tree_manifest.json",
        "file_count": payload["file_count"],
        "total_bytes": payload["total_bytes"],
        "network_runs": 140,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "source_sha256": {path: digest(ROOT / path) for path in tracked},
        "claim_boundary": (
            "Cycle-17 engineering readout, holdout access, clamp-quality and "
            "synthetic truth-recovery audit, plus isolated Golgi candidate and "
            "three-window coordination audit. No biological validation."
        ),
    }
    INVENTORY.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = refresh()
    print(json.dumps({
        key: result[key]
        for key in ("file_count", "total_bytes", "network_runs", "real_samples", "animal_count")
    }, ensure_ascii=False))
