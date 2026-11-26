from __future__ import annotations

import numpy as np


def interval_loss(value: float, lower: float, upper: float) -> float:
    if lower <= value <= upper:
        return 0.0
    scale = max(upper - lower, 1e-12)
    distance = lower - value if value < lower else value - upper
    return float((distance / scale) ** 2)


def spike_train_metrics(times_ms, *, start_ms: float, stop_ms: float) -> dict[str, float]:
    if not np.isfinite([start_ms, stop_ms]).all() or stop_ms <= start_ms:
        raise ValueError("A finite, positive observation window is required")
    times = np.sort(np.asarray(times_ms, dtype=float))
    if times.ndim != 1 or not np.isfinite(times).all():
        raise ValueError("Spike times must be a finite one-dimensional array")
    times = times[(times >= start_ms) & (times < stop_ms)]
    duration_s = max((stop_ms - start_ms) / 1000.0, 1e-12)
    isi = np.diff(times)
    rate = float(times.size / duration_s)
    first_latency = float(times[0] - start_ms) if times.size else float("nan")
    isi_median = float(np.median(isi)) if isi.size else float("nan")
    isi_cv = float(np.std(isi) / np.mean(isi)) if isi.size and np.mean(isi) > 0 else float("nan")
    burst_fraction = float(np.mean(isi < 10.0)) if isi.size else float("nan")
    pairs = isi[:-1] + isi[1:]
    valid = pairs > 0
    cv2 = float(np.mean(2 * np.abs(np.diff(isi))[valid] / pairs[valid])) if np.any(valid) else float("nan")
    return {
        "rate_hz": rate,
        "first_spike_latency_ms": first_latency,
        "isi_median_ms": isi_median,
        "isi_cv": isi_cv,
        "isi_cv2": cv2,
        "isi_count": int(isi.size),
        "burst_fraction": burst_fraction,
    }


def population_metrics(
    times_ms,
    senders,
    *,
    neuron_ids,
    start_ms: float,
    stop_ms: float,
    total_neuron_count: int | None = None,
) -> tuple[dict[str, float], list[dict[str, float]]]:
    times = np.asarray(times_ms, dtype=float)
    senders = np.asarray(senders)
    neuron_ids = np.asarray(neuron_ids)
    if times.ndim != 1 or senders.shape != times.shape:
        raise ValueError("Spike times and senders must have matching one-dimensional shapes")
    if neuron_ids.ndim != 1 or len(np.unique(neuron_ids)) != len(neuron_ids):
        raise ValueError("Recorded neuron IDs must be unique")
    if not np.all(np.isin(senders, neuron_ids)):
        raise ValueError("A spike sender is outside the recorded neuron IDs")
    if total_neuron_count is not None and (total_neuron_count < len(neuron_ids) or int(total_neuron_count) != total_neuron_count):
        raise ValueError("Total recorded count cannot be smaller than known recorded IDs")
    per_cell = []
    for neuron_id in neuron_ids:
        metrics = spike_train_metrics(times[senders == neuron_id], start_ms=start_ms, stop_ms=stop_ms)
        per_cell.append({"neuron_id": int(neuron_id), **metrics})
    active_rates = np.asarray([row["rate_hz"] for row in per_cell if row["rate_hz"] > 0], dtype=float)
    total = int(total_neuron_count) if total_neuron_count is not None else len(per_cell)
    rates = np.concatenate([np.asarray([row["rate_hz"] for row in per_cell], dtype=float), np.zeros(total - len(per_cell))])
    summary = {
        "population_mean_rate_hz": float(np.mean(rates)) if rates.size else float("nan"),
        "active_neuron_median_rate_hz": float(np.median(active_rates)) if active_rates.size else float("nan"),
        "silent_fraction": float(np.mean(rates == 0)) if rates.size else float("nan"),
        "neuron_count": total,
        "active_neuron_count": int(active_rates.size),
        "known_neuron_id_count": len(per_cell),
        "isi_valid_neuron_count": sum(row["isi_count"] > 0 for row in per_cell),
    }
    return summary, per_cell


def pause_transfer_metrics(times_ms, *, pause_start_ms: float, pause_stop_ms: float) -> dict[str, float]:
    duration = pause_stop_ms - pause_start_ms
    baseline = spike_train_metrics(
        times_ms, start_ms=pause_start_ms - duration, stop_ms=pause_start_ms
    )["rate_hz"]
    pause = spike_train_metrics(times_ms, start_ms=pause_start_ms, stop_ms=pause_stop_ms)["rate_hz"]
    rebound = spike_train_metrics(
        times_ms, start_ms=pause_stop_ms, stop_ms=pause_stop_ms + min(duration, 100.0)
    )["rate_hz"]
    return {
        "baseline_rate_hz": baseline,
        "pause_rate_hz": pause,
        "pause_depth": float((baseline - pause) / baseline) if baseline > 0 else float("nan"),
        "rebound_peak_hz": rebound,
    }
