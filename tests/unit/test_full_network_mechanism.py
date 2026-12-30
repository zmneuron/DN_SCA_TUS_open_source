import math

import numpy as np

from dn_sca_tus.full_network import (
    AcousticExposure,
    MultiChannelSynapticPlan,
    NetworkState,
    build_common_synaptic_time_axis,
    build_default_manifest,
    four_network_exchange,
    make_synthetic_waveform,
)


def _multi_plan(epsc_pA: float) -> MultiChannelSynapticPlan:
    def axis(cell_id: str) -> object:
        epsc = make_synthetic_waveform(
            np.full(49, epsc_pA), sample_interval_ms=0.1, receptor="EPSC",
            holding_mV=-60.0, animal_id="synthetic_mouse", cell_id=cell_id,
            recording_id="mechanism_exchange_clock",
        )
        ipsc = make_synthetic_waveform(
            np.zeros(49), sample_interval_ms=0.1, receptor="IPSC",
            holding_mV=0.0, animal_id="synthetic_mouse", cell_id=cell_id,
            recording_id="mechanism_exchange_clock",
        )
        return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=4.9)

    return MultiChannelSynapticPlan(
        "Lat_E_L", ((0, axis("synthetic_cell_0")), (1, axis("synthetic_cell_1")))
    )


def test_four_network_exchange_uses_one_scaffold_and_closes_algebra():
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState(
            "D",
            {"purkinje_to_dn_excitatory_glutamatergic": 1.1},
            {},
        ),
        tus_input=NetworkState(
            "U",
            {"purkinje_to_dn_excitatory_glutamatergic": 0.9},
            {},
            tus_route="direct_lcn",
            exposure=exposure,
            tus_gain_nS_per_pa=1e-5,
            synthetic_opt_in=True,
        ),
        disease_intrinsic={"Lat_E_L": {"bias_pA": 185.0}},
        tus_intrinsic={"Lat_E_L": {"bias_pA": 190.0}},
        seed=11,
        duration_ms=5.0,
    )
    assert set(result.readouts) == {"DD", "UD", "DU", "UU"}
    assert result.synaptic_readouts["DD"]["present"] is False
    assert "Lat_E_L" in result.population_readouts["DD"]
    assert "firing_rate_hz" in result.population_readouts["DD"]["Lat_E_L"]
    assert result.evidence_label == "engineering_decomposition"
    assert math.isclose(
        result.delta_total,
        result.delta_input + result.delta_intrinsic + result.interaction,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    assert all(value >= 0 for value in result.readouts.values())


def test_four_network_exchange_supports_population_firing_rate_metric():
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}),
        tus_input=NetworkState("U", {}, {}),
        disease_intrinsic={},
        tus_intrinsic={},
        seed=12,
        duration_ms=5.0,
        metric="firing_rate_hz",
    )
    assert all(value >= 0 for value in result.readouts.values())
    assert result.population_readouts["UU"]["Lat_E_L"]["firing_rate_hz"] >= 0


