import pytest

from scripts.research.build_whs_v4_section_mapping_audit import build_audit


@pytest.fixture(scope="module")
def payload():
    result, _, _ = build_audit()
    return result


def test_mapping_formula_is_reproduced_in_discovery_and_held_out_animals(payload):
    mapping = payload["mapping_audit"]

    assert mapping["animal_count"] == 4
    assert mapping["all_section_counts_equal"] is True
    assert mapping["mapping_formula_fraction"] == 1.0
    assert mapping["animals"]["25205"]["role"] == "discovery"
    assert all(
        mapping["animals"][animal]["role"] == "held_out"
        for animal in ("25203", "25204", "25206")
    )
    assert mapping["anchoring_parameter_absolute_error"]["p95"] <= 0.01


def test_s026_and_s103_images_pass_preregistered_identity_gate(payload):
    image = payload["pilot_image_identity_audit"]["high_resolution_v4_image"]

    assert image["gradient_correlation"] >= 0.8
    assert image["foreground_dice"] >= 0.8
    assert payload["gates"]["pilot_image_identity_validated"] is True


def test_single_section_v4_pv_pilot_preserves_statistical_unit_boundary(payload):
    pilot = payload["v4_label_sampling_pilot"]
    objects = pilot["object_center_analysis"]

    assert pilot["inside_atlas_fraction"] >= 0.95
    assert objects["object_count"] == 18945
    assert objects["inside_atlas_fraction"] >= 0.95
    assert 0 < objects["molecular_layer_label_4_fraction_of_inside"] < 1
    assert 0 < objects["deeper_cerebellum_label_5_fraction_of_inside"] < 1
    assert "neither is an animal-level biological replicate" in pilot["statistical_unit_warning"]


def test_pv_trend_does_not_upgrade_purkinje_or_direct_dn_evidence(payload):
    gates = payload["gates"]

    assert gates["single_section_v4_pv_spatial_trend_available"] is True
    assert gates["multi_animal_full_v4_reprocessing_available"] is False
    assert gates["purkinje_specific_identity_available"] is False
    assert gates["purkinje_soma_layer_mask_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False

