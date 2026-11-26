from scripts.research.build_sca1_metadata_correction_evidence import build_evidence


def test_author_correction_resolves_primary_mapping_but_invalidates_table_counts():
    evidence = build_evidence()
    mapping = evidence["mapping_decision"]
    counts = evidence["count_table_audit"]
    directions = evidence["published_direction_audit"]
    assert mapping["author_corrected_h5ad_mapping_preferred"] is True
    assert mapping["corrected_batches"] == ["5822", "58231"]
    assert mapping["correction"] == {"5822": "WT", "58231": "SCA1"}
    assert counts["table_s1_mouse_cluster_count_columns_reliable"] is False
    assert counts["dcn_h5_counts"] == {"WT": 1915, "SCA1": 598}
    assert counts["dcn_table_s1_counts"] == {"WT_column": 590, "SCA1_column": 1887}
    assert directions["publisher_strict_count"] == 7
    assert directions["publisher_strict_direction_concordant_count"] == 7
    assert evidence["mechanism_decision"]["functional_current_change_identified"] is False
    assert evidence["mechanism_decision"]["state_dependent_tus_mechanism_matrix_allowed"] is False
