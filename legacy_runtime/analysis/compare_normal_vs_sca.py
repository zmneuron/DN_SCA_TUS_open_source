"""
Normal vs SCA (baseline) comparison script.

This script compares two simulation output .h5 files:
- Normal: dentate_nucleus_20260107.h5
- SCA:    dentate_nucleus_20260108SCA.h5

Outputs (default under paper_figures/compare_normal_vs_sca/):
- Per-neuron spike stats CSV (Normal/SCA)
- Summary table CSV with median/IQR, delta/ratio, effect size (Cliff's delta)
- Overlay figures: PSTH, PSD, spike metric distributions
- Mechanism overlays: Ca_real + selected currents (I_*)

Design goals:
- Clear, "same-axis" comparisons for Normal vs SCA
- Diverse metrics (rate, irregularity, burst/pause, PSD/bandpower, Ca/currents)
- No dependency on pandas/scipy (optional if available)
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import h5py
import numpy as np
import matplotlib.pyplot as plt

# Optional SciPy for p-values; fall back to a lightweight numpy implementation if unavailable.
try:
    from scipy.stats import mannwhitneyu as _mw_u  # type: ignore

    _HAS_SCIPY_STATS_P = True
except Exception:
    _mw_u = None
    _HAS_SCIPY_STATS_P = False

# Workaround: when running on Windows (or via UNC paths to WSL), HDF5 file locking can fail.
# Disabling locking is safe for our read-only workflow here.
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")


# --- Import helpers from paper_plot_spike.py (same folder) without making this folder a package ---
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

try:
    import paper_plot_spike as pps  # type: ignore
except Exception as e:
    raise RuntimeError(
        "Failed to import dn_tus_simulation_results/paper_plot_spike.py. "
        "Run this script from the repo root with Python, or verify the file exists."
    ) from e

try:
    from paper_results._settings import (
        ACTIVE_WINDOW_RATE_POLICY,
        CANONICAL_RATE_POLICY,
        KNOWN_POPULATION_SIZES,
        PSTH_RATE_POLICY,
        ZERO_PAD_POPULATION_METRICS,
    )
except Exception:
    ACTIVE_WINDOW_RATE_POLICY = "active_window_active_only"
    CANONICAL_RATE_POLICY = "population_with_silent_zero_fill"
    PSTH_RATE_POLICY = CANONICAL_RATE_POLICY
    KNOWN_POPULATION_SIZES = {
        "Purkinje Cell": 360,
        "DN Excitatory": 225,
        "DN Inhibitory": 149,
        "IO": 112,
    }
    ZERO_PAD_POPULATION_METRICS = {"mfr_hz", "n_spikes", "inst_freq_mean_hz"}


# ----------------------------- Defaults -----------------------------
DEFAULT_NORMAL_H5 = os.path.join("dn_tus_simulation_results", "dentate_nucleus_20260107.h5")
DEFAULT_SCA_H5 = os.path.join("dn_tus_simulation_results", "dentate_nucleus_20260108SCA.h5")
DEFAULT_OUTDIR = os.path.join("paper_figures", "compare_normal_vs_sca")

DEFAULT_CELL_TYPES = ("DN Excitatory", "DN Inhibitory", "Purkinje Cell")
DEFAULT_SPIKE_METRICS = (
    "mfr_hz",
    "cv2",
    "burst_index",
    "pause_rate_hz",
    "pause_mean_ms",
    "pause_max_ms",
)

# PSD bandpower defaults (Hz)
DEFAULT_BANDS = (
    (1.0, 4.0),
    (4.0, 8.0),
    (8.0, 12.0),
    (12.0, 30.0),
    (30.0, 80.0),
)

# Mechanism currents defaults
DEFAULT_CURRENTS = ("I_AHP", "I_Ca_tot", "I_VGCC", "I_syn")

# Consistent figure sizing for stack plots (PSTH / Ca_real): same width & height
STACK_FIGSIZE = (9, 7)


# ----------------------------- Utilities -----------------------------
def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _finite_array(x: Iterable[float]) -> np.ndarray:
    a = np.asarray(list(x), dtype=float)
    a = a[np.isfinite(a)]
    return a


def _median_iqr(x: np.ndarray) -> Tuple[float, float, float]:
    if x.size == 0:
        return (np.nan, np.nan, np.nan)
    return (float(np.nanmedian(x)), float(np.nanpercentile(x, 25)), float(np.nanpercentile(x, 75)))


def cliff_delta(x: np.ndarray, y: np.ndarray) -> float:
    """
    Cliff's delta effect size: P(X>Y) - P(X<Y), ranges [-1, 1].
    Interpretable and robust for non-normal data.
    """
    x = _finite_array(x)
    y = _finite_array(y)
    if x.size == 0 or y.size == 0:
        return np.nan
    # O(n*m) but n~hundreds here; acceptable. Use vectorization.
    # Compare each x to all y
    gt = 0
    lt = 0
    for xv in x:
        gt += int(np.sum(xv > y))
        lt += int(np.sum(xv < y))
    denom = float(x.size * y.size)
    return float((gt - lt) / denom) if denom > 0 else np.nan


def safe_ratio(a: float, b: float) -> float:
    if not np.isfinite(a) or not np.isfinite(b) or b == 0.0:
        return np.nan
    return float(a / b)


def safe_percent_change(new: float, base: float) -> float:
    """
    Percent change: (new-base)/base*100. Returns NaN if base is invalid/zero.
    """
    if not np.isfinite(new) or not np.isfinite(base) or base == 0.0:
        return np.nan
    return float((new - base) / base * 100.0)


def _psth_ymax(*series: np.ndarray, user_min: float = 80.0) -> tuple[float, bool]:
    pooled = np.concatenate([np.asarray(s, dtype=float).ravel() for s in series if np.asarray(s).size])
    pooled = pooled[np.isfinite(pooled)]
    if pooled.size == 0:
        return float(user_min), False
    p99 = float(np.nanpercentile(pooled, 99))
    observed_max = float(np.nanmax(pooled))
    fullscale = max(float(user_min), p99 * 1.2, observed_max * 1.02)
    return float(fullscale), observed_max > float(user_min) + 1e-9


def canonical_population_size(cell_type: str, active_count: int = 0) -> int:
    known = KNOWN_POPULATION_SIZES.get(cell_type)
    if known is None:
        return int(active_count)
    return int(max(int(known), int(active_count)))


def metric_values_by_policy(
    rows: Sequence[Dict[str, object]],
    metric: str,
    cell_type: str,
    rate_policy: str,
) -> np.ndarray:
    values = _finite_array([r.get(metric, np.nan) for r in rows])
    if rate_policy != CANONICAL_RATE_POLICY or metric not in ZERO_PAD_POPULATION_METRICS:
        return values

    n_total = canonical_population_size(cell_type, values.size)
    if n_total <= 0:
        return np.array([], dtype=float)
    padded = np.zeros(n_total, dtype=float)
    n_copy = min(values.size, n_total)
    if n_copy > 0:
        padded[:n_copy] = values[:n_copy]
    return padded


def save_csv_rows(path: str, rows: List[Dict[str, object]]) -> None:
    if not rows:
        return
    _ensure_dir(os.path.dirname(path))
    # stable columns: identifiers first
    front = [c for c in ("condition", "file", "cell_type", "metric") if any(c in r for r in rows)]
    seen = set(front)
    cols = list(front)
    for r in rows:
        for k in r.keys():
            if k not in seen:
                cols.append(k)
                seen.add(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


@dataclass
class ConditionData:
    name: str
    h5_path: str
    duration_ms: float
    metadata: Dict[str, object]
    spike_times_by_type: Dict[str, np.ndarray]
    spike_senders_by_type: Dict[str, np.ndarray]


def load_spikes_by_type(h5_path: str, cell_types: Sequence[str]) -> ConditionData:
    """
    Load spike times/senders and aggregate them by cell type.
    Uses recorder name heuristic, with sender-range fallback from paper_plot_spike.
    """
    spike_times_by_type: Dict[str, List[np.ndarray]] = {ct: [] for ct in cell_types}
    spike_senders_by_type: Dict[str, List[np.ndarray]] = {ct: [] for ct in cell_types}

    metadata: Dict[str, object] = {}
    with h5py.File(h5_path, "r") as f:
        duration = float(f["metadata"].attrs.get("duration_ms", 1200.0))
        if "metadata" in f:
            metadata = {k: f["metadata"].attrs[k] for k in f["metadata"].attrs.keys()}
        if "recorders" not in f:
            raise RuntimeError(f"No 'recorders' group found in {h5_path}")

        for rec_name in f["recorders"]:
            if "spike" not in rec_name.lower():
                continue
            grp = f["recorders"][rec_name]
            if "times" not in grp or "senders" not in grp:
                continue
            times = np.asarray(grp["times"][:], dtype=float)
            senders = np.asarray(grp["senders"][:])
            if times.size == 0 or senders.size == 0:
                continue

            ct = pps.identify_neuron_human_readable(rec_name)
            if ct == "Other":
                ct = pps.identify_neuron_from_senders(senders)
            if ct not in spike_times_by_type:
                # ignore IO/MF/etc for baseline comparison unless requested
                continue
            spike_times_by_type[ct].append(times)
            spike_senders_by_type[ct].append(senders)

    # concatenate
    times_out: Dict[str, np.ndarray] = {}
    senders_out: Dict[str, np.ndarray] = {}
    for ct in cell_types:
        if spike_times_by_type[ct]:
            times_out[ct] = np.concatenate(spike_times_by_type[ct]).astype(float, copy=False)
            senders_out[ct] = np.concatenate(spike_senders_by_type[ct])
        else:
            times_out[ct] = np.array([], dtype=float)
            senders_out[ct] = np.array([], dtype=int)

    return ConditionData(
        name=os.path.splitext(os.path.basename(h5_path))[0],
        h5_path=h5_path,
        duration_ms=duration,
        metadata=metadata,
        spike_times_by_type=times_out,
        spike_senders_by_type=senders_out,
    )


def compute_per_neuron_spike_stats(
    cond: str,
    data: ConditionData,
    cell_types: Sequence[str],
    t0_ms: float,
    t1_ms: float,
) -> Tuple[List[Dict[str, object]], Dict[str, List[Dict[str, object]]]]:
    """
    Return:
    - flat rows: one row per neuron across all cell types
    - by-type rows: {cell_type: [rows...]}
    """
    rows_all: List[Dict[str, object]] = []
    rows_by_type: Dict[str, List[Dict[str, object]]] = {ct: [] for ct in cell_types}

    for ct in cell_types:
        times = data.spike_times_by_type.get(ct, np.array([], dtype=float))
        senders = data.spike_senders_by_type.get(ct, np.array([], dtype=int))
        if times.size == 0 or senders.size == 0:
            continue

        per_neuron = pps.summarize_spike_stats_per_neuron(
            times, senders, duration_ms=float(data.duration_ms), t0=float(t0_ms), t1=float(t1_ms)
        )
        for r in per_neuron:
            r2 = dict(r)
            r2.update(
                {
                    "condition": cond,
                    "file": data.name,
                    "run_id": str(data.metadata.get("run_id", data.name)),
                    "source_h5": data.h5_path,
                    "cell_type": ct,
                    "analysis_start_ms": float(t0_ms),
                    "analysis_end_ms": float(t1_ms),
                }
            )
            rows_all.append(r2)
            rows_by_type[ct].append(r2)

    return rows_all, rows_by_type


def compute_psth(
    times_ms: np.ndarray,
    senders: np.ndarray,
    duration_ms: float,
    bin_ms: float,
    t_min_ms: float = 0.0,
    t_max_ms: Optional[float] = None,
    population_size: Optional[int] = None,
) -> Tuple[np.ndarray, np.ndarray, int]:
    """
    Population firing rate PSTH in Hz per neuron.
    Returns: (bin_centers_ms, fr_hz, n_neurons)
    """
    if t_max_ms is None:
        t_max_ms = duration_ms
    t0, t1 = float(t_min_ms), float(min(duration_ms, t_max_ms))
    if t1 <= t0:
        return np.array([]), np.array([]), 0

    times = np.asarray(times_ms, dtype=float)
    senders = np.asarray(senders)
    if population_size is not None:
        n_neurons = int(max(0, population_size))
    else:
        n_neurons = int(np.unique(senders).size) if senders.size else 0
    if n_neurons <= 0:
        return np.array([]), np.array([]), 0

    m = (times >= t0) & (times <= t1)
    times = times[m]

    bins = np.arange(t0, t1 + float(bin_ms), float(bin_ms))
    hist, edges = np.histogram(times, bins=bins)
    fr = hist / (float(bin_ms) / 1000.0) / float(n_neurons)
    centers = (edges[:-1] + edges[1:]) / 2.0
    return centers, fr.astype(float), n_neurons


def compute_psth_mean_std(
    times_ms: np.ndarray,
    senders: np.ndarray,
    duration_ms: float,
    bin_ms: float,
    t_min_ms: float = 0.0,
    t_max_ms: Optional[float] = None,
    population_size: Optional[int] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """
    Per-neuron PSTH -> mean±SEM across neurons for shading (more stable than std bands).
    Returns: (bin_centers_ms, fr_mean_hz, fr_sem_hz, n_neurons)
    Notes:
    - Neuron set is inferred from unique sender IDs present in the data window.
    - This matches the existing PSTH policy in this script (normalize by active neurons).
    """
    if t_max_ms is None:
        t_max_ms = duration_ms
    t0, t1 = float(t_min_ms), float(min(duration_ms, t_max_ms))
    if t1 <= t0:
        return np.array([]), np.array([]), np.array([]), 0

    times = np.asarray(times_ms, dtype=float)
    senders = np.asarray(senders)
    if population_size is not None:
        n_neurons = int(max(0, population_size))
        neuron_ids = np.arange(n_neurons, dtype=np.int64)
    else:
        neuron_ids = np.unique(senders)
        n_neurons = int(neuron_ids.size)
    if n_neurons <= 0:
        return np.array([]), np.array([]), np.array([]), 0

    m = (times >= t0) & (times <= t1)
    times = times[m]
    senders = senders[m]

    bins = np.arange(t0, t1 + float(bin_ms), float(bin_ms))
    centers = (bins[:-1] + bins[1:]) / 2.0

    # Compute per-neuron firing rate in each bin
    fr_mat = np.zeros((n_neurons, centers.size), dtype=float)
    if times.size == 0 or senders.size == 0:
        return centers, np.zeros(centers.size, dtype=float), np.zeros(centers.size, dtype=float), n_neurons

    for i, gid in enumerate(np.unique(senders) if population_size is not None else neuron_ids):
        tt = times[senders == gid]
        if tt.size == 0:
            continue
        hist, _ = np.histogram(tt, bins=bins)
        fr_mat[i, :] = hist / (float(bin_ms) / 1000.0)  # Hz for that neuron

    fr_mean = np.mean(fr_mat, axis=0)
    fr_std = np.std(fr_mat, axis=0, ddof=0)
    fr_sem = fr_std / float(np.sqrt(max(1, n_neurons)))
    return centers, fr_mean, fr_sem, n_neurons


def mean_firing_rate_in_window(
    times_ms: np.ndarray,
    senders: np.ndarray,
    t0_ms: float,
    t1_ms: float,
    population_size: Optional[int] = None,
) -> Tuple[float, int]:
    """
    Mean firing rate (Hz) per neuron in [t0_ms, t1_ms], computed from spike counts:
      FR = total_spikes_in_window / window_s / N_neurons
    N_neurons is inferred from unique sender IDs available in the full dataset (not just within window),
    so silent neurons (no spikes at all) are not counted, but neurons silent only within the window are.
    Returns: (mean_fr_hz, n_neurons)
    """
    times = np.asarray(times_ms, dtype=float)
    senders = np.asarray(senders)
    if population_size is not None:
        n_neurons = int(max(0, population_size))
    else:
        n_neurons = int(np.unique(senders).size) if senders.size else 0
    if n_neurons <= 0:
        return (np.nan, 0)
    t0, t1 = float(t0_ms), float(t1_ms)
    if t1 <= t0:
        return (np.nan, n_neurons)
    m = (times >= t0) & (times <= t1)
    n_spikes = int(np.sum(m))
    win_s = (t1 - t0) / 1000.0
    if win_s <= 0.0:
        return (np.nan, n_neurons)
    return (float(n_spikes / win_s / float(n_neurons)), n_neurons)


def psth_metrics(centers_ms: np.ndarray, fr_hz: np.ndarray) -> Dict[str, float]:
    if centers_ms.size == 0 or fr_hz.size == 0:
        return {
            "psth_peak_hz": np.nan,
            "psth_peak_time_ms": np.nan,
            "psth_auc_spikes_per_neuron": np.nan,
            "psth_mean_hz": np.nan,
        }
    peak_idx = int(np.nanargmax(fr_hz))
    peak = float(fr_hz[peak_idx])
    t_peak = float(centers_ms[peak_idx])
    # AUC: integrate FR over time -> spikes/neuron in that window (Hz * s)
    dt_s = float(np.nanmedian(np.diff(centers_ms)) / 1000.0) if centers_ms.size > 1 else np.nan
    auc = float(np.nansum(fr_hz * dt_s)) if np.isfinite(dt_s) else np.nan
    return {
        "psth_peak_hz": peak,
        "psth_peak_time_ms": t_peak,
        "psth_auc_spikes_per_neuron": auc,
        "psth_mean_hz": float(np.nanmean(fr_hz)),
    }


def _moving_average_with_edge_padding(y: np.ndarray, window_bins: int) -> np.ndarray:
    """
    Moving average that avoids edge drop artifacts by padding with edge values.
    Returns same-length array.
    """
    y = np.asarray(y, dtype=float)
    if y.size < 3:
        return y
    w = int(max(1, window_bins))
    if w == 1:
        return y
    if w % 2 == 0:
        w += 1
    pad = w // 2
    ypad = np.pad(y, (pad, pad), mode="edge")
    k = np.ones(w, dtype=float) / float(w)
    return np.convolve(ypad, k, mode="valid")


def compute_psd_from_fr(
    times_ms: np.ndarray,
    senders: np.ndarray,
    duration_ms: float,
    t0_ms: float,
    t1_ms: float,
    bin_ms: float,
    max_hz: float,
    population_size: Optional[int] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Build FR at bin_ms resolution in [t0_ms, t1_ms], then compute PSD density.
    """
    t0, t1 = float(max(0.0, t0_ms)), float(min(duration_ms, t1_ms))
    if t1 <= t0:
        return np.array([]), np.array([])

    centers, fr_hz, n_neurons = compute_psth(
        times_ms,
        senders,
        duration_ms,
        bin_ms=bin_ms,
        t_min_ms=t0,
        t_max_ms=t1,
        population_size=population_size,
    )
    if fr_hz.size == 0 or n_neurons <= 0:
        return np.array([]), np.array([])

    fs_hz = 1000.0 / float(bin_ms)
    freqs, pxx = pps.compute_psd_density(fr_hz, fs_hz, nperseg=pps.PSD_NPERSEG, noverlap=pps.PSD_NOVERLAP)
    if freqs.size == 0:
        return np.array([]), np.array([])
    m = freqs <= float(max_hz)
    return np.asarray(freqs[m], dtype=float), np.asarray(pxx[m], dtype=float)


