from scripts.research.build_sca1_disease_state_evidence import build_evidence


def test_public_sca1_counts_constrain_direction_without_dn_or_tus_claims():
    evidence = build_evidence()
    assert evidence["status"] == "public_sca1_cerebellum_expression_prior_available_without_dn_resolution_or_tus"
    assert evidence["source"]["biological_replicates"] == {"SCA1_KI": 3, "wild_type": 3}
    assert evidence["source"]["dn_cn_resolved"] is False
    assert evidence["mechanism_decision"]["sca1_cerebellum_disease_state_direction_available"] is True
    assert evidence["mechanism_decision"]["functional_current_change_identified"] is False
    assert evidence["mechanism_decision"]["state_dependent_tus_mechanism_matrix_allowed"] is False


def test_prespecified_panel_reports_no_bh_significant_gene():
    evidence = build_evidence()
    summaries = evidence["analysis"]["family_summaries"]
    assert all(not row["genes_with_panel_bh_q_at_most_0_05"] for row in summaries)
    ahp = next(row for row in summaries if row["family"] == "ahp_adaptation")
    assert ahp["negative_gene_count"] > ahp["positive_gene_count"]
