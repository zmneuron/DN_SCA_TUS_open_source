from scripts.research.build_sca1_dcn_celltype_trend_evidence import build_evidence


def test_v26_preserves_age_dependent_direction_reversals_and_fail_closed_gates():
    evidence = build_evidence()
    decision = evidence["mechanism_decision"]
    assert evidence["status"] == (
        "restricted_publisher_sca1_dcn_age_dependent_expression_trends_available_without_animal_pseudobulk_or_tus"
    )
    reversals = set(evidence["analysis"]["strict_signal_direction_reversal_genes"])
    assert {"Gabrb2", "Kcnn2"}.issubset(reversals)
    assert decision["age_dependent_direction_reversal_supported"] is True
    assert decision["single_shared_sca_parameter_direction_supported"] is False
    assert decision["animal_pseudobulk_replication_available"] is False
    assert decision["direct_dn_ultrasound_response_identified"] is False
    assert decision["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert decision["sca_tus_efficacy_testing_allowed"] is False
    assert decision["formal_candidate_promotion_allowed"] is False
