import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_open_human_auditory_control_data_strengthens_blocker_without_promotion():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["direct_vs_sensory_control_evidence"]
    assert evidence["evidence_gates"]["open_human_direct_vs_auditory_dataset_count"] == 1
    assert evidence["evidence_gates"]["open_direct_dn_ultrasound_dataset_count"] == 0
    assert evidence["evidence_gates"]["open_trial_level_somatosensory_only_result_dataset_count"] == 0
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    assert any("open paired human TUS dataset" in blocker for blocker in readiness["blockers"])
