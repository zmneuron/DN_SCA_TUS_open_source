from scripts.research.build_sca1_dcn_coarse_identity_evidence import build_evidence


def test_coarse_identity_groups_are_available_without_model_subtype_mapping():
    evidence = build_evidence()
    audit = evidence["quality_audit"]
    identity = evidence["identifiability"]
    decision = evidence["mechanism_decision"]
    assert audit["dcn_nucleus_count"] == 2513
    assert audit["animal_count"] == 30
    assert audit["missing_marker_genes"] == []
    assert audit["pan_neuronal_positive_fraction"] == 1.0
    assert evidence["analysis"]["bh_q_le_0_05_count"] == 0
    assert identity["coarse_glutamatergic_compatible_group_available"] is True
    assert identity["coarse_gabaergic_compatible_group_available"] is True
    assert identity["projection_verified_dn_e_available"] is False
    assert identity["projection_verified_dn_i_local_available"] is False
    assert identity["projection_verified_dn_i_no_available"] is False
    assert identity["three_model_subtype_mapping_identified"] is False
    assert identity["dropout_prevents_negative_marker_identity"] is True
    assert decision["disease_dn_e_parameter_fit_allowed"] is False
    assert decision["state_dependent_tus_mechanism_matrix_allowed"] is False


def test_coarse_marker_assignments_sum_to_all_dcn_nuclei():
    evidence = build_evidence()
    assert sum(evidence["quality_audit"]["category_counts"].values()) == 2513
