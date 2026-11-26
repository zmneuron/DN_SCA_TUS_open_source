import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_readiness_embeds_v12_constraint_and_preserves_all_stops():
    payload = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    gap = payload["sca_dn_subtype_gap_evidence"]
    assert gap["normal_pc_dcn_raw_evidence"]["negative_short_latency_pair_count"] == 18
    assert payload["formal_candidate_ready"] is False
    assert payload["direct_dn_optimization_allowed"] is False
    assert payload["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert payload["sca_tus_efficacy_testing_allowed"] is False
    blockers = " ".join(payload["blockers"])
    assert "normal anesthetized-rat PC-DCN" in blockers
    assert "No identity-resolved SCA DN_I_NO/DN_I_local" in blockers


def test_identifiability_limits_v12_to_normal_network_time_scale():
    payload = json.loads(
        (ROOT / "research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json").read_text()
    )
    constraint = payload["pc_dn_network_identifiability"]
    assert constraint["normal_pc_to_dn_inhibitory_time_scale_identified"] is True
    assert constraint["pc_to_dn_amplitude_calibration_allowed"] is False
    assert constraint["disease_joint_pc_dn_identified"] is False
    assert constraint["ultrasound_route_identified"] is False
