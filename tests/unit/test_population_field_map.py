import pytest

from dn_sca_tus.full_network import PopulationFieldRecord, population_field_map_gate


def _row(target, label="synthetic", opt_in=True):
    return PopulationFieldRecord(
        "direct_lcn", target, 500.0, 480.0, 1000.0, 0.5, 0.8,
        f"field/{target}.h5", "individual_mri_ct", "a" * 64,
        label, True, True, True, True, True, opt_in,
    )


def test_empty_field_map_is_blocked_and_never_admitted():
    result = population_field_map_gate([], route="direct_lcn")
    assert result["status"] == "blocked_missing_population_field_map"
    assert result["parameter_admission_allowed"] is False
    assert result["runner_integration_allowed"] is False


def test_complete_synthetic_field_map_is_metadata_only():
    rows = [_row(target) for target in ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")]
    result = population_field_map_gate(rows, route="direct_lcn")
    assert result["coordinator_review_ready"] is True
    assert result["evidence_level"] == "metadata_only"
    assert result["automatic_activation"] is False


def test_incomplete_target_coverage_is_blocked():
    rows = [_row("Lat_E_L")]
    result = population_field_map_gate(rows, route="direct_lcn")
    assert result["checks"]["required_targets_present"] is False
    assert result["coordinator_review_ready"] is False


def test_duplicate_target_is_rejected_by_record_gate():
    with pytest.raises(ValueError, match="field-map target"):
        PopulationFieldRecord(
            "direct_lcn", "MF_L", 500.0, 480.0, 1000.0, 0.5, 0.8,
            "field/mf.h5", "individual_mri_ct", "a" * 64,
        )


def test_unverified_real_field_map_is_blocked():
    rows = [_row(target, label="animal", opt_in=False) for target in
            ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")]
    rows[1] = PopulationFieldRecord(
        rows[1].route, rows[1].target_population, rows[1].pressure_pa,
        rows[1].carrier_frequency_khz, rows[1].pulse_repetition_hz,
        rows[1].duty_cycle, rows[1].spatial_coverage_fraction,
        rows[1].field_locator, rows[1].registration_method, rows[1].source_sha256,
        "animal", False, True, True, True, True, False,
    )
    result = population_field_map_gate(rows, route="direct_lcn")
    assert result["checks"]["target_coverage_verified"] is False
    assert result["coordinator_review_ready"] is False
