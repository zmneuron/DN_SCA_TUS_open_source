import numpy as np
import pytest
from dataclasses import replace

from dn_sca_tus.full_network import (
    CommonSynapticDrive, FullNetworkRunner, SynapticEvent, SynapticEventTable,
    MultiChannelSynapticPlan,
    build_common_synaptic_time_axis, build_default_manifest, common_axis_receipt,
    four_network_exchange_raw,
    replay_current, synthesize_events,
)
from dn_sca_tus.full_network.projection_identity import ProjectionIdentityRecord


def _table(receptor="EPSC", *, cell="c", recording="r", split="train", condition="D_sham"):
    rows = tuple(SynapticEvent("a", cell, t, peak, .1, .5, receptor,
        "synthetic", "synthetic", recording, split, condition, 0., 2.)
        for t, peak in ((.5, 20.), (1.2, 15.)))
    return SynapticEventTable(rows, "synthetic", "synthetic", "synthetic")


def _axis():
    epsc = synthesize_events(_table("EPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=-60., polarity=-1)
    ipsc = synthesize_events(_table("IPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=0., polarity=1)
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=2.)


def test_common_axis_keeps_receptors_separate_and_is_causal():
    axis = _axis()
    axis.validate()
    assert axis.n_steps == 20
    assert np.any(axis.epsc_outward_pA < 0.)
    assert np.any(axis.ipsc_outward_pA > 0.)
    assert not np.array_equal(axis.epsc_outward_pA, axis.ipsc_outward_pA)
    receipt = common_axis_receipt(axis)
    assert receipt["receptors"] == ["EPSC", "IPSC"]
    assert receipt["pathway_assignment"] is None
    assert receipt["superposition"] == "explicit_only"
    assert receipt["biological_validation"] is False


def test_superposition_is_explicit_and_replay_is_synthetic_only():
    axis = _axis()
    total = axis.superpose()
    np.testing.assert_allclose(total, axis.epsc_outward_pA + axis.ipsc_outward_pA)
    replay = axis.superposed_synthetic_replay()
    replay.validate()
    assert replay.evidence_label == "synthetic"
    assert replay.condition == "synthetic"
    assert replay.receptor == "EPSC"
    assert not hasattr(replay, "biological_validation")
    with pytest.raises(ValueError, match="cannot be relabelled"):
        replace(axis, evidence_label="animal").superposed_synthetic_replay()


@pytest.mark.parametrize("field", ["cell", "recording", "split", "condition"])
def test_common_axis_rejects_metadata_mismatch(field):
    epsc = synthesize_events(_table("EPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=-60., polarity=-1)
    kwargs = {field: {"cell": "other", "recording": "other-r", "split": "calibration",
                      "condition": "H_sham"}[field]}
    ipsc = synthesize_events(_table("IPSC", **kwargs), animal_splits={"a": kwargs.get("split", "train")},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=0., polarity=1)
    with pytest.raises(ValueError, match="metadata differ"):
        build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=2.)


def test_common_axis_rejects_wrong_receptor_and_clock():
    epsc = synthesize_events(_table("EPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=-60., polarity=-1)
    with pytest.raises(ValueError, match="one EPSC and one IPSC"):
        build_common_synaptic_time_axis(epsc, epsc, dt_ms=.1, duration_ms=2.)
    ipsc = synthesize_events(_table("IPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=0., polarity=1)
    ipsc_replay = replay_current(ipsc, dt_ms=.05, duration_ms=2.)
    with pytest.raises(ValueError, match="common clock"):
        build_common_synaptic_time_axis(epsc, ipsc_replay, dt_ms=.1, duration_ms=2.)


def test_common_axis_rejects_different_acquisition_clock():
    epsc = synthesize_events(_table("EPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2.,
                             holding_mV=-60., polarity=-1)
    ipsc = synthesize_events(_table("IPSC"), animal_splits={"a": "train"},
                             sample_interval_ms=.02, duration_ms=2.,
                             holding_mV=0., polarity=1)
    with pytest.raises(ValueError, match="clocks differ"):
        build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=2.)


@pytest.mark.parametrize(
    "field,value,pattern",
    [
        ("condition", "D_TUS", "D_TUS"),
        ("condition", "not-a-condition", "condition"),
        ("split", "not-a-split", "split"),
        ("evidence_label", "pending", "evidence"),
    ],
)
def test_common_axis_direct_construction_cannot_bypass_access_metadata(field, value, pattern):
    axis = _axis()
    with pytest.raises(ValueError, match=pattern):
        replace(axis, **{field: value}).validate()


def test_public_neighbor_common_axis_is_metadata_only_at_delivery():
    quality = {
        "schema": "voltage-clamp-quality/1",
        "holding_potential_mV": -60.0,
        "liquid_junction_mV": 0.0,
        "series_resistance_MOhm": 5.0,
        "series_resistance_compensation_fraction": 0.2,
        "temperature_C": 32.0,
        "quality_label": "pass",
        "correction_convention": "raw_minus_liquid_junction",
        "seal_resistance_GOhm": None,
        "corrected_holding_potential_mV": -60.0,
        "series_resistance_unit": "MOhm",
        "liquid_junction_unit": "mV",
        "temperature_unit": "C",
    }
    axis = replace(
        _axis(), evidence_label="public-neighbor",
        epsc_sample_id="epsc-sample", ipsc_sample_id="ipsc-sample",
        registry_sha256="a" * 64,
        epsc_clamp_quality=quality, ipsc_clamp_quality=quality,
    ).seal()
    axis.validate()
    with pytest.raises(ValueError, match="metadata-only"):
        CommonSynapticDrive(axis, "Lat_E_L", 0).declaration()


def test_animal_common_axis_requires_matching_identity_sidecars():
    quality = {
        "schema": "voltage-clamp-quality/1",
        "holding_potential_mV": -60.0,
        "liquid_junction_mV": 0.0,
        "series_resistance_MOhm": 5.0,
        "series_resistance_compensation_fraction": 0.2,
        "temperature_C": 32.0,
        "quality_label": "pass",
        "correction_convention": "raw_minus_liquid_junction",
        "seal_resistance_GOhm": None,
        "corrected_holding_potential_mV": -60.0,
        "series_resistance_unit": "MOhm",
        "liquid_junction_unit": "mV",
        "temperature_unit": "C",
    }
    base = _axis()

    def sidecar(sample_id, component, source_sha):
        return ProjectionIdentityRecord(
            sample_id=sample_id, animal_id="a", unit_id="c", cell_identity="DN_E",
            presynaptic_cell_class="unknown", postsynaptic_cell_class="DN_E",
            projection_target=None, projection_identity_method=None,
            synaptic_component=component, source_sha256=source_sha, evidence_label="animal",
            split="train", source_locator="fixture://animal", species="Mus musculus",
            age_months=8.0, cerebellar_region="lateral_cerebellar_nucleus",
            nucleus="lateral_cerebellar_nucleus", laterality="L", preparation="terminal_slice",
            temperature_C=32.0, recording_mode="voltage_clamp", identity_verified=True,
            projection_verified=False, source_digest_verified=True,
            animal_level_holdout_verified=True,
        )

    animal = replace(
        base, evidence_label="animal", epsc_sample_id="epsc", ipsc_sample_id="ipsc",
        registry_sha256="a" * 64, epsc_clamp_quality=quality, ipsc_clamp_quality=quality,
        epsc_identity_sidecar=sidecar("epsc", "EPSC", base.epsc_source_sha256),
        ipsc_identity_sidecar=sidecar("ipsc", "IPSC", base.ipsc_source_sha256),
    ).seal()
    animal.validate()
    declaration = CommonSynapticDrive(animal, "Lat_E_L", 0).declaration()
    assert declaration["axis"]["epsc_identity_sidecar"]["cell_identity"] == "DN_E"


def test_common_axis_rejects_evidence_relabel_without_resealing():
    quality = {
        "schema": "voltage-clamp-quality/1",
        "holding_potential_mV": -60.0,
        "liquid_junction_mV": 0.0,
        "series_resistance_MOhm": 5.0,
        "series_resistance_compensation_fraction": 0.2,
        "temperature_C": 32.0,
        "quality_label": "pass",
        "correction_convention": "raw_minus_liquid_junction",
        "seal_resistance_GOhm": None,
        "corrected_holding_potential_mV": -60.0,
        "series_resistance_unit": "MOhm",
        "liquid_junction_unit": "mV",
        "temperature_unit": "C",
    }
    forged = replace(
        _axis(), evidence_label="engineering", epsc_sample_id="e", ipsc_sample_id="i",
        registry_sha256="a" * 64, epsc_clamp_quality=quality, ipsc_clamp_quality=quality,
    )
    with pytest.raises(ValueError, match="changed since creation"):
        forged.validate()


def test_common_axis_drive_preserves_components_through_runner():
    axis = _axis()
    drive = CommonSynapticDrive(axis, "Lat_E_L", 0)
    runner = FullNetworkRunner(build_default_manifest(), seed=23, dt_ms=.1, exchange_ms=.5)
    receipt, raw = runner.run_raw("D_sham", duration_ms=2.0, common_synaptic_drive=drive)
    assert receipt.waveform_drive["drive_kind"] == "common_synaptic_axis"
    assert set(raw["native_synaptic_components_pA"]) == {"EPSC", "IPSC"}
    np.testing.assert_allclose(
        raw["native_waveform_pA"],
        raw["native_synaptic_components_pA"]["EPSC"]
        + raw["native_synaptic_components_pA"]["IPSC"],
    )
    assert receipt.biological_validation is False


def test_common_axis_drive_can_be_used_on_four_state_input_axis():
    from dn_sca_tus.full_network.mechanism import NetworkState

    axis = _axis()
    drive = CommonSynapticDrive(axis, "Lat_E_L", 0)
    result, raw = four_network_exchange_raw(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}, common_synaptic_drive=drive),
        tus_input=NetworkState("U", {}, {}, common_synaptic_drive=drive),
        disease_intrinsic={}, tus_intrinsic={}, seed=23, duration_ms=20.5,
        dt_ms=.1, exchange_ms=.5, metric="spike_count", record_inputs=False,
    )
    assert result.readouts["DD"] == result.readouts["DU"]
    assert result.readouts["UD"] == result.readouts["UU"]
    assert all(row["receipt"]["waveform_drive"]["drive_kind"] == "common_synaptic_axis"
               for row in raw.values())


def test_common_axis_drive_rejects_implicit_population_broadcast():
    axis = _axis()
    drive = CommonSynapticDrive(axis, "Lat_E_L", 0, target_local_ids=(0, 1))
    with pytest.raises(ValueError, match="multi-channel waveform backend"):
        drive.declaration()


def _channel_axis(cell_id: str):
    axis = _axis()
    return replace(axis, cell_id=cell_id, _created_sha256=None).seal()


def test_multichannel_plan_keeps_cell_channels_separate_and_fail_closed():
    plan = MultiChannelSynapticPlan(
        "Lat_E_L", ((0, _channel_axis("c0")), (1, _channel_axis("c1")))
    )
    declaration = plan.declaration()
    assert declaration["schema"] == "native-multi-channel-synaptic-waveform/1"
    assert declaration["target_local_ids"] == [0, 1]
    assert declaration["channel_count"] == 2
    assert declaration["delivery_status"] == "blocked_native_backend"
    channels = plan.inward_components(duration_ms=2.1)
    assert set(channels) == {0, 1}
    for values in channels.values():
        assert values["EPSC"].shape == (21,)
        np.testing.assert_allclose(values["total"], values["EPSC"] + values["IPSC"])
    with pytest.raises(RuntimeError, match="native multi-channel waveform ABI"):
        plan.require_native_backend({"native_multi_channel_waveform": False})


def test_multichannel_plan_rejects_duplicate_or_mismatched_channels():
    axis = _channel_axis("c0")
    with pytest.raises(ValueError, match="local_id values must be unique"):
        MultiChannelSynapticPlan("Lat_E_L", ((0, axis), (0, axis))).declaration()
    with pytest.raises(ValueError, match="cell_id values must be unique"):
        MultiChannelSynapticPlan("Lat_E_L", ((0, axis), (1, axis))).declaration()
    different_condition = replace(
        axis, cell_id="c1", condition="H_sham", _created_sha256=None
    ).seal()
    with pytest.raises(ValueError, match="condition metadata differ"):
        MultiChannelSynapticPlan(
            "Lat_E_L", ((0, axis), (1, different_condition))
        ).declaration()


def test_multichannel_plan_never_accepts_phase_encoder_population():
    with pytest.raises(ValueError, match="phase encoders"):
        MultiChannelSynapticPlan("Ia", ((0, _channel_axis("c0")),)).declaration()

