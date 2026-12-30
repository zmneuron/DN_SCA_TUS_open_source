from pathlib import Path

from dn_sca_tus.preregistration import verify_preregistration_freeze


CURRENT_FREEZE = Path(
    "research/full_network_rebuild_20261219/cycle-145/production_fix/"
    "freeze_manifest_current_20261230_cycle145.json"
)
HISTORICAL_FREEZE = Path("research/dn_tus_preregistration_20260724/freeze_manifest.json")


def test_current_tus_engineering_freeze_matches_current_source():
    report = verify_preregistration_freeze(CURRENT_FREEZE)
    assert report["passed"] is True
    assert report["preregistration_id"] == "dn-tus-engineering-current-20261230-cycle145"


def test_historical_tus_freeze_failure_remains_visible():
    report = verify_preregistration_freeze(HISTORICAL_FREEZE)
    assert report["passed"] is False
    assert report["status"] == "failed_frozen_asset_drift"
    assert any(
        row["path"] == "src/dn_sca_tus/stimulation/mechanistic_runtime.py"
        and row["hash_matches"] is False
        for row in report["checks"]
    )
