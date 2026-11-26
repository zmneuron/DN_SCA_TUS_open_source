import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_non_dn_piezo2_mechanism_competitor_does_not_unlock_formal_dn_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["direct_cellular_mechanism_evidence"]
    assert evidence["mechanism_decision"]["piezo2_dependent_peripheral_fus_excitation_supported"] is True
    assert evidence["mechanism_decision"]["direct_dn_fast_excitation_identified"] is False
    assert evidence["mechanism_decision"]["raw_dn_parameter_fit_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    assert any("Open CC-BY peripheral-neuron data" in blocker for blocker in readiness["blockers"])
