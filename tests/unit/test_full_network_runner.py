import pytest

from dn_sca_tus.full_network import AcousticExposure, DiseaseProfile, FullNetworkRunner, build_default_manifest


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
