from scripts.research.build_cerebellar_cortex_dcn_2026_evidence import build_evidence


def test_cerebellar_cortex_dcn_2026_evidence_remains_non_dn_and_nonformal():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["official_supplement_downloaded_and_hashed"] is True
    assert gates["cerebellar_cortex_vs_DCN_competition_available"] is True
    assert gates["mechanosensitive_blockade_direction_available"] is True
    assert gates["open_trial_or_animal_level_raw_data_available"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["auditory_somatosensory_confound_excluded"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert payload["supplementary_material"]["page_count"] == 9
    assert payload["supersedes"]["previous_value"] is False
    assert payload["supersedes"]["current_value"] is True
