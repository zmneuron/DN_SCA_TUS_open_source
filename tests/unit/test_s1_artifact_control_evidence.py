from scripts.research.build_s1_artifact_control_evidence import build_evidence


def test_artifact_controls_support_competitor_not_direct_dn():
    payload = build_evidence()
    competition = payload["mechanism_competition"]
    assert competition["target_local_neuromodulation_supported_by_S1_study"] is False
    assert competition["non_specific_vibration_or_auditory_route_supported"] is True
    assert competition["generic_tail_somatosensory_route_supported"] is False
    assert competition["auditory_route_isolated"] is False
    assert payload["evidence_gates"]["direct_DN_optimization_allowed"] is False


def test_exact_repository_searches_do_not_create_raw_evidence():
    payload = build_evidence()
    audit = payload["repository_access_audit"]
    assert audit["successful_exact_search_count"] >= 6
    assert audit["verified_target_raw_repository_count"] == 0
    assert audit["public_trial_level_raw_data_available"] is False
    assert audit["figshare_access_failure_is_not_evidence_of_absence"] is True


def test_peer_reviewed_control_study_has_no_dn_or_route_isolation():
    payload = build_evidence()
    study = payload["peer_reviewed_2026_motor_cortex_control_study"]
    assert study["visual_cortex_control_declared"] is True
    assert study["electrode_holding_bar_control_declared"] is True
    assert study["bar_control_no_significant_effect"] is True
    assert study["DN_recording"] is False
    assert study["auditory_matched_or_abolished_control"] is False


def test_publisher_open_access_metadata_is_not_raw_trace_access():
    payload = build_evidence()
    publisher = payload["publisher_access_audit"]["2026_motor"]
    assert publisher["open_access_article"] is True
    assert publisher["license"].endswith("by-nc/4.0/")
    assert publisher["payload_scope"].startswith("publisher coredata only")
    assert publisher["raw_trace_link_declared"] is False
    assert publisher["data_availability_statement_retrieved"] is False
