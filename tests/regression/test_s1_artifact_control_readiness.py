import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_s1_artifact_competitor_is_visible_and_keeps_dn_gate_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["s1_artifact_control_evidence"]
    assert evidence["mechanism_competition"]["non_specific_vibration_or_auditory_route_supported"] is True
    assert evidence["repository_access_audit"]["verified_target_raw_repository_count"] == 0
    assert evidence["evidence_gates"]["direct_DN_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
