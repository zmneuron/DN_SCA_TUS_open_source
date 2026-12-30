from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np

from .metrics import spike_train_metrics


def phase_locking_value(
    times_ms: Iterable[float],
    *,
    start_ms: float,
    stop_ms: float,
    prf_hz: float,
    dt_ms: float | None = None,
    carrier_hz: float | None = None,
    require_resolved: bool = False,
    strict: bool = False,
) -> float:
    """Return PRF phase locking, with an optional carrier-resolution gate.

    The legacy call remains a pure event-time metric.  When a carrier and
    integration step are supplied, ``require_resolved=True`` refuses to
    report a phase value unless at least four solver samples represent one
    carrier cycle.  A coarse LIF grid must therefore be labelled
    ``pulse_phase_unresolved`` rather than silently treated as carrier-locked.
    """
    if (dt_ms is None) != (carrier_hz is None):
        raise ValueError("dt_ms and carrier_hz must be supplied together")
    if dt_ms is not None and carrier_hz is not None:
        if not np.isfinite(dt_ms) or not np.isfinite(carrier_hz) or dt_ms <= 0 or carrier_hz <= 0:
            raise ValueError("dt_ms and carrier_hz must be finite and positive")
        samples_per_cycle = 1000.0 / (float(dt_ms) * float(carrier_hz))
        if require_resolved and samples_per_cycle < 4.0:
            raise ValueError("pulse_phase_unresolved: solver step does not resolve the carrier")
    if not np.isfinite(prf_hz):
        raise ValueError("prf_hz must be finite")
    times = np.asarray(tuple(times_ms), dtype=float)
    if times.ndim != 1 or not np.isfinite(times).all():
        raise ValueError("Spike times must be finite and one-dimensional")
    if prf_hz <= 0:
        return float("nan") if strict else 0.0
    times = times[(times >= start_ms) & (times < stop_ms)]
    if not times.size:
        return float("nan") if strict else 0.0
    phases = 2.0 * np.pi * prf_hz * (times - start_ms) / 1000.0
    return float(np.abs(np.mean(np.exp(1j * phases))))


def recovery_time_ms(
    times_ms: Iterable[float],
    *,
    post_start_ms: float,
    post_stop_ms: float,
    baseline_rate_hz: float,
    baseline_band_fraction: float = 0.2,
    bin_ms: float = 50.0,
    consecutive_bins: int = 2,
    strict: bool = False,
) -> float:
    if (not np.isfinite([post_start_ms, post_stop_ms, baseline_band_fraction, bin_ms]).all()
            or post_stop_ms <= post_start_ms or bin_ms <= 0 or consecutive_bins < 1
            or baseline_band_fraction < 0):
        raise ValueError("Invalid recovery window or bin configuration")
    if not np.isfinite(baseline_rate_hz) or baseline_rate_hz < 0:
        raise ValueError("baseline_rate_hz must be finite and non-negative")
    if strict and baseline_rate_hz == 0:
        return float("nan")
    times = np.asarray(tuple(times_ms), dtype=float)
    if times.ndim != 1 or not np.isfinite(times).all():
        raise ValueError("Spike times must be finite and one-dimensional")
    # ``numpy.histogram`` includes the right edge of its final bin.  Apply the
    # half-open observation-window contract before binning so a spike exactly
    # at ``post_stop_ms`` cannot enter the recovery estimate.
    times = times[(times >= post_start_ms) & (times < post_stop_ms)]
    # Construct bins whose final edge is exactly ``post_stop_ms``.  Using
    # ``post_stop_ms + bin_ms`` directly can create an oversized last bin and
    # silently count spikes that lie outside the declared recovery window.
    n_bins = int(np.ceil((post_stop_ms - post_start_ms) / bin_ms))
    edges = post_start_ms + np.arange(n_bins + 1, dtype=float) * bin_ms
    edges[-1] = post_stop_ms
    counts, _ = np.histogram(times, bins=edges)
    widths_s = np.diff(edges) / 1000.0
    rates = counts / widths_s
    tolerance = max(abs(float(baseline_rate_hz)) * baseline_band_fraction, 1.0)
    within = np.abs(rates - baseline_rate_hz) <= tolerance
    for index in range(max(0, within.size - consecutive_bins + 1)):
        if np.all(within[index : index + consecutive_bins]):
            return float(edges[index] - post_start_ms)
    return float("inf")


