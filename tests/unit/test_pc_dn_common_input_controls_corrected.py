from scripts.research.audit_pc_dn_common_input_controls_corrected import build_audit


def test_corrected_controls_use_authoritative_duration_and_fail_specificity():
    audit = build_audit()
    assert audit["status"] == "failed_signed_specificity_time_and_topology_indistinguishable"
    assert audit["input_validity"]["duration_matches"] is True
    assert audit["input_validity"]["valid_for_scientific_inference"] is True
    failure = audit["corrected_failure_characterization"]
    assert failure["observed_indistinguishable_from_zero"] is True
    assert failure["indistinguishable_from_independent_time_shift"] is True
    assert failure["indistinguishable_from_permuted_topology"] is True
    assert audit["model_decision"]["formal_candidate_promotion_allowed"] is False
