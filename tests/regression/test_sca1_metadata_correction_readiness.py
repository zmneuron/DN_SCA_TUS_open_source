import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_metadata_correction_is_visible_without_unlocking_tus():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["sca1_metadata_correction_evidence"]
    assert evidence["mechanism_decision"]["animal_pseudobulk_primary_mapping_resolved"] is True
    assert evidence["mechanism_decision"]["table_s1_count_composition_claim_allowed"] is False
    assert evidence["mechanism_decision"]["published_strict_expression_direction_supported_as_trend"] is True
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
