from scripts.research.build_dn_ahp_gaba_mechanism_evidence import build_evidence


def test_cc_by_dcn_data_supports_rebound_threshold_without_tus_unlock():
    evidence = build_evidence()
    assert evidence["status"] == "cc_by_dcn_inhibition_rebound_threshold_prior_available_without_ultrasound"
    assert evidence["source"]["license"] == "CC BY 4.0"
    assert evidence["source"]["source_kind"] == "article_aggregate"
    assert evidence["mechanism_decision"]["state_dependent_rebound_threshold_supported"] is True
    assert evidence["mechanism_decision"]["tonic_gaba_identified"] is False
    assert evidence["mechanism_decision"]["direct_dn_ultrasound_response_identified"] is False
    assert evidence["mechanism_decision"]["direct_dn_optimization_allowed"] is False


def test_submaximal_inhibition_observation_is_kept_separate_from_rebound():
    evidence = build_evidence()
    row = next(
        row for row in evidence["aggregate_observations"]
        if row["observation_id"] == "extracellular_graded_inhibition_no_rebound"
    )
    assert row["rebound_detected"] is False
    assert row["n"] == 11
