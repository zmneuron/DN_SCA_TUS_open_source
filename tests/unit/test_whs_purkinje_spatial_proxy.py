import numpy as np
import pytest

from scripts.research.build_whs_purkinje_spatial_proxy import build_audit


@pytest.fixture(scope="module")
def payload():
    return build_audit()


def test_whs_molecular_layer_spatially_separates_held_out_dn_at_research_level(payload):
    gates = payload["gates"]
    final = payload["held_out_dn_transfer"]["variants"]["fine_brain_fit"]

    assert payload["registration"]["fine_brain_mask_dice"] > 0.90
    assert gates["whole_brain_affine_registration_feasible"] is True
    assert gates["held_out_dn_inside_whs_brain"] is True
    assert all(row["whs_molecular_layer_overlap_fraction"] < 0.25 for row in final.values())
    assert all(row["whs_unspecified_deep_cerebellum_overlap_fraction"] > 0.90 for row in final.values())
    assert gates["research_dn_molecular_layer_spatial_separation_passed"] is True
    assert gates["research_pc_offtarget_region_proxy_available"] is True


def test_whs_proxy_does_not_claim_purkinje_dn_or_formal_resolution(payload):
    first = payload
    second = build_audit()
    gates = first["gates"]
    contract = first["contract"]

    assert np.allclose(
        first["registration"]["fine_world_transform"],
        second["registration"]["fine_world_transform"],
        atol=0.0,
        rtol=0.0,
    )
    assert first["whs_atlas"]["molecular_layer"]["label_id"] == 4
    assert first["whs_atlas"]["molecular_layer"]["evidence_class"] == "molecular_cerebellar_layer_proxy_not_purkinje_cell_layer"
    assert first["whs_atlas"]["explicit_purkinje_cell_layer_label_available"] is False
    assert first["whs_atlas"]["explicit_deep_cerebellar_nucleus_labels_available"] is False
    assert contract["held_out_inputs"]["moving_dn_labels"] == [197, 198]
    assert "No transform selection based on DN-molecular-layer overlap is permitted" in contract["anti_overfit"]
    assert gates["explicit_purkinje_cell_layer_mask_available"] is False
    assert gates["explicit_whs_dn_mask_available"] is False
    assert gates["subject_specific_registration_available"] is False
    assert gates["formal_registered_dn_pc_masks_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_open_purkinje_stereology_is_quantitative_only_not_spatial(payload):
    dataset = payload["open_stereology_dataset"]

    assert dataset["license"] == "cc-by-4.0"
    assert dataset["contains_layer_volumes_and_purkinje_cell_counts"] is True
    assert dataset["contains_3d_spatial_images_or_masks"] is False
    assert dataset["use_allowed"] == "quantitative_anatomy_trend_only"
