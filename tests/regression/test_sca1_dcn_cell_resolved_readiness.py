import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v25_dcn_dataset_presence_does_not_unlock_disease_tus_testing():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["sca1_dcn_cell_resolved_access_evidence"]
    assert evidence["mechanism_decision"]["dcn_disease_state_dataset_confirmed"] is True
    assert evidence["source"]["expression_matrix_downloaded"] is True
    assert evidence["mechanism_decision"]["dcn_disease_state_expression_direction_available"] is True
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
