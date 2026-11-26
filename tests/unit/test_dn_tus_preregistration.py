from pathlib import Path

from dn_sca_tus.preregistration import verify_preregistration_freeze


def test_current_dn_tus_preregistration_freeze_passes():
    report = verify_preregistration_freeze(
        Path("research/dn_tus_preregistration_20260724/freeze_manifest.json")
    )
    assert report["passed"]
    assert report["status"] == "passed"
