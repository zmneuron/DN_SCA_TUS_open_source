from scripts.research.build_human_dcn_targeting_design_evidence import build_evidence


def test_human_dcn_targeting_pack_verifies_method_assets_and_design():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["preprint_metadata_verified"] is True
    assert gates["CC_BY_4_0_verified"] is True
    assert gates["official_manuscript_supplement_and_figures_retained"] is True
    assert gates["human_MNI152_skull_aware_simulation_declared"] is True
    assert gates["five_transducer_comparison_declared"] is True
    assert len(payload["transducer_comparison"]["transducers"]) == 5


def test_human_dcn_targeting_pack_preserves_navigation_sensitivity():
    payload = build_evidence()
    constraints = payload["navigation_constraints"]
    assert payload["gates"]["navigation_misalignment_sensitivity_declared"] is True
    assert constraints["simulated_transducer_shifts_mm"] == [1.0, 3.0]
    assert constraints["directions"] == ["X", "Y", "X_plus_Y"]
    assert "minimal target overlap" in constraints["three_mm_shift_effect"]
    assert "plus/minus 1 mm" in constraints["formal_gate_extension_recommended"]


def test_human_dcn_targeting_pack_rejects_figure_only_formal_acoustics():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["figure_level_transducer_metrics_available"] is True
    assert gates["machine_readable_transducer_metric_table_available"] is False
    assert gates["raw_3d_acoustic_field_available"] is False
    assert gates["raw_DN_mask_available"] is False
    assert gates["PC_mask_or_DN_PC_selectivity_available"] is False
    assert gates["hydrophone_calibration_available"] is False
    assert gates["grid_convergence_audit_available"] is False
    assert gates["formal_rat_DN_acoustic_use_allowed"] is False
    assert gates["parameter_transfer_to_rat_DN_protocol_allowed"] is False


def test_safe_fus_is_unlicensed_eeg_artifact_code_not_acoustic_data():
    payload = build_evidence()
    gates = payload["gates"]
    artifact = payload["EEG_artifact_constraints"]
    assert gates["SAFE_FUS_EEG_code_available"] is True
    assert gates["SAFE_FUS_repository_license_declared"] is False
    assert gates["SAFE_FUS_contains_acoustic_simulation_code"] is False
    assert gates["SAFE_FUS_contains_raw_EEG_data"] is False
    assert artifact["artifact_repeats_at_PRF"] is True
    assert artifact["repository_license_declared"] is False
