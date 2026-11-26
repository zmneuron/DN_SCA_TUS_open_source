import math

import pytest

from dn_sca_tus.benchmark.dn_tus_metrics import (
    bootstrap_effect_ci,
    direction_consistency,
    phase_locking_value,
    recovery_time_ms,
    windowed_response_metrics,
)


def test_phase_locking_and_windowed_pre_during_post_metrics():
    times = [100.0, 300.0, 500.0, 700.0, 900.0, 1000.0, 1100.0, 1200.0, 1300.0, 1400.0, 1510.0, 1710.0, 1910.0, 2110.0, 2310.0]
    windows = {"pre": (0.0, 1000.0), "during": (1000.0, 1500.0), "post": (1500.0, 2500.0)}
    result = windowed_response_metrics(times, windows_ms=windows, prf_hz=10.0, recovery_bin_ms=200.0)
    assert result["pre_rate_hz"] == 5.0
    assert result["during_rate_hz"] == 10.0
    assert result["post_rate_hz"] == 5.0
    assert result["during_rate_change_hz"] == 5.0
    assert 0.0 <= result["locking_value"] <= 1.0
    assert phase_locking_value([1000.0, 1100.0, 1200.0], start_ms=1000.0, stop_ms=1300.0, prf_hz=10.0) == pytest.approx(1.0)


def test_direction_consistency_and_bootstrap_ci_are_deterministic():
    effects = [2.0] * 9 + [-0.1]
    direction = direction_consistency(effects, "enhancement")
    assert direction["consistent_count"] == 9
    assert direction["passes_9_of_10"] is True
    ci_a = bootstrap_effect_ci(effects, n_resamples=1000, seed=7)
    ci_b = bootstrap_effect_ci(effects, n_resamples=1000, seed=7)
    assert ci_a == ci_b
    assert ci_a["lower"] > 0


def test_recovery_returns_infinity_when_baseline_band_is_not_reached():
    recovery = recovery_time_ms(
        [],
        post_start_ms=1000.0,
        post_stop_ms=1500.0,
        baseline_rate_hz=20.0,
        bin_ms=100.0,
        consecutive_bins=2,
    )
    assert math.isinf(recovery)
