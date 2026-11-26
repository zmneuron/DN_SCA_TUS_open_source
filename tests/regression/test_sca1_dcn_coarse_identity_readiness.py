import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_coarse_identity_is_visible_without_unlocking_subtype_or_tus_gates():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["sca1_dcn_coarse_identity_evidence"]
    assert evidence["identifiability"]["coarse_glutamatergic_compatible_group_available"] is True
    assert evidence["identifiability"]["coarse_gabaergic_compatible_group_available"] is True
    assert evidence["identifiability"]["three_model_subtype_mapping_identified"] is False
    assert evidence["mechanism_decision"]["disease_dn_i_no_parameter_fit_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
