import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_local_dose_asset_registry_gate_is_visible_in_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    audit = readiness["local_dose_asset_registry_audit"]
    assert audit["gates"]["unregistered_mismatched_or_nonreusable_assets_rejected"] is True
    assert audit["gates"]["closed_formal_acoustic_audit_rejected_by_importer"] is True
    assert audit["gates"]["current_verified_formal_local_dose_asset_registry_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
