from scripts.research.build_cerebellar_thermal_behavior_evidence import build_evidence


def test_cerebellar_thermal_behavior_data_remain_trend_only():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["real_CC_BY_files_downloaded_and_hash_verified"] is True
    assert gates["temperature_time_series_available"] is True
    assert gates["animal_level_behavior_rows_available"] is True
    assert gates["animal_identity_fully_paired"] is False
    assert gates["formal_local_dose_eligible"] is False
    assert gates["direct_DN_electrophysiology_available"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert payload["behavior_data"]["row_count"] == 108
    assert payload["temperature_trace"]["sample_count"] == 40
