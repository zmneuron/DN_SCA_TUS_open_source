import numpy as np

from scripts.research.build_fischer_ratlas_registration_feasibility import build_audit


def test_whole_brain_affine_is_feasible_but_dn_pc_is_not_identifiable():
    payload = build_audit()
    registration = payload["registration"]
    gates = payload["gates"]
    fine = payload["held_out_dn_transfer"]["variants"]["fine_brain_fit"]

    assert registration["coarse_brain_mask_dice"] > 0.90
    assert registration["fine_brain_mask_dice"] > 0.90
    assert registration["atlas_support_dice"] > 0.85
    assert gates["brain_mask_affine_registration_feasible"] is True
    assert gates["held_out_dn_inside_ratlas_brain"] is True
    assert all(row["inside_ratlas_brain_fraction"] >= 0.95 for row in fine.values())
    assert all(row["ratlas_pc_region_overlap_fraction"] > 0.85 for row in fine.values())
    assert gates["dn_pc_region_spatial_identifiability_passed"] is False


def test_registration_remains_research_only_and_deterministic():
    first = build_audit()
    second = build_audit()
    contract = first["contract"]
    gates = first["gates"]

    assert np.allclose(
        first["registration"]["fine_world_transform"],
        second["registration"]["fine_world_transform"],
        atol=0.0,
        rtol=0.0,
    )
    assert contract["fit_inputs"] == {
        "moving": "TemplateFlow Fischer344 whole-brain binary mask",
        "fixed": "Ratlas-LH nonzero brain template mask",
    }
    assert contract["held_out_inputs"]["moving_dn_labels"] == [197, 198]
    assert contract["held_out_inputs"]["fixed_pc_region_labels"] == [4, 5]
    assert "No transform selection based on DN-PC overlap is permitted" in contract["anti_overfit"]
    assert first["license_audit"]["license_metadata_conflict"] is True
    assert gates["license_reuse_terms_unambiguous"] is False
    assert gates["formal_fischer_to_ratlas_transform_available"] is False
    assert gates["formal_registered_dn_pc_masks_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
