from scripts.research.build_v1_deaf_direct_response_evidence import build_evidence


def test_v1_deaf_direct_response_is_auditory_isolated_but_not_dn_formal():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["CC_BY_4_0_license_verified"] is True
    assert gates["official_supplement_downloaded_and_hashed"] is True
    assert gates["supplement_MD5_matches_JATS"] is True
    assert gates["surgical_deafening_and_ABR_control_available"] is True
    assert gates["auditory_confound_excluded_for_reported_V1_design"] is True
    assert gates["somatosensory_confound_excluded"] is False
    assert gates["direct_V1_cellular_response_supported"] is True
    assert gates["animal_level_raw_records_available"] is False
    assert gates["cell_level_calcium_traces_available"] is False
    assert gates["machine_readable_numeric_tables_available"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False


def test_v1_deaf_direct_response_preserves_sparse_and_bidirectional_trends():
    evidence = build_evidence()
    aggregate = evidence["aggregate_observations"]
    assert aggregate["hSyn_deaf_pressure_series"]["animal_count"] == 7
    assert aggregate["hSyn_deaf_pressure_series"]["neuron_count_per_pressure"] == 3018
    assert aggregate["hSyn_deaf_pressure_series"]["zero_vs_450_kpa_p"] == 0.0065
    assert aggregate["visual_neuron_bidirectionality_in_deaf_mice"]["ultrasound_inhibited_subpopulation"] is True
    assert aggregate["visual_neuron_bidirectionality_in_deaf_mice"]["ultrasound_excited_subpopulation"] is True
    assert aggregate["auditory_cell_type_interaction"]["PV_positive_high_pressure_response_reduced_after_deafening"] is True
