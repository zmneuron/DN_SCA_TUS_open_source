import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_failed_timing_probe_is_a_readiness_blocker():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["pc_dcn_timing_implementation_audit"]
    assert audit["primary_gate_passed"] is False
    assert audit["model_decision"]["dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert any("PC-to-DN_E timing probe failed" in blocker for blocker in readiness["blockers"])


def test_identifiability_separates_source_timing_from_model_compatibility():
    payload = json.loads(
        (ROOT / "research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json").read_text()
    )
    timing = payload["pc_dn_network_identifiability"]
    assert timing["normal_pc_to_dn_inhibitory_time_scale_identified"] is True
    assert timing["frozen_model_dynamic_0_5ms_compatibility_demonstrated"] is False
    assert timing["ultrasound_route_identified"] is False
