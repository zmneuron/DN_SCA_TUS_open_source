from scripts.research.build_ratlas_crossmodal_pc_proxy import build_audit


def test_ratlas_crossmodal_geometry_and_pc_region_proxy_are_verified():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["ratlas_file_license_resolved"] is True
    assert gates["research_crossmodal_mri_microct_geometry_available"] is True
    assert gates["research_pc_offtarget_region_proxy_available"] is True
    assert payload["common_grid"]["passed"] is True
    assert payload["pc_region_proxy"]["label_ids"] == [4, 5]
    assert payload["pc_region_proxy"]["voxel_count"] == 522623
    assert payload["failures"] == []


def test_ratlas_geometry_does_not_claim_hu_dn_or_purkinje_resolution():
    payload = build_audit()
    gates = payload["gates"]
    assert payload["article_method_checks"]["no_hu_calibration_phantom_declared"] is True
    assert gates["subject_level_paired_ct_mri_files_available"] is False
    assert gates["hounsfield_calibrated_ct_available"] is False
    assert gates["acoustic_material_mapping_available"] is False
    assert gates["explicit_purkinje_cell_layer_mask_available"] is False
    assert gates["explicit_ratlas_dn_mask_available"] is False
    assert gates["validated_fischer_to_ratlas_transform_available"] is False
    assert gates["formal_registered_dn_pc_masks_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
