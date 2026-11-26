from scripts.research.audit_sca_dn_tus_state_bridge import build_gate, render_requirements


def test_bridge_gate_blocks_legacy_single_inhibitory_class_states():
    payload = build_gate()
    assert payload["status"] == "blocked_incompatible_disease_and_dn_tus_scaffolds"
    assert payload["bridge_gates"]["all_states_have_three_dn_classes"] is False
    assert payload["bridge_gates"]["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert payload["bridge_gates"]["state_dependent_tus_efficacy_testing_allowed"] is False


def test_bridge_gate_requires_both_inhibitory_subtypes():
    payload = build_gate()
    for state in payload["state_models"]:
        assert "dn_inhibitory_local" in state["missing_required_dn_classes"]
        assert "dn_inhibitory_nucleo_olivary" in state["missing_required_dn_classes"]
        assert state["protocol_cell_assets_supported"] is False


def test_partial_normal_subtype_identity_evidence_cannot_open_bridge():
    payload = build_gate()
    evidence = payload["subtype_evidence"]
    assert evidence["dn_i_no_identity_prior_available"] is True
    assert evidence["dn_i_no_projection_identity_formally_verified"] is False
    assert evidence["dn_i_local_unique_identity_prior_available"] is False
    assert evidence["disease_subtype_parameter_fit_allowed"] is False
    assert payload["bridge_gates"]["normal_dn_i_no_identity_prior_sufficient_for_bridge"] is False
    assert payload["bridge_gates"]["normal_dn_i_local_identity_sufficient_for_bridge"] is False
    assert payload["bridge_gates"]["disease_subtype_priors_available"] is False


def test_normal_pc_dcn_raw_timing_constraint_cannot_open_disease_bridge():
    payload = build_gate()
    evidence = payload["disease_gap_evidence"]
    assert evidence["normal_pc_dcn_time_scale_constraint_available"] is True
    assert evidence["normal_pc_dcn_amplitude_calibration_allowed"] is False
    assert evidence["disease_joint_pc_dn_constraint_available"] is False
    assert evidence["verified_identity_resolved_sca_dn_inhibitory_subtype_dataset_count"] == 0
    assert payload["bridge_gates"]["disease_joint_pc_dn_constraint_available"] is False


def test_failed_pc_dcn_dynamic_timing_probe_adds_bridge_blocker():
    payload = build_gate()
    audit = payload["pc_dcn_timing_implementation_audit"]
    assert audit["static_sign_and_delay_compatible"] is True
    assert audit["dynamic_0_5ms_compatibility_demonstrated"] is False
    assert audit["parameter_retuning_allowed"] is False
    assert payload["bridge_gates"]["normal_pc_dcn_dynamic_timing_compatibility"] is False


def test_bridge_gate_forbids_parameter_copying_and_direct_protocol_application():
    payload = build_gate()
    forbidden = " ".join(payload["forbidden_actions"])
    assert "directly to legacy single-DN_I" in forbidden
    assert "Copy legacy DN_I parameters" in forbidden
    assert "Promote a formal" in forbidden


def test_bridge_requirements_document_preserves_promotion_boundary():
    text = render_requirements(build_gate())
    assert "State-dependent DN-TUS mechanism simulation is blocked" in text
    assert "hypothesis-only" in text
    assert "would not establish SCA efficacy" in text
