from scripts.research.build_s1_pom_final_access_evidence import build_evidence


def test_s1_pom_final_access_is_final_but_raw_repository_remains_closed():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["final_publication_metadata_verified"] is True
    assert gates["CC_BY_NC_ND_4_0_license_verified"] is True
    assert gates["PMC_identifier_assigned"] is True
    assert gates["PMC_open_access_package_available"] is False
    assert gates["official_supplement_downloaded_and_hashed"] is True
    assert gates["tactile_only_tFUS_only_combined_design_declared"] is True
    assert gates["cell_type_bidirectional_direction_available"] is True
    assert gates["DANDI_001877_valid_nonzero_assets_available"] is False
    assert gates["animal_level_raw_records_available"] is False
    assert gates["trial_level_spike_traces_available"] is False


def test_s1_pom_controls_do_not_overclaim_somatosensory_isolation():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["measured_temperature_method_available"] is True
    assert gates["reported_temperature_table_values_available"] is False
    assert gates["dead_rat_vibration_recording_artifact_control_available"] is True
    assert gates["biological_vibration_route_excluded"] is False
    assert gates["auditory_route_excluded"] is False
    assert gates["tFUS_generated_somatosensory_route_isolated"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["direct_DN_optimization_allowed"] is False
