import pytest

from dn_sca_tus.full_network import (
    AcousticExposure,
    apply_transfer,
    assert_same_scaffold,
    build_default_manifest,
    make_condition_run,
    summarize_behavior,
    load_measured_field_prior,
)


def test_default_manifest_is_complete_and_single_scaffold():
    manifest = build_default_manifest()
    manifest.validate()
    assert manifest.total_cells == 2576
    assert manifest.registered_core_edges == 46540
    assert {condition.name for condition in manifest.conditions} == {"H_sham", "H_TUS", "D_sham", "D_TUS"}
    assert manifest.population_counts["Lat_E_L"] == 225
    assert manifest.population_counts["Granule_L"] == 1000


def test_all_tus_routes_are_separate_from_condition_overrides():
    manifest = build_default_manifest()
    routes = {route.route for route in manifest.tus_routes}
    assert routes == {"sham", "direct_lcn", "sensory_auditory", "off_focus"}
    assert all(not condition.parameter_overrides for condition in manifest.conditions)


def test_manifest_rejects_missing_route_or_mismatched_sham():
    manifest = build_default_manifest()
    with pytest.raises(ValueError):
        manifest.__class__(
            manifest.model_id,
            manifest.version,
            manifest.populations,
            manifest.pathways,
            tuple(route for route in manifest.tus_routes if route.route != "off_focus"),
            manifest.conditions,
        ).validate()


def test_conditions_share_one_scaffold():
    manifest = build_default_manifest()
    assert_same_scaffold(manifest)
    assert make_condition_run(manifest, "D_TUS").population_counts == manifest.population_counts


def test_tus_transfer_does_not_modify_network_parameters():
    manifest = build_default_manifest()
    route = next(route for route in manifest.tus_routes if route.route == "direct_lcn")
    output = apply_transfer(
        route,
        AcousticExposure("direct_lcn", 100_000.0, 500.0, 1_000.0, 0.5, "Lat_E_L"),
        manifest.population_counts,
    )
    assert output.population_currents_pa == {"Lat_E_L": 0.0}
    assert output.population_conductances_ns == {"Lat_E_L": 0.0}


def test_behavior_summary_preserves_failure_and_missing_completion():
    metrics = summarize_behavior(
        [
            {"event": "step", "time_s": 1.0, "speed_cm_s": 2.0},
            {"event": "slip", "time_s": 1.2, "speed_cm_s": 1.0},
            {"event": "incomplete", "time_s": 2.0},
        ]
    )
    assert metrics.beam_time_s is None
    assert metrics.slips == 1
    assert metrics.incomplete is True


def test_measured_ultrasound_prior_is_loaded_without_pressure_conversion():
    prior = load_measured_field_prior("research/ultrasound_parameter_audit_20261219/receipt.json")
    assert prior.center_frequency_mhz == 0.48
    assert prior.nominal_frequency_mhz == 0.50
    assert prior.xy_output_range_mv[1] == 75.19
    assert prior.skull_attenuation_factor == 0.723604