def windowed_response_metrics(
    times_ms: Iterable[float],
    *,
    windows_ms: Mapping[str, tuple[float, float]],
    prf_hz: float = 0.0,
    recovery_bin_ms: float = 50.0,
    strict: bool = False,
) -> dict[str, float]:
    if set(windows_ms) != {"pre", "during", "post"}:
        raise ValueError("windows_ms must define exactly pre, during and post")
    pre_start, pre_stop = windows_ms["pre"]
    during_start, during_stop = windows_ms["during"]
    post_start, post_stop = windows_ms["post"]
    if not pre_start < pre_stop <= during_start < during_stop <= post_start < post_stop:
        raise ValueError("pre/during/post windows must be ordered and non-overlapping")
    times = np.sort(np.asarray(tuple(times_ms), dtype=float))
    pre = spike_train_metrics(times, start_ms=pre_start, stop_ms=pre_stop)
    during = spike_train_metrics(times, start_ms=during_start, stop_ms=during_stop)
    post = spike_train_metrics(times, start_ms=post_start, stop_ms=post_stop)
    midpoint = during_start + (during_stop - during_start) / 2.0
    early_rate = spike_train_metrics(times, start_ms=during_start, stop_ms=midpoint)["rate_hz"]
    late_rate = spike_train_metrics(times, start_ms=midpoint, stop_ms=during_stop)["rate_hz"]
    adaptation = (
        float((early_rate - late_rate) / early_rate)
        if early_rate > 0 else (float("nan") if strict else 0.0)
    )
    pause_fraction = (
        float(max(pre["rate_hz"] - during["rate_hz"], 0.0) / pre["rate_hz"])
        if pre["rate_hz"] > 0 else (float("nan") if strict else 0.0)
    )
    post_times = times[(times >= post_start) & (times < post_stop)]
    rebound_latency = (
        float(post_times[0] - post_start)
        if post_times.size else (float("nan") if strict else float("inf"))
    )
    rebound_window_stop = min(post_stop, post_start + 100.0)
    rebound_peak = spike_train_metrics(times, start_ms=post_start, stop_ms=rebound_window_stop)["rate_hz"]
    recovery = recovery_time_ms(
        times,
        post_start_ms=post_start,
        post_stop_ms=post_stop,
        baseline_rate_hz=pre["rate_hz"],
        bin_ms=recovery_bin_ms,
        strict=strict,
    )
    return {
        "pre_rate_hz": pre["rate_hz"],
        "during_rate_hz": during["rate_hz"],
        "post_rate_hz": post["rate_hz"],
        "during_rate_change_hz": during["rate_hz"] - pre["rate_hz"],
        "post_rate_change_hz": post["rate_hz"] - pre["rate_hz"],
        "locking_value": phase_locking_value(
            times, start_ms=during_start, stop_ms=during_stop, prf_hz=prf_hz,
            strict=strict,
        ),
        "isi_cv": during["isi_cv"],
        "burst_fraction": during["burst_fraction"],
        "pause_fraction": pause_fraction,
        "adaptation_index": adaptation,
        "rebound_peak_hz": rebound_peak,
        "rebound_latency_ms": rebound_latency,
        "recovery_time_ms": recovery,
    }


def direction_consistency(
    effects: Iterable[float],
    expected_direction: str,
    *,
    zero_tolerance: float = 0.0,
) -> dict[str, float | int | bool | str]:
    if expected_direction not in {"enhancement", "suppression"}:
        raise ValueError("expected_direction must be enhancement or suppression")
    values = np.asarray(tuple(effects), dtype=float)
    if not values.size or not np.all(np.isfinite(values)):
        raise ValueError("effects must contain finite values")
    passing = values > zero_tolerance if expected_direction == "enhancement" else values < -zero_tolerance
    count = int(np.sum(passing))
    return {
        "expected_direction": expected_direction,
        "n": int(values.size),
        "consistent_count": count,
        "consistency_fraction": float(count / values.size),
        "passes_9_of_10": bool(values.size == 10 and count >= 9),
    }


def bootstrap_effect_ci(
    effects: Iterable[float],
    *,
    confidence: float = 0.95,
    n_resamples: int = 10_000,
    seed: int = 26050800,
    statistic: str = "mean",
) -> dict[str, float | int | str]:
    values = np.asarray(tuple(effects), dtype=float)
    if not values.size or not np.all(np.isfinite(values)):
        raise ValueError("effects must contain finite values")
    if not 0 < confidence < 1 or n_resamples < 1:
        raise ValueError("Invalid bootstrap configuration")
    if statistic not in {"mean", "median"}:
        raise ValueError("statistic must be mean or median")
    reducer = np.mean if statistic == "mean" else np.median
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, values.size, size=(n_resamples, values.size))
    estimates = reducer(values[indices], axis=1)
    alpha = (1.0 - confidence) / 2.0
    lower, upper = np.quantile(estimates, [alpha, 1.0 - alpha])
    return {
        "n": int(values.size),
        "statistic": statistic,
        "estimate": float(reducer(values)),
        "confidence": float(confidence),
        "lower": float(lower),
        "upper": float(upper),
    }
