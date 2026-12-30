from dataclasses import replace

import pytest

from fractions import Fraction

from dn_sca_tus.full_network import (
    AcousticCalibration, AcousticExposure, DiseaseProfile, FullNetworkRunner,
    build_default_manifest,
    pulse_overlap_fraction,
)


def test_canonical_backend_runs_condition_and_reports_manifest_identity(tmp_path):
    runner = FullNetworkRunner(build_default_manifest(), seed=5, strict=False)
    receipt = runner.run("H_sham", duration_ms=5.0, output=tmp_path / "receipt.json")
    assert receipt.condition == "H_sham"
    assert receipt.dynamic_backend_cells == 2576
    assert receipt.manifest_total_cells == 2576
    assert receipt.backend_status == "canonical"
    assert receipt.evidence_label == "engineering"
    assert (tmp_path / "receipt.json").exists()


def test_strict_mode_accepts_matching_dynamic_backend():
    runner = FullNetworkRunner(build_default_manifest(), strict=True)
    receipt = runner.run("D_sham", duration_ms=1.0)
    assert receipt.backend_status == "canonical"
    assert receipt.dynamic_backend_cells == receipt.manifest_total_cells == 2576


def test_hypothesis_disease_profile_changes_only_disease_condition():
    runner = FullNetworkRunner(
        build_default_manifest(),
        seed=5,
        disease_profiles={
            "SCA_unspecified": DiseaseProfile(
                "demo",
                {"purkinje_to_dn_excitatory_glutamatergic": 1.1},
                "hypothesis",
                {"Lat_E_L": {"bias_pA": 190.0}},
            )
        },
    )
    healthy = runner.run("H_sham", duration_ms=5.0)
    disease = runner.run("D_sham", duration_ms=5.0)
    assert healthy.evidence_label == "engineering"
    assert disease.evidence_label == "hypothesis"
    assert disease.disease_profile == "SCA_unspecified"
    assert disease.n_spikes != healthy.n_spikes


def test_runner_rejects_invalid_or_off_route_exposure():
    runner = FullNetworkRunner(build_default_manifest(), seed=5)
    with pytest.raises(ValueError, match="invalid acoustic exposure"):
        runner.run(
            "D_TUS",
            duration_ms=1.0,
            exposure=AcousticExposure("direct_lcn", -1.0, 480.0, 1000.0, 0.5, "Lat_E_L"),
            tus_gain_nS_per_pa=1e-5,
        )
    with pytest.raises(ValueError, match="target"):
        runner.run(
            "D_TUS",
            duration_ms=1.0,
            exposure=AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "MF_L"),
            tus_gain_nS_per_pa=1e-5,
        )


def test_runner_applies_explicit_signed_population_current_only_during_gate():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    receipt = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure,
        tus_signed_current_pa={"Lat_E_L": 5.0, "Lat_I_local_L": -2.0},
        tus_current_evidence_label="synthetic",
    )
    assert receipt.tus_signed_current_pa == {"Lat_E_L": 5.0, "Lat_I_local_L": -2.0}
    assert receipt.tus_current_evidence_label == "synthetic"
    assert receipt.tus_active_time_fraction == pytest.approx(.5)
    delivery = receipt.tus_signed_current_delivery
    assert delivery["active_steps"] == 5
    assert delivery["envelope_fraction_sum"] == pytest.approx(5.0)
    assert delivery["charge_pA_ms"]["Lat_E_L"] == pytest.approx(2.5)


def test_generic_tus_conductance_and_signed_current_paths_are_separate():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")

    generic = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure, tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    assert generic.exposure_delivery["status"] == "synthetic_excitatory_conductance"
    assert generic.tus_signed_current_pa == {}
    assert generic.tus_signed_current_delivery["neural_steps"] == 0
    assert generic.biological_validation is False

    signed = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure,
        tus_signed_current_pa={"Lat_E_L": 5.0},
        tus_current_evidence_label="synthetic",
    )
    assert signed.exposure_delivery["status"] == "synthetic_zero_drive"
    assert signed.tus_signed_current_pa == {"Lat_E_L": 5.0}
    assert signed.tus_signed_current_delivery["neural_steps"] == 10
    assert signed.tus_signed_current_delivery["active_steps"] == 5