def bandpower(freqs: np.ndarray, pxx: np.ndarray, f_lo: float, f_hi: float) -> float:
    freqs = np.asarray(freqs, dtype=float)
    pxx = np.asarray(pxx, dtype=float)
    m = (freqs >= float(f_lo)) & (freqs <= float(f_hi)) & np.isfinite(pxx)
    if not np.any(m):
        return np.nan
    return float(np.trapz(pxx[m], freqs[m]))


def aggregate_by_time(times: np.ndarray, values: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Aggregate samples by identical time values. Returns (unique_times_sorted, mean, std).
    No pandas dependency; O(n log n) due to unique.
    """
    t = np.asarray(times, dtype=float)
    v = np.asarray(values, dtype=float)
    m = np.isfinite(t) & np.isfinite(v)
    t = t[m]
    v = v[m]
    if t.size == 0:
        return np.array([]), np.array([]), np.array([])
    ut, inv = np.unique(t, return_inverse=True)
    counts = np.bincount(inv)
    s1 = np.bincount(inv, weights=v)
    s2 = np.bincount(inv, weights=v * v)
    mean = s1 / np.maximum(counts, 1)
    var = s2 / np.maximum(counts, 1) - mean * mean
    var = np.maximum(var, 0.0)
    std = np.sqrt(var)
    return ut, mean, std


def load_analog_by_type(
    h5_path: str,
    cell_types: Sequence[str],
    currents: Sequence[str],
) -> Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]]:
    """
    Return nested dict:
      data[cell_type][var] = (times_ms, mean, std)
    Only includes variables found in the file.
    """
    raw: Dict[str, Dict[str, List[Tuple[np.ndarray, np.ndarray]]]] = {ct: {} for ct in cell_types}
    want_vars = ("Ca_real",) + tuple(currents)

    with h5py.File(h5_path, "r") as f:
        if "recorders" not in f:
            return {ct: {} for ct in cell_types}
        for rec_name in f["recorders"]:
            grp = f["recorders"][rec_name]
            keys = list(grp.keys())
            if "times" not in keys or "senders" not in keys:
                continue
            # analog recorders: must contain Ca_real or I_*
            has_any = ("Ca_real" in keys) or any(k.startswith("I_") for k in keys)
            if not has_any:
                continue

            times = np.asarray(grp["times"][:], dtype=float)
            senders = np.asarray(grp["senders"][:])
            if times.size == 0:
                continue

            ct = pps.identify_neuron_human_readable(rec_name)
            if ct == "Other":
                ct = pps.identify_neuron_from_senders(senders)
            if ct not in raw:
                continue

            for var in want_vars:
                if var in grp:
                    vals = np.asarray(grp[var][:], dtype=float)
                    if vals.size != times.size:
                        continue
                    raw[ct].setdefault(var, [])
                    raw[ct][var].append((times, vals))

    out: Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]] = {ct: {} for ct in cell_types}
    for ct in cell_types:
        for var, chunks in raw[ct].items():
            t_cat = np.concatenate([c[0] for c in chunks]) if chunks else np.array([])
            v_cat = np.concatenate([c[1] for c in chunks]) if chunks else np.array([])
            ut, mu, sd = aggregate_by_time(t_cat, v_cat)
            out[ct][var] = (ut, mu, sd)
    return out


def analog_metrics(t_ms: np.ndarray, mean: np.ndarray, t0_ms: float, t1_ms: float) -> Dict[str, float]:
    if t_ms.size == 0 or mean.size == 0:
        return {"mean": np.nan, "peak": np.nan, "t_peak_ms": np.nan, "auc": np.nan}
    t0, t1 = float(t0_ms), float(t1_ms)
    m = (t_ms >= t0) & (t_ms <= t1)
    if not np.any(m):
        return {"mean": np.nan, "peak": np.nan, "t_peak_ms": np.nan, "auc": np.nan}
    tt = t_ms[m]
    yy = mean[m]
    peak_idx = int(np.nanargmax(yy))
    peak = float(yy[peak_idx])
    t_peak = float(tt[peak_idx])
    auc = float(np.trapz(yy, tt / 1000.0))  # integrate over seconds
    return {"mean": float(np.nanmean(yy)), "peak": peak, "t_peak_ms": t_peak, "auc": auc}


# ----------------------------- Plot helpers -----------------------------
def setup_matplotlib_style() -> None:
    plt.rcParams.update(
        {
            "font.size": 9,
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "Liberation Serif", "DejaVu Serif"],
            "axes.spines.top": False,
            "axes.spines.right": False,
            "legend.frameon": False,
        }
    )


# Swap colors per request:
# - Normal: blue
# - SCA:    red
NORMAL_COLOR = "#28437d"
SCA_COLOR = "#b34557"


def _to_short_cell_label(ct: str) -> str:
    return {"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct)


def _darken_hex(color_hex: str, factor: float = 0.65) -> str:
    """
    Darken a hex color by multiplying RGB by factor (0..1).
    Returns hex string like "#RRGGBB". Falls back to input on parse errors.
    """
    try:
        s = str(color_hex).lstrip("#")
        if len(s) != 6:
            return color_hex
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        f = float(factor)
        f = max(0.0, min(1.0, f))
        r2 = int(max(0, min(255, round(r * f))))
        g2 = int(max(0, min(255, round(g * f))))
        b2 = int(max(0, min(255, round(b * f))))
        return f"#{r2:02x}{g2:02x}{b2:02x}"
    except Exception:
        return color_hex


def _normal_cdf(z: float) -> float:
    # Standard normal CDF via error function (no SciPy dependency)
    try:
        import math

        return 0.5 * (1.0 + math.erf(float(z) / 2**0.5))
    except Exception:
        return float("nan")


def mann_whitney_u_pvalue(x: np.ndarray, y: np.ndarray) -> float:
    """
    Two-sided Mann–Whitney U p-value.
    - If SciPy is available, use scipy.stats.mannwhitneyu (exact/asymptotic as SciPy chooses).
    - Otherwise, use a normal approximation (with continuity correction; no tie correction).
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    x = x[np.isfinite(x)]
    y = y[np.isfinite(y)]
    if x.size == 0 or y.size == 0:
        return np.nan

    if _HAS_SCIPY_STATS_P and _mw_u is not None:
        try:
            res = _mw_u(x, y, alternative="two-sided")
            return float(res.pvalue)
        except Exception:
            pass

    # Fallback: asymptotic approximation
    n1 = int(x.size)
    n2 = int(y.size)
    if n1 < 2 or n2 < 2:
        return np.nan

    # Rank all values (average ranks for ties)
    z = np.concatenate([x, y])
    order = np.argsort(z, kind="mergesort")
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, z.size + 1, dtype=float)

    # average ranks for ties
    zs = z[order]
    i = 0
    while i < zs.size:
        j = i + 1
        while j < zs.size and zs[j] == zs[i]:
            j += 1
        if j - i > 1:
            r_mean = float(np.mean(ranks[order][i:j]))
            ranks[order[i:j]] = r_mean
        i = j

    r1 = float(np.sum(ranks[:n1]))  # ranks for x (since x placed first in concat)
    u1 = r1 - (n1 * (n1 + 1)) / 2.0
    u2 = float(n1 * n2) - u1
    u = min(u1, u2)

    mu = n1 * n2 / 2.0
    sigma = (n1 * n2 * (n1 + n2 + 1) / 12.0) ** 0.5
    if sigma <= 0:
        return np.nan

    # continuity correction
    z_stat = (u - mu + 0.5) / sigma
    p = 2.0 * (1.0 - _normal_cdf(abs(z_stat)))
    return float(p)


