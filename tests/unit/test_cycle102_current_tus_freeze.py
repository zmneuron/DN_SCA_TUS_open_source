from pathlib import Path

from dn_sca_tus.preregistration import verify_preregistration_freeze


CURRENT_FREEZE = Path(
    "research/full_network_rebuild_20261219/cycle-145/production_fix/"
    "freeze_manifest_current_20261230_cycle145.json"
)
PREVIOUS_FREEZE = Path(
    "research/full_network_rebuild_20261219/cycle_20/"
    "tus_preregistration_current_01/freeze_manifest_current.json"
)


def test_cycle138_current_source_freeze_matches_all_declared_assets():
    report = verify_preregistration_freeze(CURRENT_FREEZE)
    assert report["passed"] is True
    assert report["preregistration_id"] == "dn-tus-engineering-current-20261230-cycle145"
    assert len(report["checks"]) == 17
    assert all(row["hash_matches"] for row in report["checks"])


def test_cycle20_freeze_remains_preserved_and_drift_is_visible():
    report = verify_preregistration_freeze(PREVIOUS_FREEZE)
    assert report["passed"] is False
    assert report["status"] == "failed_frozen_asset_drift"
    assert any(
        row["path"] == "src/dn_sca_tus/stimulation/mechanistic.py"
        and row["hash_matches"] is False
        for row in report["checks"]
    )