def test_generic_tus_conductance_requires_explicit_synthetic_opt_in():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="synthetic_opt_in"):
        runner.run(
            "D_TUS", duration_ms=1.0, exposure=exposure, tus_gain_nS_per_pa=1e-5
        )


def test_runner_rejects_unlabelled_nonzero_signed_current():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="explicit evidence label"):
        runner.run("D_TUS", duration_ms=1.0, exposure=exposure,
                   tus_signed_current_pa={"Lat_E_L": 1.0})


def test_runner_rejects_non_synthetic_multi_target_without_field_map():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="population-wise acoustic field map"):
        runner.run(
            "D_TUS", duration_ms=1.0, exposure=exposure,
            tus_signed_current_pa={"Lat_E_L": 1.0, "Lat_I_local_L": -1.0},
            tus_current_evidence_label="animal",
        )


def _direct_lcn_calibration():
    return AcousticCalibration(
        "direct_lcn", 1.0, 1000.0, 400.0, 600.0, 100.0, 1000.0,
        0.1, 0.8, ("Lat_E_L",), "a" * 64, "b" * 64, "c" * 64,
        "d" * 64, "measured_in_situ", 0.1,
    )


def test_runner_rejects_non_synthetic_single_target_without_acoustic_calibration():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="explicit acoustic calibration"):
        runner.run(
            "D_TUS", duration_ms=1.0, exposure=exposure,
            tus_signed_current_pa={"Lat_E_L": 1.0},
            tus_current_evidence_label="animal",
        )


def test_runner_records_and_validates_non_synthetic_acoustic_calibration():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    receipt = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure,
        tus_signed_current_pa={"Lat_E_L": 1.0},
        tus_current_evidence_label="animal",
        tus_acoustic_calibration=_direct_lcn_calibration(),
    )
    assert receipt.tus_acoustic_provenance["route"] == "direct_lcn"
    assert receipt.tus_acoustic_provenance["pressure_evidence_sha256"] == "a" * 64


def test_runner_rejects_non_synthetic_calibration_with_invalid_provenance_hash():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="pressure_evidence_sha256"):
        runner.run(
            "D_TUS", duration_ms=1.0, exposure=exposure,
            tus_signed_current_pa={"Lat_E_L": 1.0},
            tus_current_evidence_label="animal",
            tus_acoustic_calibration=replace(
                _direct_lcn_calibration(), pressure_evidence_sha256="bad"
            ),
        )


def test_runner_rejects_non_synthetic_exposure_target_mismatch():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_I_local_L")
    with pytest.raises(ValueError, match="outside acoustic calibration"):
        runner.run(
            "D_TUS", duration_ms=1.0, exposure=exposure,
            tus_signed_current_pa={"Lat_E_L": 1.0},
            tus_current_evidence_label="animal",
            tus_acoustic_calibration=_direct_lcn_calibration(),
        )


def test_runner_rejects_signed_current_off_declared_route():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    with pytest.raises(ValueError, match="not declared"):
        runner.run("D_TUS", duration_ms=1.0, exposure=exposure,
                   tus_signed_current_pa={"PC_L": 1.0},
                   tus_current_evidence_label="synthetic")


def test_signed_current_gate_handles_non_exchange_aligned_prf():
    runner = FullNetworkRunner(build_default_manifest(), seed=4)
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 320.0, 0.37, "Lat_E_L")
    duration_ms = 20.0
    receipt = runner.run(
        "D_TUS", duration_ms=duration_ms, exposure=exposure,
        tus_signed_current_pa={"Lat_E_L": 1.0},
        tus_current_evidence_label="synthetic",
    )
    expected = sum(
        pulse_overlap_fraction(float(Fraction(tick) * Fraction("0.1")), 0.1, exposure)
        for tick in range(200)
    )
    assert receipt.tus_signed_current_delivery["envelope_fraction_sum"] == pytest.approx(expected)
    assert receipt.tus_signed_current_delivery["neural_steps"] == 200