def format_p_value(p: float) -> str:
    if not np.isfinite(p):
        return "p=n/a"
    if p < 1e-4:
        return "p<1e-4"
    if p < 1e-3:
        return "p<0.001"
    return f"p={p:.3f}"


def plot_raincloud_compare(
    ax: plt.Axes,
    data_a: Dict[str, np.ndarray],
    data_b: Dict[str, np.ndarray],
    label_a: str,
    label_b: str,
    title: str,
    y_label: str,
    cell_types: Sequence[str],
    show_pvalues: bool = False,
) -> None:
    """
    Raincloud-style plot:
    - Half violin (KDE-like distribution) + boxplot + jittered raw points
    - Separated layout at each x-tick: Normal group on the left, SCA group on the right (no overlap)
    - Colors:
      - Normal: NORMAL_COLOR
      - SCA:    SCA_COLOR
    """
    rng = np.random.default_rng(42)  # stable jitter for reproducible figures

    # Center positions for each cell type tick
    # Increase spacing between cell types (DN_E / DN_I / PC) for clearer separation
    cell_gap = 1.25
    xs = np.arange(len(cell_types), dtype=float) * cell_gap
    # Split Normal/SCA into two non-overlapping groups per cell type
    group_dx = 0.24

    # Within each condition group: [box]  gap  [half-violin + dots]
    box_to_violin_gap = 0.14
    violin_width = 0.55
    box_width = 0.15
    dot_size = 5
    # Y-axis trimming: keep the central 98% by default (trim 1% each tail).
    # This improves readability by de-emphasizing extreme outliers.
    trim_low_q = 0.01
    trim_high_q = 0.99

    def _finite(arr: np.ndarray) -> np.ndarray:
        arr = np.asarray(arr, dtype=float)
        return arr[np.isfinite(arr)]

    def _make_half_violin(parts, side: str) -> None:
        # Cut the default symmetric violin into half by clipping polygon vertices in-place.
        for pc in parts.get("bodies", []):
            paths = pc.get_paths()
            if not paths:
                continue
            v = paths[0].vertices
            if v.size == 0:
                continue
            m = float(np.mean(v[:, 0]))  # center x of this violin
            if side == "left":
                v[:, 0] = np.clip(v[:, 0], -np.inf, m)  # keep left half, flatten right
            elif side == "right":
                v[:, 0] = np.clip(v[:, 0], m, np.inf)  # keep right half, flatten left

    def _draw_one_condition_per_type(
        arrays: List[np.ndarray],
        box_positions: np.ndarray,
        violin_positions: np.ndarray,
        color: str,
        label: str,
        jitter_span: Tuple[float, float],
    ) -> None:
        arrays = [_finite(a) for a in arrays]

        # Filter out empty arrays for violin/box plots, but keep track of original positions
        # Create plotting arrays and positions only for non-empty data
        non_empty_indices = [i for i, arr in enumerate(arrays) if arr.size > 0]
        plotting_arrays = [arrays[i] for i in non_empty_indices]
        plotting_violin_positions = violin_positions[non_empty_indices] if non_empty_indices else np.array([])
        plotting_box_positions = box_positions[non_empty_indices] if non_empty_indices else np.array([])

        # Only draw violin and box plots if we have at least one non-empty array
        if plotting_arrays:
            # Half violin (background)
            parts = ax.violinplot(
                plotting_arrays,
                positions=plotting_violin_positions,
                widths=violin_width,
                showmeans=False,
                showmedians=False,
                showextrema=False,
            )
            # Match reference: keep RIGHT half (flat edge on the left), and place violin to the right of the box.
            _make_half_violin(parts, side="right")
            for body in parts.get("bodies", []):
                body.set_facecolor(color)
                body.set_edgecolor("none")
                body.set_alpha(0.22)
                body.set_zorder(1)

            # Boxplot (foreground) - placed to the LEFT of the violin, with a small gap
            bp = ax.boxplot(
                plotting_arrays,
                positions=plotting_box_positions,
                widths=box_width,
                patch_artist=True,
                showfliers=False,
                showmeans=True,
                # IMPORTANT: many metrics (e.g., burst_index) can have IQR==0 (most values are 0),
                # which collapses the "box" into a line. If linewidth=0, it looks like the box is missing.
                # Keep a visible edge so collapsed boxes are still visible.
                boxprops=dict(facecolor=color, alpha=0.88, edgecolor=color, linewidth=1.1),
                # Median line: use a darker tone of the same color (instead of white).
                medianprops=dict(color=_darken_hex(color, factor=0.55), linewidth=1.7),
                whiskerprops=dict(color=color, linewidth=1.0),
                capprops=dict(color=color, linewidth=1.0),
                meanprops=dict(marker="o", markerfacecolor="white", markeredgecolor=color, markersize=4.8, linewidth=0.8),
            )
            # Ensure boxes stay on top
            for k in ("boxes", "whiskers", "caps", "medians", "means"):
                for art in bp.get(k, []):
                    try:
                        art.set_zorder(3 if k != "means" else 4)
                    except Exception:
                        pass

        # Jittered raw points: keep them inside the half-violin side (no overlap with the other condition)
        j0, j1 = float(jitter_span[0]), float(jitter_span[1])
        for x0, arr in zip(violin_positions, arrays):
            if arr.size == 0:
                continue
            # Always to the RIGHT side (inside the kept half-violin), plus tiny jitter
            x = x0 + rng.uniform(j0, j1, size=arr.size) + rng.normal(0.0, 0.01, size=arr.size)
            ax.scatter(
                x,
                arr,
                s=dot_size,
                c=color,
                alpha=0.4,
                edgecolors="none",
                zorder=2,
            )

        # Legend handle
        ax.plot([], [], color=color, lw=5, alpha=0.95, label=label)

    arrays_a = [data_a.get(ct, np.array([], dtype=float)) for ct in cell_types]
    arrays_b = [data_b.get(ct, np.array([], dtype=float)) for ct in cell_types]

    group_center_a = xs - group_dx  # Normal group centers (left of tick)
    group_center_b = xs + group_dx  # SCA group centers (right of tick)

    # Within each group: box on the left, half-violin on the right (as in reference)
    box_pos_a = group_center_a - (box_to_violin_gap / 2.0)
    vio_pos_a = group_center_a + (box_to_violin_gap / 2.0)
    box_pos_b = group_center_b - (box_to_violin_gap / 2.0)
    vio_pos_b = group_center_b + (box_to_violin_gap / 2.0)

    _draw_one_condition_per_type(
        arrays_a,
        box_positions=box_pos_a,
        violin_positions=vio_pos_a,
        color=NORMAL_COLOR,
        label=label_a,
        jitter_span=(0.02, 0.16),
    )
    _draw_one_condition_per_type(
        arrays_b,
        box_positions=box_pos_b,
        violin_positions=vio_pos_b,
        color=SCA_COLOR,
        label=label_b,
        jitter_span=(0.02, 0.16),
    )

    ax.set_xticks(xs)
    ax.set_xticklabels([_to_short_cell_label(ct) for ct in cell_types])
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(True, axis="y", alpha=0.20, linestyle="--")
    # Keep legend fixed to top-right for consistent paper-style layout
    ax.legend(loc="upper right", fontsize=8)

    # Set y-limits to show the central distribution (trim extremes)
    pooled = np.concatenate([_finite(a) for a in arrays_a + arrays_b]) if (arrays_a or arrays_b) else np.array([], dtype=float)
    pooled = pooled[np.isfinite(pooled)]
    if pooled.size >= 5:
        lo = float(np.quantile(pooled, trim_low_q))
        hi = float(np.quantile(pooled, trim_high_q))
        if np.isfinite(lo) and np.isfinite(hi) and hi > lo:
            pad = 0.03 * (hi - lo)
            ax.set_ylim(lo - pad, hi + pad)

    # Optional p-values (per cell type: Normal vs SCA)
    if show_pvalues:
        y0, y1 = ax.get_ylim()
        yr = float(y1 - y0) if np.isfinite(y1 - y0) else 1.0
        y_text = float(y1 - 0.06 * yr)
        for x_tick, ct in zip(xs, cell_types):
            a = np.asarray(data_a.get(ct, np.array([], dtype=float)), dtype=float)
            b = np.asarray(data_b.get(ct, np.array([], dtype=float)), dtype=float)
            p = mann_whitney_u_pvalue(a, b)
            ax.text(
                float(x_tick),
                y_text,
                format_p_value(p),
                ha="center",
                va="top",
                fontsize=8.5,
                color="#222222",
            )