def test_four_network_exchange_carries_native_multichannel_input_axis():
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}, multi_synaptic_plan=_multi_plan(0.0)),
        tus_input=NetworkState("U", {}, {}, multi_synaptic_plan=_multi_plan(-100.0)),
        disease_intrinsic={}, tus_intrinsic={}, seed=11, duration_ms=5.0,
        metric="spike_count", readout_population="Lat_E_L", record_inputs=True,
    )
    assert result.input_comparison["biological_validation"] is False
    assert result.input_comparison["replay_differences"]
    assert result.state_receipts["UD"]["multichannel_synaptic_delivery"][
        "delivery_status"
    ] == "verified_native_engineering_transport"
    assert result.state_receipts["UD"]["port_observation"][
        "source_split"
    ]["native_window_verified"] is True
    assert result.synaptic_readouts["UD"]["present"] is True
    assert len(result.synaptic_readouts["UD"]["channels"]) == 2
    assert result.synaptic_readouts["UD"]["source_attribution"] == "none_without_pathway_identity"
    assert result.synaptic_readouts["DD"]["present"] is True
    assert result.synaptic_readouts["DD"]["channels"][0]["total_charge_pA_ms"] == 0.0
    assert result.synaptic_readouts["UD"]["channels"][0]["total_charge_pA_ms"] > 0.0
    assert result.state_receipts["DD"]["multichannel_synaptic_delivery"][
        "epsc_inward_array_sha256"
    ] == result.state_receipts["DU"]["multichannel_synaptic_delivery"][
        "epsc_inward_array_sha256"
    ]
    assert result.state_receipts["UD"]["multichannel_synaptic_delivery"][
        "epsc_inward_array_sha256"
    ] == result.state_receipts["UU"]["multichannel_synaptic_delivery"][
        "epsc_inward_array_sha256"
    ]
    assert result.delta_input != 0.0
    assert math.isclose(
        result.delta_total,
        result.delta_input + result.delta_intrinsic + result.interaction,
        rel_tol=0.0,
        abs_tol=1e-12,
    )


def test_four_network_exchange_rejects_multiple_input_replay_kinds():
    from dn_sca_tus.full_network import CurrentDrive, make_synthetic_waveform, replay_current

    waveform = make_synthetic_waveform(
        np.zeros(49), sample_interval_ms=0.1, receptor="EPSC", holding_mV=-60.0,
        animal_id="synthetic_mouse", cell_id="synthetic_cell", recording_id="single",
    )
    drive = CurrentDrive(replay_current(waveform, dt_ms=0.1, duration_ms=4.9), "Lat_E_L", 0)
    with np.testing.assert_raises(ValueError):
        four_network_exchange(
            build_default_manifest(),
            disease_input=NetworkState("D", {}, {}, current_drive=drive,
                                       multi_synaptic_plan=_multi_plan(0.0)),
            tus_input=NetworkState("U", {}, {}), disease_intrinsic={}, tus_intrinsic={},
            duration_ms=5.0,
        )


def test_mechanism_receipt_serializes_undefined_interval_metrics_as_null():
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}),
        tus_input=NetworkState("U", {}, {}),
        disease_intrinsic={},
        tus_intrinsic={},
        seed=12,
        duration_ms=1.0,
        metric="isi_cv",
    )
    payload = result.to_dict()
    assert payload["readouts"] == {"DD": None, "UD": None, "DU": None, "UU": None}
    assert payload["population_readouts"]["DD"]["Lat_E_L"]["isi_cv"] is None


def test_intrinsic_override_rejects_unknown_field():
    try:
        four_network_exchange(
            build_default_manifest(),
            disease_input=NetworkState("D", {}, {}),
            tus_input=NetworkState("U", {}, {}),
            disease_intrinsic={"Lat_E_L": {"unknown": 1.0}},
            tus_intrinsic={},
            duration_ms=1.0,
        )
    except ValueError as exc:
        assert "Unknown intrinsic override field" in str(exc)
    else:
        raise AssertionError("unknown intrinsic field was accepted")


def test_four_state_exchange_carries_signed_population_current_on_input_axis():
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 320.0, 0.37, "Lat_E_L")
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}),
        tus_input=NetworkState(
            "U", {}, {}, tus_route="direct_lcn", exposure=exposure,
            tus_signed_current_pa={"Lat_E_L": -1.0},
            tus_current_evidence_label="synthetic",
        ),
        disease_intrinsic={}, tus_intrinsic={}, seed=12, duration_ms=20.0,
        metric="spike_count", readout_population="Lat_E_L",
    )
    assert result.state_receipts["UD"]["tus_signed_current_pa"] == {"Lat_E_L": -1.0}
    assert result.state_receipts["UD"]["tus_signed_current_delivery"]["neural_steps"] == 200
    assert result.state_receipts["DD"]["tus_signed_current_pa"] == {}
