from scripts.research.build_cerebellar_figure_trend_evidence import build_evidence


def test_cerebellar_figure_trends_remain_aggregate_and_nonformal():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["official_main_figures_downloaded_and_hashed"] is True
    assert gates["remote_response_type_counts_available"] is True
    assert gates["mechanosensitive_target_competition_direction_available"] is True
    assert gates["acute_4_AP_seizure_suppression_trend_available"] is True
    assert gates["open_trial_or_animal_level_raw_data_available"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["auditory_somatosensory_confound_excluded"] is False
    assert gates["normal_health_cost_gate_available"] is False
    assert gates["SCA_efficacy_evidence_available"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert payload["extraction_policy"]["curve_digitization_allowed"] is False
    assert payload["extraction_policy"]["pseudo_animal_records_allowed"] is False


def test_cerebellar_figure_trends_encode_reported_counts_and_state_boundary():
    payload = build_evidence()
    figures = {item["figure"]: item for item in payload["figure_observations"]}
    assert figures[3]["observations"]["response_type_counts"] == {
        "EXC": 47,
        "INH": 5,
        "PIR": 10,
    }
    assert figures[4]["observations"]["mechanosensitive_blockade"][3] == {
        "target": "DCN",
        "protocol": "HFUS",
        "direction": "no_significant_change_after_GsMTx4",
        "significance": "ns",
    }
    assert figures[7]["observations"]["model"] == "acute_4_AP_epileptiform_activity_not_SCA"