def plot_overlay_lines(
    ax: plt.Axes,
    x: np.ndarray,
    y_a: np.ndarray,
    y_b: np.ndarray,
    label_a: str,
    label_b: str,
    color: str,
    title: str,
    y_label: str,
) -> None:
    ax.plot(x, y_a, color=color, lw=1.8, label=label_a)
    ax.plot(x, y_b, color=color, lw=1.8, ls="--", label=label_b)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(True, alpha=0.25)


# ----------------------------- Main pipeline -----------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Normal vs SCA baseline simulation outputs.")
    parser.add_argument("--normal", default=DEFAULT_NORMAL_H5, help="Path to Normal .h5")
    parser.add_argument("--sca", default=DEFAULT_SCA_H5, help="Path to SCA .h5")
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR, help="Output directory")
    # Default analysis window aligned with your requested comparison window (baseline vs baseline):
    # - Used by Figure_Compare_PSD.png and Figure_Compare_SpikeMetrics.png (and the summary tables they rely on).
    parser.add_argument("--t0", type=float, default=800.0, help="Analysis window start (ms) for per-neuron stats/PSD/analog metrics")
    parser.add_argument("--t1", type=float, default=1200.0, help="Analysis window end (ms) for per-neuron stats/PSD/analog metrics")
    parser.add_argument("--psth_bin_ms", type=float, default=10.0, help="PSTH bin width (ms)")
    parser.add_argument(
        "--psth_smooth_ms",
        type=float,
        default=30.0,
        help="PSTH smoothing window (ms) for mean/SEM curves. Smaller => more fluctuations (default: 30ms).",
    )
    parser.add_argument("--psd_bin_ms", type=float, default=1.0, help="PSD FR bin width (ms)")
    parser.add_argument("--psd_max_hz", type=float, default=100.0, help="PSD max frequency (Hz)")
    parser.add_argument(
        "--show_pvalues",
        action="store_true",
        help="If set, annotate per-cell-type p-values (Mann–Whitney U) on Figure_Compare_SpikeMetrics.png.",
    )
    parser.add_argument("--currents", default=",".join(DEFAULT_CURRENTS), help="Comma-separated currents to compare, e.g. I_AHP,I_syn")
    parser.add_argument("--cell_types", default=",".join(DEFAULT_CELL_TYPES), help="Comma-separated cell types to compare")
    args = parser.parse_args()

    setup_matplotlib_style()
    outdir = args.outdir
    _ensure_dir(outdir)

    cell_types = tuple([c.strip() for c in args.cell_types.split(",") if c.strip()])
    currents = tuple([c.strip() for c in args.currents.split(",") if c.strip()])

    # Load spikes
    normal = load_spikes_by_type(args.normal, cell_types=cell_types)
    sca = load_spikes_by_type(args.sca, cell_types=cell_types)
    common_duration = float(min(normal.duration_ms, sca.duration_ms))

    # Clip analysis window to available duration (baseline files usually 1200ms)
    t0, t1 = pps._clip_window(common_duration, args.t0, args.t1)

    # --- 1) Per-neuron spike stats ---
    rows_n_all, rows_n_by_type = compute_per_neuron_spike_stats("Normal", normal, cell_types, t0, t1)
    rows_s_all, rows_s_by_type = compute_per_neuron_spike_stats("SCA", sca, cell_types, t0, t1)
    save_csv_rows(os.path.join(outdir, "SpikeStatsPerNeuron_Normal.csv"), rows_n_all)
    save_csv_rows(os.path.join(outdir, "SpikeStatsPerNeuron_SCA.csv"), rows_s_all)

    # Summary tables:
    # - canonical population summary keeps the paper-facing rate policy aligned
    #   with SpikeStats (silent neurons zero-filled for rate-like metrics)
    # - active-window summary preserves the previous per-active-neuron behavior
    summary_rows: List[Dict[str, object]] = []
    active_summary_rows: List[Dict[str, object]] = []
    for ct in cell_types:
        rows_n_ct = rows_n_by_type.get(ct, [])
        rows_s_ct = rows_s_by_type.get(ct, [])
        pop_n = canonical_population_size(ct, len(rows_n_ct))
        pop_s = canonical_population_size(ct, len(rows_s_ct))
        for metric in DEFAULT_SPIKE_METRICS:
            xn_active = _finite_array([r.get(metric, np.nan) for r in rows_n_ct])
            xs_active = _finite_array([r.get(metric, np.nan) for r in rows_s_ct])
            xn = metric_values_by_policy(rows_n_ct, metric, ct, CANONICAL_RATE_POLICY)
            xs = metric_values_by_policy(rows_s_ct, metric, ct, CANONICAL_RATE_POLICY)
            n_med, n_p25, n_p75 = _median_iqr(xn)
            s_med, s_p25, s_p75 = _median_iqr(xs)
            summary_rows.append(
                {
                    "rate_policy": CANONICAL_RATE_POLICY,
                    "cell_type": ct,
                    "metric": metric,
                    "analysis_start_ms": float(t0),
                    "analysis_end_ms": float(t1),
                    "normal_median": n_med,
                    "normal_p25": n_p25,
                    "normal_p75": n_p75,
                    "sca_median": s_med,
                    "sca_p25": s_p25,
                    "sca_p75": s_p75,
                    "delta_median_sca_minus_normal": (s_med - n_med) if np.isfinite(s_med) and np.isfinite(n_med) else np.nan,
                    "ratio_median_sca_over_normal": safe_ratio(s_med, n_med),
                    "cliffs_delta_sca_vs_normal": cliff_delta(xs, xn),
                    "n_neurons_normal": int(xn.size),
                    "n_neurons_sca": int(xs.size),
                    "n_neurons_normal_active_window": int(xn_active.size),
                    "n_neurons_sca_active_window": int(xs_active.size),
                    "n_neurons_normal_population": int(pop_n),
                    "n_neurons_sca_population": int(pop_s),
                }
            )
            n_med_a, n_p25_a, n_p75_a = _median_iqr(xn_active)
            s_med_a, s_p25_a, s_p75_a = _median_iqr(xs_active)
            active_summary_rows.append(
                {
                    "rate_policy": ACTIVE_WINDOW_RATE_POLICY,
                    "cell_type": ct,
                    "metric": metric,
                    "analysis_start_ms": float(t0),
                    "analysis_end_ms": float(t1),
                    "normal_median": n_med_a,
                    "normal_p25": n_p25_a,
                    "normal_p75": n_p75_a,
                    "sca_median": s_med_a,
                    "sca_p25": s_p25_a,
                    "sca_p75": s_p75_a,
                    "delta_median_sca_minus_normal": (s_med_a - n_med_a) if np.isfinite(s_med_a) and np.isfinite(n_med_a) else np.nan,
                    "ratio_median_sca_over_normal": safe_ratio(s_med_a, n_med_a),
                    "cliffs_delta_sca_vs_normal": cliff_delta(xs_active, xn_active),
                    "n_neurons_normal": int(xn_active.size),
                    "n_neurons_sca": int(xs_active.size),
                }
            )
    save_csv_rows(os.path.join(outdir, "SummaryTable_SpikeStats.csv"), summary_rows)
    save_csv_rows(os.path.join(outdir, "SummaryTable_SpikeStats_active_window.csv"), active_summary_rows)

    # --- 1a) Plot distribution comparisons (key metrics) ---
    # Per your request: do NOT plot "Pause rate" here; use a 1x3 layout.
    metric_to_label = {
        "mfr_hz": ("MFR (Hz)", "Hz"),
        "cv2": ("Irregularity (CV2)", "CV2"),
        "burst_index": ("Burst index (ISI<10ms)", "Fraction"),
    }
    fig, axes = plt.subplots(1, 3, figsize=(14, 3), constrained_layout=True)
    axes = np.array(axes).reshape(-1)
    for ax, (metric, (title, ylab)) in zip(axes, metric_to_label.items()):
        data_n = {ct: _finite_array([r.get(metric, np.nan) for r in rows_n_by_type.get(ct, [])]) for ct in cell_types}
        data_s = {ct: _finite_array([r.get(metric, np.nan) for r in rows_s_by_type.get(ct, [])]) for ct in cell_types}
        plot_raincloud_compare(
            ax,
            data_n,
            data_s,
            "Normal",
            "SCA",
            title,
            ylab,
            cell_types,
            show_pvalues=bool(getattr(args, "show_pvalues", False)),
        )
    fig.savefig(os.path.join(outdir, "Figure_Compare_SpikeMetrics.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- 2) PSTH overlays + derived metrics ---
    psth_rows: List[Dict[str, object]] = []
    fig, axes = plt.subplots(len(cell_types), 1, figsize=STACK_FIGSIZE, sharex=True, constrained_layout=True)
    if len(cell_types) == 1:
        axes = [axes]  # type: ignore
    psth_axes = []
    # Plot only up to 1500ms (or the available simulation duration if shorter)
    psth_plot_end_ms = float(min(common_duration, 1500.0))
    # Window stats to annotate on the PSTH figure: use the analysis window (default 600-1500ms),
    # but clip to the available duration.
    psth_stat_t0, psth_stat_t1 = pps._clip_window(common_duration, args.t0, args.t1)
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        t_n, fr_n, frn_sem, nN = compute_psth_mean_std(
            normal.spike_times_by_type[ct],
            normal.spike_senders_by_type[ct],
            duration_ms=common_duration,
            bin_ms=args.psth_bin_ms,
            t_min_ms=0.0,
            t_max_ms=psth_plot_end_ms,
            population_size=pop_size,
        )
        t_s, fr_s, frs_sem, nS = compute_psth_mean_std(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            duration_ms=common_duration,
            bin_ms=args.psth_bin_ms,
            t_min_ms=0.0,
            t_max_ms=psth_plot_end_ms,
            population_size=pop_size,
        )
        if t_n.size and t_s.size:
            # enforce common x
            t_common = t_n if t_n.size <= t_s.size else t_s
            fr_n = fr_n[: t_common.size]
            fr_s = fr_s[: t_common.size]
            frn_sem = frn_sem[: t_common.size]
            frs_sem = frs_sem[: t_common.size]

            # Light smoothing for readability (paper-style): moving average
            # Use edge-padding to avoid end-of-trace drop artifacts.
            smooth_ms = float(getattr(args, "psth_smooth_ms", 30.0))
            if smooth_ms < 0:
                smooth_ms = 0.0
            w_bins = int(round(smooth_ms / float(args.psth_bin_ms))) if (float(args.psth_bin_ms) > 0 and smooth_ms > 0) else 1
            fr_n = _moving_average_with_edge_padding(fr_n, w_bins)
            fr_s = _moving_average_with_edge_padding(fr_s, w_bins)
            frn_sem = _moving_average_with_edge_padding(frn_sem, w_bins)
            frs_sem = _moving_average_with_edge_padding(frs_sem, w_bins)

            # Mean curves
            plot_overlay_lines(
                ax,
                t_common,
                fr_n,
                fr_s,
                "Normal",
                "SCA",
                c,
                title={"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct),
                y_label="FR (Hz)",
            )
            # Shaded band (mean±SEM across neurons) + clip at 0 Hz
            ax.fill_between(
                t_common,
                np.maximum(0.0, fr_n - frn_sem),
                fr_n + frn_sem,
                color=c,
                alpha=0.12,
                linewidth=0,
                zorder=0,
            )
            ax.fill_between(
                t_common,
                np.maximum(0.0, fr_s - frs_sem),
                fr_s + frs_sem,
                color=c,
                alpha=0.08,
                linewidth=0,
                zorder=0,
            )
            ax.set_xlim(0.0, psth_plot_end_ms)
            fullscale_ymax, clipped_in_zoom = _psth_ymax(fr_n, fr_s, user_min=80.0)
            ax.set_ylim(0.0, fullscale_ymax)
            psth_axes.append(
                {
                    "ax": ax,
                    "fullscale_ymax": fullscale_ymax,
                    "zoom_ymax": 80.0,
                    "clipped": clipped_in_zoom,
                    "cell_type": ct,
                }
            )
            if clipped_in_zoom:
                print(
                    f"[CLIP-CHECK] Normal vs SCA {ct}: observed max FR exceeds 80 Hz; "
                    f"fullscale_ymax={fullscale_ymax:.1f}"
                )
            if i == len(cell_types) - 1:
                ax.set_xlabel("Time (ms)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)

            # --- Annotate mean FR in 600–1500ms (or clipped) + percent change ---
            mean_n, nn_total = mean_firing_rate_in_window(
                normal.spike_times_by_type[ct],
                normal.spike_senders_by_type[ct],
                psth_stat_t0,
                psth_stat_t1,
                population_size=pop_size,
            )
            mean_s, ns_total = mean_firing_rate_in_window(
                sca.spike_times_by_type[ct],
                sca.spike_senders_by_type[ct],
                psth_stat_t0,
                psth_stat_t1,
                population_size=pop_size,
            )
            pct = safe_percent_change(mean_s, mean_n)
            # Keep annotation compact and paper-friendly
            win_label = f"{int(psth_stat_t0)}–{int(psth_stat_t1)}ms"
            txt = (
                f"Mean({win_label}): "
                f"N={mean_n:.1f} Hz, S={mean_s:.1f} Hz, "
                f"Δ={pct:+.1f}%"
            )
            ax.text(
                0.01,
                0.96,
                txt,
                transform=ax.transAxes,
                ha="left",
                va="top",
                fontsize=9,
                color="#222222",
            )

            psth_rows.append(
                {
                    "cell_type": ct,
                    "window_start_ms": float(psth_stat_t0),
                    "window_end_ms": float(psth_stat_t1),
                    "rate_policy": PSTH_RATE_POLICY,
                    "fr_statistic": "population_mean_fr_hz",
                    "value_semantics": "population_mean_fr_hz_over_canonical_population",
                    "mean_fr_normal_hz": mean_n,
                    "mean_fr_sca_hz": mean_s,
                    "population_mean_fr_normal_hz": mean_n,
                    "population_mean_fr_sca_hz": mean_s,
                    "percent_change_sca_vs_normal": pct,
                    "percent_change_population_mean_fr_sca_vs_normal": pct,
                    "n_neurons_normal_population": nn_total,
                    "n_neurons_sca_population": ns_total,
                }
            )

            # metrics
            m_n = psth_metrics(t_common, fr_n)
            m_s = psth_metrics(t_common, fr_s)
            psth_rows.append({"cell_type": ct, "condition": "Normal", "rate_policy": PSTH_RATE_POLICY, "n_neurons_population": pop_size, **m_n})
            psth_rows.append({"cell_type": ct, "condition": "SCA", "rate_policy": PSTH_RATE_POLICY, "n_neurons_population": pop_size, **m_s})
        else:
            ax.set_axis_off()
    psth_path = os.path.join(outdir, "Figure_Compare_PSTH.png")
    psth_full = os.path.join(outdir, "Figure_Compare_PSTH_fullscale.png")
    psth_zoom = os.path.join(outdir, "Figure_Compare_PSTH_zoomed.png")
    for info in psth_axes:
        info["ax"].set_ylim(0.0, info["fullscale_ymax"])
    fig.savefig(psth_path, dpi=300, bbox_inches="tight")
    fig.savefig(psth_full, dpi=300, bbox_inches="tight")
    clip_labels = []
    for info in psth_axes:
        info["ax"].set_ylim(0.0, info["zoom_ymax"])
        if info["clipped"]:
            clip_labels.append(
                info["ax"].text(
                    0.01,
                    0.88,
                    "[CLIPPED]",
                    transform=info["ax"].transAxes,
                    ha="left",
                    va="top",
                    fontsize=8,
                    color="#8c2d04",
                    fontweight="bold",
                )
            )
    fig.savefig(psth_zoom, dpi=300, bbox_inches="tight")
    for label in clip_labels:
        label.remove()
    plt.close(fig)
    save_csv_rows(os.path.join(outdir, "PSTH_metrics.csv"), psth_rows)

    # --- 3) PSD overlays + bandpower metrics ---
    psd_rows: List[Dict[str, object]] = []
    fig, axes = plt.subplots(len(cell_types), 1, figsize=STACK_FIGSIZE, sharex=True, constrained_layout=True)
    if len(cell_types) == 1:
        axes = [axes]  # type: ignore
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        f_n, p_n = compute_psd_from_fr(
            normal.spike_times_by_type[ct],
            normal.spike_senders_by_type[ct],
            duration_ms=common_duration,
            t0_ms=t0,
            t1_ms=t1,
            bin_ms=args.psd_bin_ms,
            max_hz=args.psd_max_hz,
            population_size=pop_size,
        )
        f_s, p_s = compute_psd_from_fr(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            duration_ms=common_duration,
            t0_ms=t0,
            t1_ms=t1,
            bin_ms=args.psd_bin_ms,
            max_hz=args.psd_max_hz,
            population_size=pop_size,
        )
        if f_n.size and f_s.size:
            # plot overlays
            ax.plot(f_n, p_n, color=c, lw=1.8, label="Normal")
            ax.plot(f_s, p_s, color=c, lw=1.8, ls="--", label="SCA")
            ax.set_ylabel("PSD")
            ax.set_title({"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct), fontsize=11, fontweight="bold")
            ax.grid(True, alpha=0.25)
            if i == len(cell_types) - 1:
                ax.set_xlabel("Frequency (Hz)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)

            # metrics: peak + bandpower
            def _peak(freqs, pxx):
                if freqs.size == 0:
                    return (np.nan, np.nan)
                j = int(np.nanargmax(pxx))
                return (float(freqs[j]), float(pxx[j]))

            pkf_n, pkp_n = _peak(f_n, p_n)
            pkf_s, pkp_s = _peak(f_s, p_s)
            psd_meta = {
                "rate_policy": CANONICAL_RATE_POLICY,
                "n_neurons_population": int(pop_size),
                "analysis_start_ms": float(t0),
                "analysis_end_ms": float(t1),
                "psd_bin_ms": float(args.psd_bin_ms),
            }
            psd_rows.append({"cell_type": ct, "condition": "Normal", "peak_freq_hz": pkf_n, "peak_power": pkp_n, **psd_meta})
            psd_rows.append({"cell_type": ct, "condition": "SCA", "peak_freq_hz": pkf_s, "peak_power": pkp_s, **psd_meta})
            for (lo, hi) in DEFAULT_BANDS:
                psd_rows.append(
                    {
                        "cell_type": ct,
                        "condition": "Normal",
                        "band": f"{lo:.0f}-{hi:.0f}Hz",
                        "bandpower": bandpower(f_n, p_n, lo, hi),
                        **psd_meta,
                    }
                )
                psd_rows.append(
                    {
                        "cell_type": ct,
                        "condition": "SCA",
                        "band": f"{lo:.0f}-{hi:.0f}Hz",
                        "bandpower": bandpower(f_s, p_s, lo, hi),
                        **psd_meta,
                    }
                )
        else:
            ax.set_axis_off()
    fig.savefig(os.path.join(outdir, "Figure_Compare_PSD.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)
    save_csv_rows(os.path.join(outdir, "PSD_metrics.csv"), psd_rows)

    # --- 4) Mechanism overlays: Ca_real + selected currents ---
    analog_rows: List[Dict[str, object]] = []
    analog_n = load_analog_by_type(args.normal, cell_types=cell_types, currents=currents)
    analog_s = load_analog_by_type(args.sca, cell_types=cell_types, currents=currents)

    # 4a) Ca overlay (one subplot per cell type)
    # Ensure consistent y-limits across the three subplots: use the overall min/max across types/conditions.
    ca_ymin = np.inf
    ca_ymax = -np.inf
    for ct in cell_types:
        if "Ca_real" in analog_n.get(ct, {}):
            _t, _mu, _sd = analog_n[ct]["Ca_real"]
            if _mu.size:
                ca_ymin = float(min(ca_ymin, np.nanmin(_mu - _sd)))
                ca_ymax = float(max(ca_ymax, np.nanmax(_mu + _sd)))
        if "Ca_real" in analog_s.get(ct, {}):
            _t, _mu, _sd = analog_s[ct]["Ca_real"]
            if _mu.size:
                ca_ymin = float(min(ca_ymin, np.nanmin(_mu - _sd)))
                ca_ymax = float(max(ca_ymax, np.nanmax(_mu + _sd)))
    if not np.isfinite(ca_ymin) or not np.isfinite(ca_ymax) or ca_ymax <= ca_ymin:
        ca_ymin, ca_ymax = (np.nan, np.nan)

    fig, axes = plt.subplots(len(cell_types), 1, figsize=(9, 6.5), sharex=True, constrained_layout=True)
    if len(cell_types) == 1:
        axes = [axes]  # type: ignore
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        if "Ca_real" in analog_n.get(ct, {}) and "Ca_real" in analog_s.get(ct, {}):
            tN, muN, sdN = analog_n[ct]["Ca_real"]
            tS, muS, sdS = analog_s[ct]["Ca_real"]
            ax.plot(tN, muN, color=c, lw=1.8, alpha=1.0, label="Normal")
            ax.fill_between(tN, muN - sdN, muN + sdN, color=c, alpha=0.12, linewidth=0)
            # Slight transparency for SCA curve to improve visual separation (keep it clearly visible).
            ax.plot(tS, muS, color=c, lw=1.8, ls="--", alpha=0.85, label="SCA")
            ax.fill_between(tS, muS - sdS, muS + sdS, color=c, alpha=0.08, linewidth=0)
            ax.set_title({"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct), fontsize=11, fontweight="bold")
            ax.set_ylabel("Ca_real")
            ax.grid(True, alpha=0.25)
            if i == len(cell_types) - 1:
                ax.set_xlabel("Time (ms)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)
            if np.isfinite(ca_ymin) and np.isfinite(ca_ymax):
                ax.set_ylim(ca_ymin, ca_ymax)

            # metrics within [t0, t1]
            mN = analog_metrics(tN, muN, t0, t1)
            mS = analog_metrics(tS, muS, t0, t1)
            analog_rows.append({"cell_type": ct, "var": "Ca_real", "condition": "Normal", **mN})
            analog_rows.append({"cell_type": ct, "var": "Ca_real", "condition": "SCA", **mS})
        else:
            ax.set_axis_off()
    fig.savefig(os.path.join(outdir, "Figure_Compare_Ca_real.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 4b) Currents overlay (one subplot per var)
    vars_present = []
    for var in currents:
        ok = any(var in analog_n.get(ct, {}) for ct in cell_types) or any(var in analog_s.get(ct, {}) for ct in cell_types)
        if ok:
            vars_present.append(var)
    if vars_present:
        nrows = int(np.ceil(len(vars_present) / 2))
        fig, axes = plt.subplots(nrows, 2, figsize=(11, max(3.5, 2.4 * nrows)), sharex=True, constrained_layout=True)
        axes = np.array(axes).reshape(-1)
        for idx, var in enumerate(vars_present):
            ax = axes[idx]
            for ct in cell_types:
                c = pps.COLORS.get(ct, "#333333")
                short = {"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct)
                if var in analog_n.get(ct, {}):
                    tN, muN, _sdN = analog_n[ct][var]
                    ax.plot(tN, muN, color=c, lw=1.4, label=f"{short} Normal")
                    mN = analog_metrics(tN, muN, t0, t1)
                    analog_rows.append({"cell_type": ct, "var": var, "condition": "Normal", **mN})
                if var in analog_s.get(ct, {}):
                    tS, muS, _sdS = analog_s[ct][var]
                    ax.plot(tS, muS, color=c, lw=1.4, ls="--", label=f"{short} SCA")
                    mS = analog_metrics(tS, muS, t0, t1)
                    analog_rows.append({"cell_type": ct, "var": var, "condition": "SCA", **mS})
            ax.axhline(0.0, color="k", lw=0.6, ls="--", alpha=0.4)
            ax.set_title(var, fontsize=11, fontweight="bold")
            ax.set_ylabel("pA")
            ax.grid(True, alpha=0.25)
            ax.legend(loc="best", fontsize=7, ncol=2)
        for j in range(len(vars_present), len(axes)):
            axes[j].set_axis_off()
        fig.savefig(os.path.join(outdir, "Figure_Compare_Currents.png"), dpi=300, bbox_inches="tight")
        plt.close(fig)

    save_csv_rows(os.path.join(outdir, "Analog_metrics.csv"), analog_rows)

    # --- 5) One-page summary figure (PSTH + key spike metrics) ---
    # Keep it simple: left = PSTH overlays (stacked), right = 4 box panels
    fig = plt.figure(figsize=(12.5, 7.2), constrained_layout=True)
    gs = fig.add_gridspec(2, 3)

    ax_psth = fig.add_subplot(gs[:, 0])
    # stack PSTH curves vertically with offsets for clarity
    y_offset = 0.0
    for ct in cell_types:
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        t_n, fr_n, _ = compute_psth(
            normal.spike_times_by_type[ct],
            normal.spike_senders_by_type[ct],
            common_duration,
            args.psth_bin_ms,
            population_size=pop_size,
        )
        t_s, fr_s, _ = compute_psth(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            common_duration,
            args.psth_bin_ms,
            population_size=pop_size,
        )
        if t_n.size == 0 or t_s.size == 0:
            continue
        t_common = t_n if t_n.size <= t_s.size else t_s
        fr_n = fr_n[: t_common.size]
        fr_s = fr_s[: t_common.size]
        ax_psth.plot(t_common, fr_n + y_offset, color=c, lw=1.4)
        ax_psth.plot(t_common, fr_s + y_offset, color=c, lw=1.4, ls="--")
        # Label each stacked trace in data coordinates (left side)
        label = {"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct)
        y_lab = float(y_offset + (np.nanmax(fr_n) if np.isfinite(np.nanmax(fr_n)) else 0.0) + 2.0)
        ax_psth.text(float(t_common[0]) if t_common.size else 0.0, y_lab, label, color=c, fontsize=9, fontweight="bold")
        y_offset += 35.0
    ax_psth.set_title("PSTH overlay (Normal=solid, SCA=dashed)", fontsize=11, fontweight="bold")
    ax_psth.set_xlabel("Time (ms)")
    ax_psth.set_ylabel("FR (Hz) + offset")
    ax_psth.grid(True, alpha=0.25)

    ax_m1 = fig.add_subplot(gs[0, 1])
    ax_m2 = fig.add_subplot(gs[0, 2])
    ax_m3 = fig.add_subplot(gs[1, 1])
    ax_m4 = fig.add_subplot(gs[1, 2])
    for ax, metric, title, ylab in [
        (ax_m1, "mfr_hz", "MFR", "Hz"),
        (ax_m2, "cv2", "CV2", "CV2"),
        (ax_m3, "burst_index", "Burst index", "Fraction"),
        (ax_m4, "pause_rate_hz", "Pause rate", "Hz"),
    ]:
        data_n = {ct: _finite_array([r.get(metric, np.nan) for r in rows_n_by_type.get(ct, [])]) for ct in cell_types}
        data_s = {ct: _finite_array([r.get(metric, np.nan) for r in rows_s_by_type.get(ct, [])]) for ct in cell_types}
        plot_raincloud_compare(ax, data_n, data_s, "Normal", "SCA", title, ylab, cell_types)
    fig.savefig(os.path.join(outdir, "Figure_Compare_Summary.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Outputs written to: {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

