import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_lcn_version_refresh_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["lcn_version_repository_refresh_evidence"]
    assert evidence["gates"]["dual_preprint_versions_verified"] is True
    assert evidence["gates"]["formal_publication_found"] is False
    assert evidence["gates"]["verified_open_raw_EEG_repository_count"] == 0
    assert evidence["gates"]["direct_LCN_or_DN_recording_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
