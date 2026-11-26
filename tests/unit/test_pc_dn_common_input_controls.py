from scripts.research.audit_pc_dn_common_input_controls import build_audit


def test_common_input_controls_preserve_failed_signed_mechanism():
    audit = build_audit()
    assert audit["status"] == "invalid_control_duration_mismatch"
    assert audit["input_validity"]["duration_matches"] is False
    assert audit["input_validity"]["valid_for_scientific_inference"] is False
    assert audit["frozen_gate_result"]["all_signed_requirements_pass"] is False
    failure = audit["failure_characterization"]
    assert failure["independent_timing_null_rejected_in_positive_direction"] is True
    assert failure["actual_topology_indistinguishable_from_permuted_topology"] is True
    decision = audit["model_decision"]
    assert decision["connection_specific_pc_dn_effect_demonstrated"] is False
    assert decision["direct_dn_optimization_allowed"] is False
    assert decision["parameter_retuning_allowed"] is False
