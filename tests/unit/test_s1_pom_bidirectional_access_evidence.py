from scripts.research.build_s1_pom_bidirectional_access_evidence import build_evidence


def test_empty_dandi_001877_does_not_count_as_open_raw_data():
    payload = build_evidence()
    study = payload["formal_study"]
    assert study["asset_count"] == 0
    assert study["size_bytes"] == 0
    assert study["empty_repository"] is True
    assert study["invalid_repository"] is True
    assert study["raw_trial_data_available"] is False
    assert study["formal_parameter_fit_allowed"] is False


def test_declared_tactile_arm_is_not_somatosensory_confound_exclusion():
    payload = build_evidence()
    interpretation = payload["route_interpretation"]
    assert interpretation["tactile_input_interaction_design_declared"] is True
    assert interpretation["ultrasound_somatosensory_confound_isolated"] is False
    assert interpretation["auditory_route_isolated"] is False


def test_legacy_001200_unit_identity_conflict_remains_unresolved():
    payload = build_evidence()
    legacy = payload["legacy_DANDI_001200_audit"]
    assert legacy["file_count"] == 54
    assert legacy["subject_file_counts"] == {"BH585": 24, "BH597": 30}
    assert legacy["actual_unit_label_values"] == {"POm": 503, "S1": 13}
    assert legacy["identity_conflict"] is True
    assert legacy["per_unit_optotag_identity_available"] is False
    assert payload["evidence_gates"]["direct_DN_optimization_allowed"] is False
