from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest


def _neural_module():
    path = Path(__file__).parents[2] / "src/dn_sca_tus/full_network/backend/neural.py"
    spec = importlib.util.spec_from_file_location("native_multichannel_neural", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _commands():
    return np.zeros(4), 0.0, np.zeros((4, 4)), np.zeros(4)


def test_two_channels_keep_independent_signed_arrays_and_charge():
    neural = _neural_module()
    left = neural.NeuralCircuit(seed=11, dt_ms=.1, exchange_ms=.5)
    right = neural.NeuralCircuit(seed=11, dt_ms=.1, exchange_ms=.5)
    try:
        gids = left.population_gids("Lat_E_L")[:2]
        epsc = np.asarray([[1., 2., 3., 4., 5.], [-1., -2., -3., -4., -5.]])
        ipsc = np.zeros_like(epsc)
        _, refractory, charge = left.advance_multi_synaptic(
            *_commands(), target_gids=gids, epsc_inward_pA=epsc,
            ipsc_inward_pA=ipsc, neural_steps=5,
        )
        assert refractory.shape == (2, 5)
        np.testing.assert_allclose(charge[:, 0], [1.5, -1.5])
        np.testing.assert_allclose(charge[:, 2], [1.5, 1.5])
        _, _, swapped = right.advance_multi_synaptic(
            *_commands(), target_gids=gids, epsc_inward_pA=epsc[::-1],
            ipsc_inward_pA=ipsc, neural_steps=5,
        )
        np.testing.assert_allclose(swapped[:, 0], [-1.5, 1.5])
        assert not np.array_equal(charge, swapped)
    finally:
        left.close()
        right.close()


def test_zero_multichannel_packet_matches_legacy_path_events_and_states():
    neural = _neural_module()
    old = neural.NeuralCircuit(seed=19, dt_ms=.1, exchange_ms=.5)
    new = neural.NeuralCircuit(seed=19, dt_ms=.1, exchange_ms=.5)
    try:
        gids = old.population_gids("Lat_E_L")[:2]
        commands = _commands()
        old.advance(*commands, neural_steps=5)
        new.advance_multi_synaptic(
            *commands, target_gids=gids,
            epsc_inward_pA=np.zeros((2, 5)), ipsc_inward_pA=np.zeros((2, 5)),
            neural_steps=5,
        )
        np.testing.assert_array_equal(old.spikes()[0], new.spikes()[0])
        np.testing.assert_array_equal(old.spikes()[1], new.spikes()[1])
        for gid in gids:
            assert old.state(int(gid)) == new.state(int(gid))
    finally:
        old.close()
        new.close()


@pytest.mark.parametrize("gids", [([1, 1]), ([2, 1])])
def test_invalid_multichannel_gid_packet_is_rejected_before_state_change(gids):
    neural = _neural_module()
    circuit = neural.NeuralCircuit(seed=23, dt_ms=.1, exchange_ms=.5)
    try:
        with pytest.raises(ValueError, match="sorted|unique"):
            circuit.advance_multi_synaptic(
                *_commands(), target_gids=np.asarray(gids),
                epsc_inward_pA=np.zeros((2, 5)), ipsc_inward_pA=np.zeros((2, 5)),
                neural_steps=5,
            )
        assert circuit.time_ms == 0.0
    finally:
        circuit.close()


def test_native_multi_channel_capability_is_exposed_by_source_audit():
    from dn_sca_tus.full_network.backend_capability import inspect_canonical_backend

    report = inspect_canonical_backend()
    assert report.native_multi_channel_waveform is True
    assert "BACKEND_UNSUPPORTED_NATIVE_MULTI_CHANNEL_WAVEFORM" not in report.blocked_reasons


def test_runner_production_call_chain_delivers_two_distinct_channels():
    from dn_sca_tus.full_network import (
        FullNetworkRunner, MultiChannelSynapticPlan, build_common_synaptic_time_axis,
        build_default_manifest, make_synthetic_waveform,
    )

    def axis(cell, epsc_values, ipsc_values):
        epsc = make_synthetic_waveform(
            np.asarray(epsc_values, dtype=float), sample_interval_ms=0.1,
            receptor="EPSC", holding_mV=-60.0, animal_id="synthetic_mouse",
            cell_id=cell, recording_id="recording_shared",
        )
        ipsc = make_synthetic_waveform(
            np.asarray(ipsc_values, dtype=float), sample_interval_ms=0.1,
            receptor="IPSC", holding_mV=0.0, animal_id="synthetic_mouse",
            cell_id=cell, recording_id="recording_shared",
        )
        return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=2.4)

    plan = MultiChannelSynapticPlan(
        "Lat_E_L",
        (
            (0, axis("cell_0", np.linspace(0, -4, 24), np.linspace(0, 1, 24))),
            (1, axis("cell_1", np.linspace(0, 2, 24), np.linspace(0, -3, 24))),
        ),
    )
    receipt, raw = FullNetworkRunner(
        build_default_manifest(), seed=124, dt_ms=0.1, exchange_ms=0.5,
    ).run_raw("H_sham", duration_ms=2.5, multi_synaptic_plan=plan)
    delivery = receipt.multichannel_synaptic_delivery
    assert delivery is not None
    assert delivery["delivery_status"] == "verified_native_engineering_transport"
    assert delivery["target_gid_count"] == 2
    assert raw["native_multichannel_epsc_inward_pA"].shape == (2, 25)
    assert raw["native_multichannel_ipsc_inward_pA"].shape == (2, 25)
    assert raw["native_multichannel_charge_pA_ms"].shape == (2, 4)
