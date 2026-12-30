import pytest

from dn_sca_tus.full_network import (
    AcousticExposure,
    apply_transfer,
    assert_same_scaffold,
    build_default_manifest,
    make_condition_run,
    summarize_behavior,
    load_measured_field_prior,
    pulse_overlap_fraction,
    FullNetworkRunner,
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


def test_runner_uses_one_backend_for_healthy_and_disease_conditions():
    manifest = build_default_manifest()
    healthy = FullNetworkRunner(manifest, seed=3)
    disease = FullNetworkRunner(
        manifest,
        seed=3,
        disease_overrides={"purkinje_to_dn_excitatory_glutamatergic": 1.1},
    )
    h_receipt = healthy.run("H_sham", duration_ms=1.0)
    d_receipt = disease.run("D_sham", duration_ms=1.0)
    assert h_receipt.dynamic_backend_cells == d_receipt.dynamic_backend_cells == 2576
    assert h_receipt.manifest_total_cells == d_receipt.manifest_total_cells == 2576
    assert h_receipt.backend_status == "canonical"


def test_runner_tus_gain_is_route_specific():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    receipt = runner.run(
        "D_TUS",
        duration_ms=1.0,
        exposure=AcousticExposure("direct_lcn", 100_000.0, 480.0, 1_000.0, 0.5, "Lat_E_L"),
        tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    assert receipt.tus_route == "direct_lcn"
    assert receipt.tus_gain_nS_per_pa == 1e-5
    assert receipt.tus_active_blocks == 1
    assert receipt.tus_active_fraction == 0.5
    assert receipt.tus_effective_blocks == 1.0
    assert receipt.tus_active_time_fraction == 0.5


def test_tus_pulse_overlap_handles_sub_exchange_duty_windows():
    exposure = AcousticExposure("direct_lcn", 100.0, 480.0, 1_000.0, 0.25, "Lat_E_L")
    assert pulse_overlap_fraction(0.0, 0.5, exposure) == 0.5
    assert pulse_overlap_fraction(0.5, 0.5, exposure) == 0.0


def test_runner_can_execute_sensory_route_control_on_same_condition_scaffold():
    runner = FullNetworkRunner(build_default_manifest(), seed=4, strict=True)
    receipt = runner.run(
        "D_TUS",
        duration_ms=1.0,
        tus_route_override="sensory_auditory",
        exposure=AcousticExposure("sensory_auditory", 100.0, 480.0, 1000.0, 0.5, "MF_L"),
        tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    assert receipt.tus_route == "sensory_auditory"
    assert receipt.dynamic_backend_cells == 2576
    assert receipt.tus_active_blocks == 1


def test_runner_can_execute_off_focus_route_control_on_same_condition_scaffold():
    runner = FullNetworkRunner(build_default_manifest(), seed=4, strict=True)
    receipt = runner.run(
        "D_TUS",
        duration_ms=1.0,
        tus_route_override="off_focus",
        exposure=AcousticExposure("off_focus", 100.0, 480.0, 1000.0, 0.5, "PC_L"),
        tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    assert receipt.tus_route == "off_focus"
    assert receipt.dynamic_backend_pathways == 50
    assert receipt.tus_active_blocks == 1

