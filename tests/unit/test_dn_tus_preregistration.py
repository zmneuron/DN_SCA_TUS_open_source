from pathlib import Path

from dn_sca_tus.preregistration import verify_preregistration_freeze


CURRENT_FREEZE = Path(
    "research/full_network_rebuild_20261219/cycle-146/mechanistic_orchestrator_01/"
    "freeze_manifest_current_20261230_cycle146.json"
)
HISTORICAL_FREEZE = Path("research/dn_tus_preregistration_20260724/freeze_manifest.json")


def test_current_dn_tus_preregistration_freeze_passes():
    report = verify_preregistration_freeze(CURRENT_FREEZE)
    assert report["passed"] is True
    assert report["preregistration_id"] == "dn-tus-engineering-current-20261230-cycle146"


def test_historical_dn_tus_preregistration_drift_remains_explicit():
    report = verify_preregistration_freeze(HISTORICAL_FREEZE)
    assert report["passed"] is False
    assert report["status"] == "failed_frozen_asset_drift"
    assert any(
        row["path"] == "src/dn_sca_tus/stimulation/mechanistic_runtime.py"
        and row["hash_matches"] is False
        for row in report["checks"]
    )
