from scripts.research.build_sca_state_hypothesis_contract import build_contract


def test_state_contract_forbids_adaptive_tuning_and_formal_claims():
    payload = build_contract()
    assert payload["selection_policy"]["adaptive_parameter_search_allowed"] is False
    assert payload["selection_policy"]["outcome_guided_retuning_allowed"] is False
    assert all(value is False for value in payload["formal_permissions"].values())


def test_pause_prone_state_uses_direction_only_single_competitor():
    payload = build_contract()
    state = payload["states"]["pause_prone_sca1"]
    assert state["required_directions_vs_normal"]["isi_25_percent"] == "increase"
    assert state["sim_param_overrides"] == {
        "w__purkinje_to_dn_excitatory_glutamatergic": -1.2,
    }
    assert payload["open_data_targets"]["sca1"]["animal_level_inference_allowed"] is False


def test_regularized_state_preserves_historical_open_data_classification():
    payload = build_contract()
    assert payload["open_data_targets"]["historical_sca_classification"] == "closer_to_nondegenerative_regularized_ataxia_signature"
    assert payload["states"]["regularized_rhythmic_ataxia"]["required_directions_vs_normal"]["cv2"] == "decrease"
