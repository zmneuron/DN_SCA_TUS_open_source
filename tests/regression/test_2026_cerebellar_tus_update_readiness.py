import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_2026_cerebellar_tus_update_is_visible_and_keeps_direct_dn_gate_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["cerebellar_tus_2026_update_evidence"]
    assert evidence["mechanism_decision"]["cerebellar_cortex_route_required_as_competitor"] is True
    assert evidence["mechanism_decision"]["direct_dn_ultrasound_response_identified"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
