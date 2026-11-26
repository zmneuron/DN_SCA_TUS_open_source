import hashlib
import stat

from scripts.research.build_sca_dn_subtype_gap_evidence import (
    DEFAULT_OUTPUT,
    PAIR_OUTPUT,
    ROOT,
    SESSION_OUTPUT,
    build_evidence,
)


def test_cc0_pc_dcn_reanalysis_recovers_direction_without_overclaiming():
    payload, pairs, sessions = build_evidence()
    evidence = payload["normal_pc_dcn_raw_evidence"]
    assert evidence["session_count"] == 4
    assert evidence["presynaptic_pc_dcn_pair_count"] == 24
    assert evidence["negative_short_latency_pair_count"] == 18
    assert evidence["negative_short_latency_pair_fraction"] == 0.75
    assert evidence["all_session_median_directions_negative"] is True
    assert evidence["ultrasound_exposure"] is False
    assert len(pairs) == 24
    assert len(sessions) == 4


def test_source_defined_reanalysis_is_not_mislabelled_as_preregistered():
    payload, _pairs, _sessions = build_evidence()
    analysis = payload["normal_pc_dcn_raw_evidence"]["source_defined_reanalysis"]
    assert analysis["connection_window_ms"] == [0, 5]
    assert analysis["preregistered_before_original_data_collection"] is False
    assert analysis["used_for_model_parameter_tuning"] is False
    assert analysis["result_scope"] == "direction_and_time_scale_only"


def test_sca_cortex_and_aggregate_candidates_cannot_supply_dn_subtype_parameters():
    payload, _pairs, _sessions = build_evidence()
    rejected = payload["rejected_datasets"][0]
    assert rejected["accession"] == "GSE246183"
    assert rejected["dn_subtype_parameter_fit_allowed"] is False
    assert "cerebellar cortex" in rejected["reason"]
    assert all(candidate["subtype_resolved"] is False for candidate in payload["disease_and_subtype_candidates"])


def test_v12_gate_remains_fail_closed():
    payload, _pairs, _sessions = build_evidence()
    gates = payload["evidence_gates"]
    assert gates["normal_pc_dcn_time_scale_constraint_available"] is True
    assert gates["normal_pc_dcn_amplitude_calibration_allowed"] is False
    assert gates["disease_joint_pc_dn_constraint_available"] is False
    assert gates["normal_v2_sca_bridge_build_allowed"] is False
    assert gates["direct_dn_tus_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_v12_sources_and_analysis_code_are_hashed():
    payload, _pairs, _sessions = build_evidence()
    for relative_path, expected_hash in payload["source_hashes"].items():
        path = ROOT / relative_path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_hash
    code = ROOT / payload["analysis_code"]["path"]
    assert hashlib.sha256(code.read_bytes()).hexdigest() == payload["analysis_code"]["sha256"]
    for path in (DEFAULT_OUTPUT, PAIR_OUTPUT, SESSION_OUTPUT):
        assert stat.S_IMODE(path.stat().st_mode) == 0o444
