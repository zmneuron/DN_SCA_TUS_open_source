import pytest

from scripts.research.build_whs_v4_coordinate_reprocessing_pilot import build_audit


@pytest.fixture(scope="module")
def payload():
    return build_audit()


def test_v2_coordinate_fixture_passes_preregistered_thresholds(payload):
    fixture = payload["fixture_audit"]
    gates = payload["gates"]

    assert payload["contract"]["status"] == "frozen_before_coordinate_reproduction_metrics"
    assert fixture["point_count_relative_difference"] <= 0.001
    assert fixture["nearest_neighbor_distance_atlas_voxels"]["median"] <= 0.1
    assert fixture["nearest_neighbor_distance_atlas_voxels"]["p95"] <= 0.5
    assert all(fixture["threshold_results"].values())
    assert gates["v2_linear_coordinate_formula_reproduced"] is True


def test_v4_nonlinear_reprocessing_remains_fail_closed(payload):
    nonlinear = payload["v4_anchor_audit"]["nonlinear_transform"]
    gates = payload["gates"]

    assert nonlinear["implementation_available"] is True
    assert nonlinear["marker_transform_count"] == nonlinear["marker_count"]
    assert nonlinear["marker_interpolation_error_max_pixels"] == 0.0
    assert nonlinear["official_v4_point_cloud_reference_available"] is False
    assert gates["v4_nonlinear_transform_independently_validated"] is False
    assert gates["v4_reprocessing_software_validated"] is False
    assert gates["v4_full_reprocessing_allowed"] is False


def test_coordinate_validation_does_not_upgrade_biological_evidence(payload):
    gates = payload["gates"]

    assert gates["v4_fixture_section_mapping_available"] is False
    assert gates["purkinje_specific_identity_available"] is False
    assert gates["purkinje_soma_layer_mask_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False

