from scripts.research.build_rat_skull_sonogenetic_acoustic_evidence import build_evidence


def test_v35_constrains_safety_without_creating_formal_field():
    payload = build_evidence()
    assert payload["acoustic_calibration"]["fresh_rat_skull_calibration_declared"] is True
    assert payload["acoustic_calibration"]["raw_pressure_matrix_public"] is False
    assert payload["safety_trends"]["maximum_MI"] == 0.35
    assert payload["safety_trends"]["water_tank_measured_temperature_rise_C"]["0.35_MPa"] == 0.2
    assert payload["evidence_gates"]["formal_registered_DN_acoustic_field_available"] is False


def test_v35_engineered_hippocampal_effect_is_not_native_dn():
    payload = build_evidence()
    assert payload["article"]["target"] == "hippocampus"
    assert payload["article"]["DN_recording"] is False
    assert payload["article"]["native_DN_cell_response"] is False
    assert payload["evidence_gates"]["native_direct_DN_response_identified"] is False
    assert payload["evidence_gates"]["direct_DN_optimization_allowed"] is False


def test_v35_artifact_controls_do_not_exclude_sensory_routes():
    payload = build_evidence()
    controls = payload["artifact_controls"]
    assert controls["electrical_trigger_artifact_constrained"] is True
    assert controls["auditory_route_excluded"] is False
    assert controls["somatosensory_route_excluded"] is False
    assert payload["repository_access_audit"]["verified_raw_repository_count"] == 0
