import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_full_network_timing_audit_is_registered_as_non_rescuing_evidence():
    path = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json"
    payload = json.loads(path.read_text())
    assert payload["status"] == "passed_event_locked_timing_but_signed_pc_dn_incompatible"
    assert payload["model_decision"]["signed_normal_pc_to_dn_inhibitory_timing_compatible"] is False
    assert payload["model_decision"]["state_dependent_tus_testing_allowed"] is False


def test_existing_readiness_remains_blocked():
    path = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
    payload = json.loads(path.read_text())
    assert payload["formal_candidate_ready"] is False
    assert payload["direct_dn_optimization_allowed"] is False
    assert payload["sca_tus_efficacy_testing_allowed"] is False
