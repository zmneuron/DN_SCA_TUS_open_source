import pytest

from scripts.research.build_whs_v4_multi_animal_pv_audit import build_audit


@pytest.fixture(scope="module")
def audit():
    return build_audit()


def test_all_four_animals_complete_section_specific_v4_projection(audit):
    payload, animal_rows, _, _, _, _ = audit

    assert sorted(payload["animal_summaries"]) == ["25203", "25204", "25205", "25206"]
    assert len(animal_rows) == 4
    assert payload["gates"]["four_animal_projection_complete"] is True
    for row in animal_rows:
        assert row["legacy_bounds_fraction"] == 1.0
        assert row["section_mapping_fraction"] == 1.0
        assert row["nonlinear_transform_success_fraction"] >= 0.999
        assert row["inside_atlas_fraction"] >= 0.95


def test_animal_is_preserved_as_biological_unit(audit):
    payload, animal_rows, _, _, _, loao_rows = audit
    statistics = payload["animal_level_descriptive_statistics"]

    assert sum(row["object_count"] for row in animal_rows) == 1_853_993
    assert statistics["animal_count"] == 4
    assert statistics["inference_allowed"] is False
    assert "objects are not independent replicates" in statistics["reason"]
    assert len(loao_rows) == 4
    assert all(row["retained_animal_count"] == 3 for row in loao_rows)


def test_multi_animal_trends_exist_but_are_variable(audit):
    payload, animal_rows, _, _, _, _ = audit
    statistics = payload["animal_level_descriptive_statistics"]

    assert all(
        0 < row["molecular_layer_label_4_fraction_of_inside"] < 1
        for row in animal_rows
    )
    assert all(
        0 < row["cerebellum_unspecified_label_5_fraction_of_inside"] < 1
        for row in animal_rows
    )
    assert statistics["molecular_layer_label_4_fraction"]["coefficient_of_variation"] > 0.3
    assert statistics["cerebellum_unspecified_label_5_fraction"]["coefficient_of_variation"] > 0.3


def test_multi_animal_pv_does_not_upgrade_purkinje_or_dn_evidence(audit):
    payload, *_ = audit
    gates = payload["gates"]

    assert gates["multi_animal_whs_v4_pv_spatial_trend_available"] is True
    assert gates["purkinje_specific_identity_available"] is False
    assert gates["purkinje_soma_layer_mask_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
