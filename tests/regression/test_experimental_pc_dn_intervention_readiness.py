import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_experimental_aggregate_evidence_is_registered_without_formal_unlock():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["experimental_pc_dn_intervention_evidence"]
    assert evidence["aggregate_evidence_gates"]["experimental_pc_activation_suppresses_cn_supported"] is True
    assert evidence["aggregate_evidence_gates"]["open_trial_level_pc_dn_dataset_count"] == 0
    assert evidence["model_decision"]["raw_parameter_fit_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    assert any("no open trial-level spike/event dataset" in blocker for blocker in readiness["blockers"])
