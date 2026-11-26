import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_animal_cortical_psd_trend_is_registered_without_direct_dn_promotion():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["animal_obus_psd_evidence"]
    assert evidence["source"]["complete_recording_triplet_count"] == 33
    assert evidence["source"]["time_domain_lfp_available"] is False
    assert evidence["published_control_audit"]["control_evidence_status"] == "aggregate_paper_only"
    assert evidence["mechanism_decision"]["direct_dn_response_demonstrated"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    assert any("Open CC0 mouse cortical OBUS PSD files" in blocker for blocker in readiness["blockers"])
