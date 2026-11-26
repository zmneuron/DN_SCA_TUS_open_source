from scripts.research.build_sca1_dcn_cell_resolved_access_evidence import build_evidence


def test_table_s1_and_full_h5ad_are_available_without_functional_inference():
    evidence = build_evidence()
    assert evidence["status"] == "sca1_dcn_cell_resolved_matrix_downloaded_raw_counts_verified"
    assert evidence["source"]["published_table_s1_dcn_nuclei_columns"] == {
        "wild_type_column": 590,
        "sca1_column": 1887,
        "genotype_specific_composition_use_allowed": False,
    }
    assert evidence["source"]["mouse_ages_weeks"] == [5, 12, 18, 24, 30]
    assert evidence["quality_checks"]["table_s1_hash_verified"] is True
    assert evidence["source"]["expression_matrix_downloaded"] is True
    assert evidence["quality_checks"]["animal_level_expression_available"] is True
    assert evidence["quality_checks"]["table_s1_mouse_cluster_count_columns_reliable"] is False
    assert evidence["mechanism_decision"]["dcn_disease_state_expression_direction_available"] is True
    assert evidence["mechanism_decision"]["state_dependent_tus_mechanism_matrix_allowed"] is False


def test_full_expression_matrix_access_remains_fail_closed_for_tus():
    evidence = build_evidence()
    assert evidence["access_audit"]["partial_download_retained"] is False
    assert evidence["access_audit"]["gzip_integrity_verified"] is True
    assert evidence["source"]["expression_matrix_downloaded"] is True
    assert evidence["mechanism_decision"]["direct_dn_ultrasound_response_identified"] is False
