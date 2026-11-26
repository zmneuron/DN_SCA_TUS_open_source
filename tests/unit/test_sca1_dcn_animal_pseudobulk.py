from scripts.research.build_sca1_dcn_animal_pseudobulk_evidence import build_evidence


def test_animal_pseudobulk_preserves_metadata_conflict_and_fail_closed_boundary():
    evidence = build_evidence()
    assert evidence["source"]["raw_counts_verified"] is True
    assert evidence["source"]["statistical_unit"] == "animal batch"
    assert evidence["quality_audit"]["animal_count"] == 30
    assert evidence["quality_audit"]["metadata_genotype_conflict_batches"] == ["5822", "58231"]
    assert evidence["analysis"]["primary_bh_q_le_0_05_count"] == 0
    assert evidence["analysis"]["reversal_validation"]["Gabrb2"]["animal_level_direction_reversal_observed"] is True
    assert evidence["analysis"]["reversal_validation"]["Kcnn2"]["animal_level_direction_reversal_observed"] is True
    assert evidence["mechanism_decision"]["animal_pseudobulk_replication_available"] is True
    assert evidence["mechanism_decision"]["primary_mapping_resolved_by_author_notebook"] is True
    assert evidence["mechanism_decision"]["table_s1_mapping_inference_allowed"] is False
    assert evidence["mechanism_decision"]["functional_current_change_identified"] is False
    assert evidence["mechanism_decision"]["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert evidence["mechanism_decision"]["formal_candidate_promotion_allowed"] is False
