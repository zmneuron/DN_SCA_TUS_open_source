from scripts.research.build_mouse_biphasic_and_deaf_control_evidence import build_evidence


def test_v32_retains_biphasic_and_deaf_mouse_trends_without_dn_unlock():
    payload = build_evidence()
    gates = payload["evidence_gates"]
    assert gates["animal_biphasic_timing_trend_available"] is True
    assert gates["auditory_abolished_direct_cortical_trend_available"] is True
    assert gates["auditory_route_globally_excluded"] is False
    assert gates["somatosensory_route_excluded"] is False
    assert gates["direct_DN_response_identified"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_openneuro_license_conflict_blocks_formal_raw_fit():
    payload = build_evidence()
    evidence = payload["openneuro_biphasic_evidence"]
    assert evidence["participant_count"] == 20
    assert evidence["cohort_counts"] == {"Light + tDUS": 7, "Light Only": 7, "US Only": 6}
    assert evidence["license_conflict"] is True
    assert evidence["formal_raw_data_use_allowed"] is False
    assert payload["evidence_gates"]["formal_raw_parameter_fit_allowed"] is False


def test_deaf_mouse_study_is_request_only_and_non_dn():
    payload = build_evidence()
    evidence = payload["deaf_mouse_V1_evidence"]
    assert evidence["publication_date"] == "2026-03-19"
    assert evidence["auditory_abolished_design"] is True
    assert evidence["somatosensory_control_present"] is False
    assert evidence["DN_recording_present"] is False
    assert evidence["open_raw_data_available"] is False
    assert evidence["parameter_fit_allowed"] is False
