import numpy as np
import pytest

from dn_sca_tus.benchmark.physiology import PhysiologyAssets
from dn_sca_tus.benchmark.physiology_controls import (
    SYNAPTIC_PATHWAYS, alpha_kernel, controlled_pc_inputs, event_window_metrics,
    measure_kernel_responses, synaptic_protocol, tsodyks2_event_amplitudes,
)


@pytest.mark.parametrize("tau_ms", [1.14, 25., 100.])
def test_overlap_decomposition_recovers_each_input_without_peak_bias(tau_ms):
    times = np.arange(.1, 1500., .1)
    arrivals = [100., 120., 140.]
    amplitudes = np.array([.3, .12, .07])
    observed = sum(a * alpha_kernel(times, t, tau_ms) for a, t in zip(amplitudes, arrivals))
    result = measure_kernel_responses(times, observed, arrivals, tau_ms=tau_ms, assay_start_index=1)
    np.testing.assert_allclose(result["event_amplitudes_nS"], amplitudes[1:], atol=1e-12)
    assert result["paired_pulse_ratio"] == pytest.approx(.07 / .12)
    assert result["kernel_relative_residual"] < 1e-12


def test_no_response_does_not_become_a_zero_paired_pulse_ratio():
    times = np.arange(.1, 500., .1)
    result = measure_kernel_responses(times, np.zeros_like(times), [100., 150.], tau_ms=25.)
    assert result["measurement_status"] == "no_evoked_response"
    assert result["paired_pulse_ratio"] is None


def test_unobserved_long_tail_is_rejected():
    times = np.arange(.1, 200., .1)
    with pytest.raises(ValueError, match="five kernel"):
        measure_kernel_responses(times, times * 0., [100., 150.], tau_ms=25.)


def test_nest_first_event_initialization_and_conditioning_are_explicit():
    p = dict(weight=-.8, U=.5, u=.5, x=0., tau_rec=50., tau_fac=0.)
    alone = tsodyks2_event_amplitudes([5000.], **p)
    conditioned = tsodyks2_event_amplitudes([100., 5100., 5150.], **p)
    assert alone[0] == 0. and conditioned[0] == 0.
    assert conditioned[1] == pytest.approx(.4)
    assert conditioned[2] / conditioned[1] == pytest.approx(1. - .5 * np.exp(-1.))


def test_changing_U_does_not_silently_change_initial_u():
    result = tsodyks2_event_amplitudes([100.], weight=1., U=.35, u=.5, x=1., tau_rec=500., tau_fac=250.)
    assert result[0] == .5


def test_all_pathways_have_explicit_initialization_and_recovery_protocols():
    assets = PhysiologyAssets.normal_v2()
    for name in SYNAPTIC_PATHWAYS:
        protocol = synaptic_protocol(assets, name, "train_recovery")
        assert protocol["events_ms"][0] == 100.
        assert protocol["events_ms"][1] - 100. >= 1000.
        assert len(protocol["events_ms"]) == 22
        assert protocol["events_ms"][-1] - protocol["events_ms"][-2] == 1000.


def _circular_intervals(times, start, end):
    selected = times[(times >= start) & (times < end)] - start
    return np.sort(np.diff(np.r_[selected, selected[0] + end - start]))


def test_pc_controls_preserve_counts_and_the_shuffle_preserves_circular_isis():
    normal, centers = controlled_pc_inputs(seed=31, condition="no_pause")
    pause, _ = controlled_pc_inputs(seed=31, condition="shared_pause")
    shuffled, _ = controlled_pc_inputs(seed=31, condition="time_shuffled")
    for a, b, c in zip(normal, pause, shuffled):
        assert len(a) == len(b) == len(c) == 400
        np.testing.assert_array_equal(a[a < 2000.], b[b < 2000.])
        for center in centers:
            assert not np.any((b >= center) & (b < center + 50.))
            # Compensation does not enter baseline or post windows either.
            for low, high in [(center - 100., center), (center + 50., center + 150.)]:
                np.testing.assert_array_equal(a[(a >= low) & (a < high)], b[(b >= low) & (b < high)])
            np.testing.assert_allclose(_circular_intervals(b, center - 500., center + 500.),
                                       _circular_intervals(c, center - 500., center + 500.), atol=1e-8)
    assert any(not np.array_equal(b, c) for b, c in zip(pause, shuffled))


def test_event_windows_use_arrival_delays_and_half_open_boundaries():
    metrics, rows = event_window_metrics([52.1, 102.1, 152.1, 202.1], [100.], latency_ms=2.1)
    assert metrics["baseline_rate_hz"] == 20.
    assert metrics["during_rate_hz"] == 20.
    assert metrics["post_rate_hz"] == 20.
    assert rows[0]["arrival_reference_ms"] == 102.1
