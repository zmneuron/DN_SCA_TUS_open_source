import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v22_evidence_is_present_in_hypothesis_readiness_and_stays_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["dn_intrinsic_mechanism_evidence"]
    assert evidence["mechanism_decision"]["pc_synchrony_dependent_dcn_inhibition_supported"] is True
    assert evidence["mechanism_decision"]["direct_dn_ultrasound_response_identified"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
