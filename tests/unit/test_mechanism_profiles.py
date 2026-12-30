import pytest

from dn_sca_tus.full_network import (
    build_default_manifest,
    pc_inhibitory_release_loss,
    pc_inhibitory_release_loss_by_target,
    pc_loss_with_local_compensation,
    pc_loss_with_local_compensation_by_target,
    pc_loss_intrinsic_compensation_candidate,
    sca3_like_low_rate_irregularity_from_manifest,
    io_intrinsic_excitability_candidate,
)


def test_pc_loss_profile_maps_factors_to_registered_absolute_weights():
    manifest = build_default_manifest()
    hypothesis = pc_inhibitory_release_loss(factor=0.65)
    profile = hypothesis.to_profile(manifest)
    assert set(profile.pathway_overrides) == {
        "purkinje_to_dn_excitatory_glutamatergic",
        "purkinje_to_dn_inhibitory_local",
        "purkinje_to_dn_inhibitory_nucleo_olivary",
    }
    assert profile.pathway_overrides["purkinje_to_dn_excitatory_glutamatergic"] == pytest.approx(0.52)
    assert profile.evidence_label == "hypothesis"
    assert hypothesis.receipt()["biological_validation"] is False


def test_pc_loss_by_target_keeps_three_pc_factors_independent():
    manifest = build_default_manifest()
    hypothesis = pc_inhibitory_release_loss_by_target(
        lat_e_factor=0.80, lat_i_local_factor=0.60, lat_i_no_factor=0.90
    )
    profile = hypothesis.to_profile(manifest)
    assert profile.pathway_overrides["purkinje_to_dn_excitatory_glutamatergic"] == pytest.approx(0.64)
    assert profile.pathway_overrides["purkinje_to_dn_inhibitory_local"] == pytest.approx(0.012)
    assert profile.pathway_overrides["purkinje_to_dn_inhibitory_nucleo_olivary"] == pytest.approx(0.135)
    assert hypothesis.parameter_status == "independent_hypothesis_factors_no_SCA_fit"
    assert hypothesis.receipt()["activated_automatically"] is False


@pytest.mark.parametrize("name", ["lat_e_factor", "lat_i_local_factor", "lat_i_no_factor"])
def test_pc_loss_by_target_rejects_invalid_factor_each_axis(name):
    values = {"lat_e_factor": 0.8, "lat_i_local_factor": 0.8, "lat_i_no_factor": 0.8}
    values[name] = 1.01
    with pytest.raises(ValueError, match=name):
        pc_inhibitory_release_loss_by_target(**values)


def test_pc_loss_by_target_local_compensation_keeps_local_axis_separate():
    hypothesis = pc_loss_with_local_compensation_by_target(
        lat_e_factor=0.80,
        lat_i_local_factor=0.60,
        lat_i_no_factor=0.90,
        local_inhibitory_factor=1.10,
    )
    assert hypothesis.pathway_factors["purkinje_to_dn_inhibitory_local"] == pytest.approx(0.60)
    assert hypothesis.pathway_factors["dn_inhibitory_local_to_excitatory"] == pytest.approx(1.10)
    assert "independent" in hypothesis.parameter_status


def test_compensation_profile_keeps_pc_and_local_axes_separate():
    manifest = build_default_manifest()
    profile = pc_loss_with_local_compensation(pc_factor=0.65, local_inhibitory_factor=1.25).to_profile(manifest)
    assert profile.pathway_overrides["purkinje_to_dn_inhibitory_local"] == pytest.approx(0.013)
    assert profile.pathway_overrides["dn_inhibitory_local_to_excitatory"] == pytest.approx(0.0625)


@pytest.mark.parametrize("value", [-0.01, 2.01, True])
def test_compensation_profile_rejects_local_factor_outside_contract(value):
    with pytest.raises(ValueError, match=r"within \[0,2\]"):
        pc_loss_with_local_compensation(pc_factor=0.65, local_inhibitory_factor=value)


def test_low_rate_competitor_is_explicitly_non_subtype():
    manifest = build_default_manifest()
    hypothesis = sca3_like_low_rate_irregularity_from_manifest(manifest, pc_factor=0.85, lat_e_bias_factor=0.70)
    profile = hypothesis.to_profile(manifest)
    assert profile.name == "low_rate_irregularity_competitor"
    assert profile.intrinsic_overrides["Lat_E_L"]["bias_pA"] == pytest.approx(129.5)


def test_invalid_factor_is_rejected_before_profile_activation():
    with pytest.raises(ValueError):
        pc_inhibitory_release_loss(factor=1.01)


def test_regularized_candidate_uses_explicit_three_axis_defaults():
    manifest = build_default_manifest()
    hypothesis = pc_loss_intrinsic_compensation_candidate(manifest)
    assert hypothesis.pathway_factors["purkinje_to_dn_excitatory_glutamatergic"] == pytest.approx(.8)
    assert hypothesis.pathway_factors["dn_inhibitory_local_to_excitatory"] == pytest.approx(1.1)
    profile = hypothesis.to_profile(manifest)
    assert profile.intrinsic_overrides["Lat_E_L"]["bias_pA"] == pytest.approx(166.5)
    assert profile.evidence_label == "hypothesis"


def test_regularized_candidate_rejects_out_of_domain_values():
    manifest = build_default_manifest()
    with pytest.raises(ValueError):
        pc_loss_intrinsic_compensation_candidate(manifest, pc_factor=1.01)
    with pytest.raises(ValueError):
        pc_loss_intrinsic_compensation_candidate(manifest, local_inhibitory_factor=2.01)


def test_io_intrinsic_competitor_is_explicit_and_non_subtype():
    manifest = build_default_manifest()
    hypothesis = io_intrinsic_excitability_candidate(manifest, io_bias_factor=1.10)
    profile = hypothesis.to_profile(manifest)
    assert hypothesis.evidence_label == "engineering_hypothesis"
    assert profile.name == "io_intrinsic_excitability_candidate"
    assert profile.pathway_overrides == {}
    assert profile.intrinsic_overrides["IO_L"]["bias_pA"] == pytest.approx(330.0)
    assert hypothesis.receipt()["biological_validation"] is False


@pytest.mark.parametrize("value", [0, 2.01, True])
def test_io_intrinsic_competitor_rejects_invalid_factor(value):
    with pytest.raises(ValueError):
        io_intrinsic_excitability_candidate(build_default_manifest(), io_bias_factor=value)

