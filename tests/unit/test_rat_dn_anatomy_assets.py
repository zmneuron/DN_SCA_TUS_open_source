from scripts.research.build_rat_dn_anatomy_assets import build_audit


def test_fischer344_deep_cerebellar_nuclei_assets_are_machine_verified():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["source_licenses_verified"] is True
    assert gates["selected_member_hash_crc_and_size_verified"] is True
    assert gates["bilateral_fastigial_interposed_and_dentate_labels_verified"] is True
    assert gates["research_dn_atlas_prior_available"] is True
    assert payload["failures"] == []
    assert payload["fischer344_atlas"]["hierarchy"]["Dentate Nucleus"] == [197, 198]
    assert payload["fischer344_atlas"]["structure_metrics"]["Dentate Nucleus"]["left"]["voxel_count"] == 4705
    assert payload["fischer344_atlas"]["structure_metrics"]["Dentate Nucleus"]["right"]["voxel_count"] == 4491


def test_open_atlas_and_probabilistic_skull_do_not_unlock_formal_anatomy():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["subject_specific_ct_mri_registration_available"] is False
    assert gates["purkinje_cell_layer_mask_available"] is False
    assert gates["ct_hu_skull_material_map_available"] is False
    assert gates["fischer_dn_and_sigma_skull_same_coordinate_frame"] is False
    assert gates["formal_registered_dn_pc_masks_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
