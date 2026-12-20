"""Independent reference checks and adversarial controls for the full-network audit."""
import math

import numpy as np
import pytest

from scripts.research import independent_network_solver as ref


def test_continuous_first_passage_and_asymptotic_threshold():
    p = {"C_pF": 100., "gL_nS": 10., "EL_mV": -70., "bias_pA": 200., "threshold_mV": -60.}
    assert ref.first_passage(p, -70.) == pytest.approx(10. * math.log(2.))
    p["bias_pA"] = 100.
    assert math.isinf(ref.first_passage(p, -70.))


def test_alpha_is_causal_and_normalized_to_the_peak():
    values = ref.alpha(np.array([-1., 0., 1., 2., 4.]), 2., 1.5)
    np.testing.assert_allclose(values, [0., 0., .75 * math.sqrt(math.e), 1.5, 3. / math.e])


def test_zero_initial_resources_and_facilitating_second_release():
    route = ref.Projection(0, "test", 0, 1, 1.5, .35, 500., 250., 0., .5)
    amp, after = ref.release(route, 10.)
    assert amp == 0.
    amp, after = ref.release(route, 260., after)
    released_fraction = .35 + .65 * .5 / math.e
    available = 1. - math.exp(-.5)
    assert amp == pytest.approx(1.5 * available * released_fraction)
    assert after[1] == pytest.approx(available * (1. - released_fraction))


def test_event_comparison_requires_identity_order_and_count():
    events = np.array([[1, 8], [1, 9], [3, 8]])
    assert ref.event_mismatch(events, events.copy()) is None
    assert ref.event_mismatch(events, events[[1, 0, 2]])["event_index"] == 0
    assert ref.event_mismatch(events, events[:-1])["independent"] is None
    assert ref.event_mismatch(events[:-1], events)["native"] is None


def test_independent_delay_release_once_for_coincident_edges_and_refractory_clamp():
    cell = dict(gid=1, local_id=0, population="VL_R", limb="", muscle="",
                C_pF=100., gL_nS=1., EL_mV=-65., threshold_mV=-50., reset_mV=-65.,
                refractory_ms=.6, bias_pA="", initial_V_mV=-65., encoder_phase_initial_cycles="",
                rhythm_gain_pA="", baseline_encoder_Hz="", encoder_gain_Hz="",
                tau_ex_ms=.3, tau_in_ms=1., tau_slow_ms="")
    source = dict(cell, gid=0, population="MN", limb="LF", muscle="protract",
                  initial_V_mV=-50.01, bias_pA=1000.)
    params = dict(rate_filter_initial_Hz=0., slow_rate_tau_ms=100., stance_fraction=.78,
                  phase_offset_rad=.35, swing_burst=True, io_escape={"lambda0_per_ms": .21, "tau_voltage_mV": .8})
    path = ref.Projection(0, "test", 0, 4, 2., .5, 20., 0., 1., .5)
    graph = {0: [(path, np.array([1, 1]))]}
    model = ref.IndependentNetwork([source, cell], [path], graph, params, .1, 4)
    units = model.advance("MP", ref.ZERO)
    assert units[0, 0, 0] == 1 and units.sum() == 1
    assert model.events == [(1, 0)]
    assert model.v[0] == -65. and model.g[0, 1] == 0.
    assert model.plasticity[(0, 0)][1] == .5
    model.advance("MP", ref.ZERO)
    assert model.v[0] == pytest.approx(-65. + 1000. * (1. - .999**3))
    assert model.g[0, 1] == pytest.approx(2. * (.5 / .3) * math.exp(1. - .5 / .3))
    assert model.activity.tolist() == [[2, 2, 2]]


@pytest.mark.parametrize("perturb", [False, True])
def test_independent_full_stepper_detects_event_and_state_corruption(tmp_path, perturb):
    circuit, params, _, _ = ref.snapshot("WORKTREE", tmp_path)
    net = circuit(seed=ref.SEED, dt_ms=.1, exchange_ms=.5)
    try:
        if perturb:
            original_spikes, original_state, original_dose = net.spikes, net.state, net.terminal_dose

            def scrambled():
                times, gids = original_spikes()
                pos = np.flatnonzero(gids != gids[0])[0]
                gids[[0, pos]] = gids[[pos, 0]]
                return times, gids

            def altered(gid):
                state = original_state(gid)
                if gid == 0:
                    state["V_mV"] += 1e-5
                return state

            def dose():
                result = original_dose()
                result[ref.DOSE[-1]] += 1e-4
                return result

            net.spikes, net.state, net.terminal_dose = scrambled, altered, dose
        result = ref.full_case(net, params, tmp_path, {}, .1, True)
        assert result["passed"] is (not perturb)
        failed = {check for check, ok in result["checks"].items() if not ok}
        assert failed == ({"ordered_events", "all_end_states", "terminal_dose"} if perturb else set())
        assert result["checks"]["population_counts"] and result["checks"]["motor_per_block"]
        assert result["motor_count"] > 0
        if perturb:
            assert result["first_event_mismatch"]["event_index"] == 0
    finally:
        net.close()
