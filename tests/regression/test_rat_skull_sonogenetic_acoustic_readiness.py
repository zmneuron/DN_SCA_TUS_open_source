import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v35_acoustic_safety_trends_are_visible_without_formal_field():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["rat_skull_sonogenetic_acoustic_evidence"]
    assert evidence["acoustic_calibration"]["fresh_rat_skull_calibration_declared"] is True
    assert evidence["safety_trends"]["maximum_MI"] == 0.35
    assert evidence["repository_access_audit"]["verified_raw_repository_count"] == 0
    assert evidence["evidence_gates"]["formal_registered_DN_acoustic_field_available"] is False
    assert evidence["evidence_gates"]["native_direct_DN_response_identified"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
