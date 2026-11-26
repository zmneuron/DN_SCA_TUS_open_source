import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_common_input_failure_is_registered_in_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["pc_dn_common_input_control_audit"]
    assert audit["status"] == "invalid_control_duration_mismatch"
    corrected = readiness["corrected_pc_dn_common_input_control_audit"]
    assert corrected["status"] == "failed_signed_specificity_time_and_topology_indistinguishable"
    assert corrected["input_validity"]["valid_for_scientific_inference"] is True
    assert corrected["model_decision"]["connection_specific_pc_dn_effect_demonstrated"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert any("both null models" in blocker for blocker in readiness["blockers"])
