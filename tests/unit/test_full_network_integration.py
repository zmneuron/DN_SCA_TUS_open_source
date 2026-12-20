"""Passive monotonicity and lossless analysis-window checks using synthetic drives."""
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import (FullNetworkRunner, NetworkState, build_default_manifest,
                                     four_network_exchange_raw)
from dn_sca_tus.full_network.backend import NeuralCircuit

ZERO = (np.zeros(4), 0., np.zeros((4, 4)), np.zeros(4))
NO = "Lat_I_NO_L"
PC_NO = "purkinje_to_dn_inhibitory_nucleo_olivary"
SEED = 20261219


def stress():
    m = build_default_manifest()
    weights = {p.backend_name: 0. for p in m.pathways if p.target == NO}
    weights[PC_NO] = 100.
    return m, weights, {"PC_L": {"init_mV": -50.01}, NO: {"bias_pA": 0., "init_mV": -50.}}


def test_guarded_euler_does_not_export_impossible_inhibition_spikes(tmp_path):
    from dn_sca_tus.full_network import DiseaseProfile
    manifest, weights, intrinsic = stress()
    probe = DiseaseProfile("inhibition_control", weights, "hypothesis", intrinsic)
    runner = FullNetworkRunner(manifest, seed=SEED, disease_profiles={"SCA_unspecified": probe})
    path = tmp_path / "bad.json"
    with pytest.raises(FloatingPointError, match="monotonicity") as info:
        runner.run("D_sham", duration_ms=10., output=path)
    assert not path.exists()
    assert info.value.diagnostics["max_hG_over_C"] > 1
    assert info.value.diagnostics["peak_tick"] < 47


@pytest.mark.parametrize("h", [.1,.05,.025,.0125])
def test_exponential_midpoint_no_spurious_spikes_in_pure_inhibition(h):
    manifest, weights, intrinsic = stress()
    high = NetworkState("pressure_test", weights, {})
    low = NetworkState("background", {**weights, PC_NO: .15}, {})
    result, raw = four_network_exchange_raw(manifest, disease_input=low, tus_input=high,
                            disease_intrinsic=intrinsic, tus_intrinsic=intrinsic,
                            dt_ms=h, duration_ms=10., membrane_solver="exponential_midpoint")
    assert result.decompositions[NO]["firing_rate_hz"]["common"]["delta_input"] == 0
    for row in raw.values():
        stamp = row["receipt"]
        assert stamp["numerics"]["membrane_solver"] == "exponential_midpoint"
        assert stamp["population_spike_counts"][NO] == 0
        assert stamp["numerics"]["membrane_updates"] > 0
        assert not stamp["biological_validation"]
    if h == .1:
        assert raw["UD"]["receipt"]["numerics"]["updates_over_one"] > 0


@pytest.mark.parametrize("solver", ["exponential_midpoint", "euler"])
def test_dc_single_step_solved_with_declared_solver(solver):
    net = NeuralCircuit(dt_ms=.1, exchange_ms=.1, membrane_solver=solver)
    try:
        gid = int(net.population_gids("Lat_E_L")[0])
        cap, gl, el = net._fp[gid, :3]
        start, bias = net._fp[gid, [10, 6]]
        dc = np.zeros(len(net.cells))
        dc[gid] = -bias
        net.advance(*ZERO, dc_pA=dc)
        q = .1 * gl / cap
        decay = 1. - q if solver == "euler" else math.exp(-q)
        assert net.state(gid)["V_mV"] == pytest.approx(el+(start-el)*decay, abs=1e-12, rel=0)
    finally:
        net.close()


@pytest.mark.parametrize("kind", ["automatic", "", True, None])
def test_no_implicit_solver_switch(kind):
    with pytest.raises(ValueError):
        FullNetworkRunner(build_default_manifest(), membrane_solver=kind)


def test_cannot_change_solver_mid_run():
    net = NeuralCircuit(membrane_solver="euler")
    try:
        net.advance(*ZERO)
        with pytest.raises((ValueError, AttributeError)):
            net.membrane_solver = "exponential_midpoint"
    finally:
        net.close()


def test_terminal_observation_does_not_reset_history():
    m = build_default_manifest()
    condition = NetworkState("drive", {}, {})
    result, raw = four_network_exchange_raw(m, disease_input=condition, tus_input=condition,
               disease_intrinsic={}, tus_intrinsic={}, duration_ms=150., start_ms=100.)
    runner = FullNetworkRunner(m)
    short = runner.run("D_sham", duration_ms=100.)
    long = runner.run("D_sham", duration_ms=150., observation_start_ms=100., record_inputs=False)
    for name, total in long.terminal_dose.items():
        assert result.terminal_dose["DD"][name] == pytest.approx(total-short.terminal_dose[name], abs=1e-10)
        assert result.terminal_dose["DD"][name] == long.terminal_window[name]
    assert result.terminal_dose["DD"]["delivered_alpha_area_nS_ms"] > 0.
    assert result.terminal_dose["DD"]["native_arrived_peak_sum_nS"] < long.terminal_dose["native_arrived_peak_sum_nS"]
    assert raw["DD"]["receipt"]["spike_sha256"] == long.spike_sha256


def test_exchange_uses_same_window_even_without_port_stats():
    m = build_default_manifest()
    x = NetworkState("demo", {}, {})
    result, raw = four_network_exchange_raw(m, disease_input=x, tus_input=x, disease_intrinsic={},
                  tus_intrinsic={}, duration_ms=110., start_ms=100., record_inputs=False)
    assert raw["DD"]["receipt"]["terminal_window_ms"] == [100., 110.]
    assert result.terminal_dose["DD"] == raw["DD"]["receipt"]["terminal_window"]
    assert raw["DD"]["receipt"]["port_observation"] is None


@pytest.mark.parametrize("solver", ["euler", "exponential_midpoint"])
def test_impulse_on_window_boundaries_and_history_is_not_lost(solver):
    m = build_default_manifest()
    net = FullNetworkRunner(m, membrane_solver=solver)._backend({p.backend_name: 0. for p in m.pathways})
    try:
        for t, weight in [(1, .5), (5, 2.), (10, 4.)]:
            net.inject("VL_R", 0, t, 3, weight)
        net.advance(*ZERO)
        early = net.terminal_dose()
        assert early == net.terminal_dose(window=True)
        net.begin_terminal_window()
        net.advance(*ZERO)
        now = net.terminal_dose(window=True)
        assert now["native_arrived_peak_sum_nS"] == now["delivered_peak_sum_nS"] == 2.
        # Right-edge samples include the tail of the first impulse, tau_ex = 1 ms.
        def area(t):
            ages = .1*(np.arange(6, 11)-t)
            return .1 * np.sum(ages*np.exp(1-ages))
        assert now["delivered_alpha_area_nS_ms"] == pytest.approx(.5*area(1) + 2*area(5), abs=1e-12)
        for k, value in net.terminal_dose().items():
            assert value == pytest.approx(early[k]+now[k], rel=1e-12)
        net.begin_terminal_window()
        net.advance(*ZERO)
        assert net.terminal_dose(window=True)["native_arrived_peak_sum_nS"] == 4.
    finally:
        net.close()
