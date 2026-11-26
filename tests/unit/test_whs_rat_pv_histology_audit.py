import pytest

from scripts.research.build_whs_rat_pv_histology_audit import build_audit


@pytest.fixture(scope="module")
def payload():
    return build_audit()


def test_four_real_rat_pv_histology_animals_and_v4_anchors_are_available(payload):
    gates = payload["gates"]

    assert gates["open_license_and_access_verified"] is True
    assert gates["four_animal_raw_pv_histology_available"] is True
    assert gates["four_animal_whs_v2_object_tables_available"] is True
    assert gates["four_animal_whs_v4_anchoring_available"] is True
    assert sorted(payload["animal_audits"]) == ["25203", "25204", "25205", "25206"]
    assert all(
        row["v4_anchoring"]["target"] == "WHS_Rat_v4_39um.cutlas"
        for row in payload["animal_audits"].values()
    )


def test_version_mismatch_and_cell_identity_remain_fail_closed(payload):
    gates = payload["gates"]
    version = payload["version_audit"]
    identity = payload["identity_audit"]

    assert version["published_object_table_atlas_versions"] == ["WHS Atlas Rat v2"]
    assert version["raw_histology_anchoring_targets"] == ["WHS_Rat_v4_39um.cutlas"]
    assert gates["v2_v4_version_mismatch_detected"] is True
    assert version["cross_version_coordinate_reuse_allowed"] is False
    assert gates["v4_reprocessed_point_coordinates_available"] is False
    assert identity["parvalbumin_is_purkinje_specific"] is False
    assert gates["purkinje_specific_cell_identity_available"] is False
    assert gates["purkinje_soma_layer_mask_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_pv_object_counts_are_not_a_purkinje_soma_layer(payload):
    summary = payload["cerebellar_object_summary"]
    lower, upper = summary["molecular_to_deep_ratio_range"]

    assert 0.8 < lower < 1.1
    assert 0.8 < upper < 1.1
    assert "cannot define a Purkinje soma layer" in summary["interpretation"]
