"""
SCA vs TUS (three-way) comparison script.

This script compares:
- SCA: dentate_nucleus_20260108SCA.h5
- TUS00540: tus_dn_electrophys00540.h5
- TUS0540: tus_dn_electrophys0540.h5

Outputs (default under paper_figures/compare_sca_vs_tus_800_1200/):
- Per-neuron spike stats CSV (TUS00540 / TUS0540 / SCA)
- Summary tables CSV (baseline=SCA): TUS00540 vs SCA, TUS0540 vs SCA
- Overlay figures (three conditions): PSTH, PSD, spike metric distributions
- SONIC surrogate overlays: Ca_real + selected currents (I_*)
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import matplotlib.pyplot as plt

# Workaround: when running on Windows (or via UNC paths to WSL), HDF5 file locking can fail.
# IMPORTANT: set before importing h5py in some environments.
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

import h5py

# Optional SciPy for p-values; fall back to a lightweight numpy implementation if unavailable.
try:
    from scipy.stats import mannwhitneyu as _mw_u  # type: ignore

    _HAS_SCIPY_STATS_P = True
except Exception:
    _mw_u = None
    _HAS_SCIPY_STATS_P = False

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
        DEFAULT_TUS_FALLBACK_PRF_HZ,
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
    DEFAULT_TUS_FALLBACK_PRF_HZ = 40.0


# ----------------------------- Defaults -----------------------------
DEFAULT_NORMAL_H5 = os.path.join("dn_tus_simulation_results", "dentate_nucleus_20260107.h5")
DEFAULT_SCA_H5 = os.path.join("dn_tus_simulation_results", "dentate_nucleus_20260108SCA.h5")
DEFAULT_TUS00540_H5 = os.path.join("dn_tus_simulation_results", "tus_dn_electrophys00540.h5")
DEFAULT_TUS0540_H5 = os.path.join("dn_tus_simulation_results", "tus_dn_electrophys0540.h5")
DEFAULT_TUS_H5S = (DEFAULT_TUS00540_H5, DEFAULT_TUS0540_H5)
DEFAULT_OUTDIR = os.path.join("paper_figures", "compare_sca_vs_tus_800_1200")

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

# SONIC surrogate current defaults
DEFAULT_CURRENTS = ("I_AHP", "I_Ca_tot", "I_VGCC", "I_syn", "I_tus_sonic")

# Condition colors
NORMAL_COLOR = "#28437d"    # Blue
SCA_COLOR = "#b34557"       # Red
TUS00540_COLOR = "#36802d"  # Green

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


def _coerce_float(value: object, default: float) -> float:
    try:
        out = float(value)
        if np.isfinite(out):
            return out
    except Exception:
        pass
    return float(default)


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
                continue
            spike_times_by_type[ct].append(times)
            spike_senders_by_type[ct].append(senders)

    # concatenate
    times_out: Dict[str, np.ndarray] = {}
    senders_out: Dict[str, np.ndarray] = {}
    for ct in cell_types:
        if spike_times_by_type[ct]:
            times_out[ct] = np.concatenate(spike_times_by_type[ct]).astype(float, copy=False)
            senders_out[ct] = np.concatenate(spike_senders_by_type[ct]).astype(np.int64, copy=False)
        else:
            times_out[ct] = np.array([], dtype=float)
            senders_out[ct] = np.array([], dtype=np.int64)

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
        senders = data.spike_senders_by_type.get(ct, np.array([], dtype=np.int64))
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
    Per-neuron PSTH -> mean±SEM across neurons for shading.
    Returns: (bin_centers_ms, fr_mean_hz, fr_sem_hz, n_neurons)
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
    else:
        n_neurons = int(np.unique(senders).size) if senders.size else 0
    if n_neurons <= 0:
        return np.array([]), np.array([]), np.array([]), 0

    m = (times >= t0) & (times <= t1)
    times = times[m]
    senders = senders[m]

    bins = np.arange(t0, t1 + float(bin_ms), float(bin_ms))
    centers = (bins[:-1] + bins[1:]) / 2.0

    fr_mat = np.zeros((n_neurons, centers.size), dtype=float)
    if times.size == 0 or senders.size == 0:
        return centers, np.zeros(centers.size, dtype=float), np.zeros(centers.size, dtype=float), n_neurons

    active_ids = np.unique(senders)
    for i, gid in enumerate(active_ids):
        if i >= n_neurons:
            break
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

    N_neurons is inferred from unique sender IDs available in the full dataset (not just within window).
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
    dt_s = float(np.nanmedian(np.diff(centers_ms)) / 1000.0) if centers_ms.size > 1 else np.nan
    auc = float(np.nansum(fr_hz * dt_s)) if np.isfinite(dt_s) else np.nan
    return {
        "psth_peak_hz": peak,
        "psth_peak_time_ms": t_peak,
        "psth_auc_spikes_per_neuron": auc,
        "psth_mean_hz": float(np.nanmean(fr_hz)),
    }


def _moving_average_with_edge_padding(y: np.ndarray, window_bins: int) -> np.ndarray:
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


def load_analog_by_type_multi(
    h5_paths: Sequence[str],
    cell_types: Sequence[str],
    currents: Sequence[str],
) -> Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]]:
    """
    Multi-file analog loader.

    Return nested dict:
      data[cell_type][var] = (times_ms, mean, std)

    Implementation: collect raw (times, values) chunks across ALL files first, then aggregate by time.
    This avoids incorrect pooling that would happen if we only merged already-aggregated means/std.
    """
    raw: Dict[str, Dict[str, List[Tuple[np.ndarray, np.ndarray]]]] = {ct: {} for ct in cell_types}
    want_vars = ("Ca_real",) + tuple(currents)

    for h5_path in h5_paths:
        with h5py.File(h5_path, "r") as f:
            if "recorders" not in f:
                continue
            for rec_name in f["recorders"]:
                grp = f["recorders"][rec_name]
                keys = list(grp.keys())
                if "times" not in keys or "senders" not in keys:
                    continue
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
    auc = float(np.trapz(yy, tt / 1000.0))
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


# Condition colors (used for distribution plots & legends)
TUS00540_COLOR = "#36802d"  # green (used as generic TUS color in pairwise plots)
SCA_COLOR = "#b34557"       # red


def _to_short_cell_label(ct: str) -> str:
    return {"DN Excitatory": "DN_E", "DN Inhibitory": "DN_I", "Purkinje Cell": "PC"}.get(ct, ct)


def _darken_hex(color_hex: str, factor: float = 0.65) -> str:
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
    try:
        import math

        return 0.5 * (1.0 + math.erf(float(z) / 2**0.5))
    except Exception:
        return float("nan")


def mann_whitney_u_pvalue(x: np.ndarray, y: np.ndarray) -> float:
    """
    Two-sided Mann–Whitney U p-value.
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

    n1 = int(x.size)
    n2 = int(y.size)
    if n1 < 2 or n2 < 2:
        return np.nan

    z = np.concatenate([x, y])
    order = np.argsort(z, kind="mergesort")
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, z.size + 1, dtype=float)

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

    r1 = float(np.sum(ranks[:n1]))
    u1 = r1 - (n1 * (n1 + 1)) / 2.0
    u2 = float(n1 * n2) - u1
    u = min(u1, u2)

    mu = n1 * n2 / 2.0
    sigma = (n1 * n2 * (n1 + n2 + 1) / 12.0) ** 0.5
    if sigma <= 0:
        return np.nan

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
    data_normal: Dict[str, np.ndarray],
    data_sca: Dict[str, np.ndarray],
    data_tus: Dict[str, np.ndarray],
    label_normal: str,
    label_sca: str,
    label_tus: str,
    title: str,
    y_label: str,
    cell_types: Sequence[str],
    show_pvalues: bool = False,
) -> None:
    """
    Three-way raincloud-style plot:
    - Normal (Left, Blue)
    - SCA    (Middle, Red)
    - TUS    (Right, Green)
    """
    rng = np.random.default_rng(42)

    cell_gap = 2.5  # Increased from 1.6 to prevent overlap
    xs = np.arange(len(cell_types), dtype=float) * cell_gap
    # Offsets: Normal(-dx), SCA(0), TUS(+dx)
    group_dx = 0.65  # Increased from 0.35

    box_to_violin_gap = 0.08
    violin_width = 0.40
    box_width = 0.12
    dot_size = 5

    trim_low_q = 0.01
    trim_high_q = 0.99

    def _finite(arr: np.ndarray) -> np.ndarray:
        arr = np.asarray(arr, dtype=float)
        return arr[np.isfinite(arr)]

    def _make_half_violin(parts, side: str) -> None:
        for pc in parts.get("bodies", []):
            paths = pc.get_paths()
            if not paths:
                continue
            v = paths[0].vertices
            if v.size == 0:
                continue
            m = float(np.mean(v[:, 0]))
            if side == "left":
                v[:, 0] = np.clip(v[:, 0], -np.inf, m)
            elif side == "right":
                v[:, 0] = np.clip(v[:, 0], m, np.inf)

    # Layout configs
    box_width = 0.18
    violin_width = 0.35
    # Relative offsets from the condition center 'x'
    # Box on left, Violin/Scatter on right.
    # We want them close. 
    offset_box = -0.12
    offset_violin = 0.12
    
    def _draw_one_condition_per_type(
        arrays: List[np.ndarray],
        center_positions: np.ndarray,
        color: str,
        label: str,
        side: str,  # Ignored now, we enforce Box-Left / Violin-Right layout
        jitter_span: Tuple[float, float],
        linestyle: str = "-",
    ) -> None:
        """
        Layout: [Box] [Right-Half-Violin + Scatter]
        """
        arrays = [_finite(a) for a in arrays]

        # 1. Boxplot (Left)
        idx_box = [i for i, a in enumerate(arrays) if a.size >= 1]
        if idx_box:
            arrays_box = [arrays[i] for i in idx_box]
            pos_box = np.asarray([center_positions[i] + offset_box for i in idx_box], dtype=float)
            bp = ax.boxplot(
                arrays_box,
                positions=pos_box,
                widths=box_width,
                patch_artist=True,
                showfliers=False,
                showmeans=True,
                boxprops=dict(facecolor=color, alpha=0.88, edgecolor=color, linewidth=1.1),
                medianprops=dict(color=_darken_hex(color, factor=0.55), linewidth=1.7),
                whiskerprops=dict(color=color, linewidth=1.0),
                capprops=dict(color=color, linewidth=1.0),
                meanprops=dict(marker="o", markerfacecolor="white", markeredgecolor=color, markersize=4.8, linewidth=0.8),
            )
            for k in ("boxes", "whiskers", "caps", "medians", "means"):
                for art in bp.get(k, []):
                    try:
                        art.set_zorder(3 if k != "means" else 4)
                    except Exception:
                        pass
        
        # 2. Violin (Right, Right-Half)
        idx_vio = [i for i, a in enumerate(arrays) if a.size >= 2]
        if idx_vio:
            arrays_vio = [arrays[i] for i in idx_vio]
            # Position violin center? The 'positions' arg is the center of the violin distribution base.
            pos_vio = np.asarray([center_positions[i] + offset_violin for i in idx_vio], dtype=float)
            parts = ax.violinplot(
                arrays_vio,
                positions=pos_vio,
                widths=violin_width,
                showmeans=False,
                showmedians=False,
                showextrema=False,
            )
            _make_half_violin(parts, side="right")
            for body in parts.get("bodies", []):
                body.set_facecolor(color)
                body.set_edgecolor("none")
                body.set_alpha(0.22)
                body.set_zorder(1)

        # 3. Scatter (Right, over violin)
        j0, j1 = float(jitter_span[0]), float(jitter_span[1])
        for i, arr in enumerate(arrays):
            if arr.size == 0:
                continue
            x0 = center_positions[i] + offset_violin
            # Jitter to the right of the violin 'spine' (which is at x0)
            # Or jitter centered at x0?
            # Half violin (right) means density is at [x0, x0+w].
            # Let's scatter in [x0, x0+j1]
            x = x0 + rng.uniform(0.0, 0.15, size=arr.size) 
            ax.scatter(x, arr, s=dot_size, c=color, alpha=0.4, edgecolors="none", zorder=2)

        # Legend handle
        ax.plot([], [], color=color, lw=5, ls=linestyle, alpha=0.95, label=label)

    arrays_n = [data_normal.get(ct, np.array([], dtype=float)) for ct in cell_types]
    arrays_s = [data_sca.get(ct, np.array([], dtype=float)) for ct in cell_types]
    arrays_t = [data_tus.get(ct, np.array([], dtype=float)) for ct in cell_types]

    # Positions: Normal(Left), SCA(Middle), TUS(Right)
    pos_n = xs - group_dx
    pos_s = xs
    pos_t = xs + group_dx

    # Use same drawer for all
    # Normal (Solid, Blue)
    _draw_one_condition_per_type(arrays_n, center_positions=pos_n, color=NORMAL_COLOR, label=label_normal, side="left", jitter_span=(0.02, 0.12), linestyle="-")
    # SCA (Dashed, Red)
    _draw_one_condition_per_type(arrays_s, center_positions=pos_s, color=SCA_COLOR, label=label_sca, side="left", jitter_span=(0.02, 0.12), linestyle="--")
    # TUS (Solid, Green)
    _draw_one_condition_per_type(arrays_t, center_positions=pos_t, color=TUS00540_COLOR, label=label_tus, side="left", jitter_span=(0.02, 0.12), linestyle="-")

    ax.set_xticks(xs)
    ax.set_xticklabels([_to_short_cell_label(ct) for ct in cell_types])
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(True, axis="y", alpha=0.20, linestyle="--")
    # Legend Order: Normal, SCA, TUS
    ax.legend(loc="upper right", fontsize=8)

    pooled = np.concatenate([_finite(a) for a in arrays_n + arrays_s + arrays_t]) if (arrays_n or arrays_s or arrays_t) else np.array([], dtype=float)
    pooled = pooled[np.isfinite(pooled)]
    if pooled.size >= 5:
        lo = float(np.quantile(pooled, trim_low_q))
        hi = float(np.quantile(pooled, trim_high_q))
        if np.isfinite(lo) and np.isfinite(hi) and hi > lo:
            pad = 0.03 * (hi - lo)
            ax.set_ylim(lo - pad, hi + pad)

    if show_pvalues:
        # For 3-way, this is tricky. Let's just show TUS vs SCA p-values as before,
        # or disable p-values to avoid clutter.
        # Given "Normal" is a visual reference, let's keep TUS vs SCA p-values for now if requested.
        y0, y1 = ax.get_ylim()
        yr = float(y1 - y0) if np.isfinite(y1 - y0) else 1.0
        y_text = float(y1 - 0.06 * yr)
        for x_tick, ct in zip(xs, cell_types):
            s = np.asarray(data_sca.get(ct, np.array([], dtype=float)), dtype=float)
            t = np.asarray(data_tus.get(ct, np.array([], dtype=float)), dtype=float)
            p_st = mann_whitney_u_pvalue(s, t)
            # Center text at SCA (middle)? Or between SCA and TUS?
            # SCA is at `x_tick`. TUS is at `x_tick + group_dx`.
            # Let's put it between SCA and TUS.
            tx = float(x_tick) + group_dx / 2.0
            ax.text(
                tx,
                y_text,
                format_p_value(p_st),
                ha="center",
                va="top",
                fontsize=7.8,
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
    ax.plot(x, y_b, color=color, lw=1.8, ls="--", label=label_b)
    ax.plot(x, y_a, color=color, lw=1.8, ls="-", label=label_a)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(True, alpha=0.25)


def plot_overlay_lines_threeway(
    ax: plt.Axes,
    x: np.ndarray,
    y_a: np.ndarray,
    y_b: np.ndarray,
    y_c: np.ndarray,
    label_a: str,
    label_b: str,
    label_c: str,
    color: str,
    title: str,
    y_label: str,
) -> None:
    ax.plot(x, y_b, color=color, lw=1.8, ls="--", label=label_b)
    ax.plot(x, y_a, color=color, lw=1.8, ls="-", label=label_a)
    ax.plot(x, y_c, color=color, lw=1.8, ls=":", label=label_c)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(y_label)
    ax.grid(True, alpha=0.25)


def _tus_prefix_from_path(tus_path: str) -> str:
    """
    Generate a stable short prefix for output filenames.
    Preferred:
    - tus_dn_electrophys00540.h5 -> TUS00540
    - tus_dn_electrophys0540.h5  -> TUS0540
    Fallback: uppercase basename without extension.
    """
    base = os.path.splitext(os.path.basename(str(tus_path)))[0]
    digits = "".join([c for c in base if c.isdigit()])
    if digits:
        # Keep last 5 digits if present (e.g., 00540) else last 4 (e.g., 0540)
        if len(digits) >= 5:
            return f"TUS{digits[-5:]}"
        return f"TUS{digits[-4:]}"
    return base.upper()


def _write_with_prefix(prefix: str, outdir: str, filename: str) -> str:
    return os.path.join(outdir, f"{prefix}_{filename}")


def run_pairwise_sca_vs_tus(
    *,
    prefix: str,
    outdir: str,
    sca: ConditionData,
    tus: ConditionData,
    normal: Optional[ConditionData],  # Added
    common_duration: float,
    t0: float,
    t1: float,
    cell_types: Sequence[str],
    currents: Sequence[str],
    psth_bin_ms: float,
    psth_smooth_ms: float,
    psd_bin_ms: float,
    psd_max_hz: float,
    show_pvalues: bool,
) -> None:
    """
    Full pipeline for one pairwise comparison (TUS vs SCA), writing outputs with filename prefix.
    """
    # --- 1) Per-neuron spike stats ---
    rows_t_all, rows_t_by_type = compute_per_neuron_spike_stats("TUS", tus, cell_types, t0, t1)
    rows_s_all, rows_s_by_type = compute_per_neuron_spike_stats("SCA", sca, cell_types, t0, t1)
    save_csv_rows(_write_with_prefix(prefix, outdir, "SpikeStatsPerNeuron_TUS.csv"), rows_t_all)
    save_csv_rows(_write_with_prefix(prefix, outdir, "SpikeStatsPerNeuron_SCA.csv"), rows_s_all)

    # Calculate Normal stats if available
    rows_n_by_type = {}
    if normal:
        rows_n_all, rows_n_by_type = compute_per_neuron_spike_stats("Normal", normal, cell_types, t0, t1)
        save_csv_rows(_write_with_prefix(prefix, outdir, "SpikeStatsPerNeuron_Normal.csv"), rows_n_all)

    # --- 1b) Summary table (baseline = SCA) ---
    # Canonical policy: population-level denominator with silent-neuron zero fill
    # for rate-like metrics; plus a companion active-window-only table.
    summary_rows: List[Dict[str, object]] = []
    active_summary_rows: List[Dict[str, object]] = []
    for ct in cell_types:
        rows_t_ct = rows_t_by_type.get(ct, [])
        rows_s_ct = rows_s_by_type.get(ct, [])
        pop_t = canonical_population_size(ct, len(rows_t_ct))
        pop_s = canonical_population_size(ct, len(rows_s_ct))
        for metric in DEFAULT_SPIKE_METRICS:
            xt_active = _finite_array([r.get(metric, np.nan) for r in rows_t_ct])
            xs_active = _finite_array([r.get(metric, np.nan) for r in rows_s_ct])
            xt = metric_values_by_policy(rows_t_ct, metric, ct, CANONICAL_RATE_POLICY)
            xs = metric_values_by_policy(rows_s_ct, metric, ct, CANONICAL_RATE_POLICY)
            t_med, t_p25, t_p75 = _median_iqr(xt)
            s_med, s_p25, s_p75 = _median_iqr(xs)
            summary_rows.append(
                {
                    "rate_policy": CANONICAL_RATE_POLICY,
                    "cell_type": ct,
                    "metric": metric,
                    "analysis_start_ms": float(t0),
                    "analysis_end_ms": float(t1),
                    "tus_median": t_med,
                    "tus_p25": t_p25,
                    "tus_p75": t_p75,
                    "sca_median": s_med,
                    "sca_p25": s_p25,
                    "sca_p75": s_p75,
                    "delta_median_tus_minus_sca": (t_med - s_med) if np.isfinite(t_med) and np.isfinite(s_med) else np.nan,
                    "ratio_median_tus_over_sca": safe_ratio(t_med, s_med),
                    "cliffs_delta_tus_vs_sca": cliff_delta(xt, xs),
                    "p_mannwhitneyu_tus_vs_sca": mann_whitney_u_pvalue(xt, xs),
                    "n_neurons_tus": int(xt.size),
                    "n_neurons_sca": int(xs.size),
                    "n_neurons_tus_active_window": int(xt_active.size),
                    "n_neurons_sca_active_window": int(xs_active.size),
                    "n_neurons_tus_population": int(pop_t),
                    "n_neurons_sca_population": int(pop_s),
                }
            )

            t_med_a, t_p25_a, t_p75_a = _median_iqr(xt_active)
            s_med_a, s_p25_a, s_p75_a = _median_iqr(xs_active)
            active_summary_rows.append(
                {
                    "rate_policy": ACTIVE_WINDOW_RATE_POLICY,
                    "cell_type": ct,
                    "metric": metric,
                    "analysis_start_ms": float(t0),
                    "analysis_end_ms": float(t1),
                    "tus_median": t_med_a,
                    "tus_p25": t_p25_a,
                    "tus_p75": t_p75_a,
                    "sca_median": s_med_a,
                    "sca_p25": s_p25_a,
                    "sca_p75": s_p75_a,
                    "delta_median_tus_minus_sca": (t_med_a - s_med_a) if np.isfinite(t_med_a) and np.isfinite(s_med_a) else np.nan,
                    "ratio_median_tus_over_sca": safe_ratio(t_med_a, s_med_a),
                    "cliffs_delta_tus_vs_sca": cliff_delta(xt_active, xs_active),
                    "p_mannwhitneyu_tus_vs_sca": mann_whitney_u_pvalue(xt_active, xs_active),
                    "n_neurons_tus": int(xt_active.size),
                    "n_neurons_sca": int(xs_active.size),
                }
            )
    save_csv_rows(_write_with_prefix(prefix, outdir, "SummaryTable_SpikeStats_vs_SCA.csv"), summary_rows)
    save_csv_rows(_write_with_prefix(prefix, outdir, "SummaryTable_SpikeStats_vs_SCA_active_window.csv"), active_summary_rows)

    # --- 1c) Distribution comparisons (key metrics) ---
    metric_to_label = {
        "mfr_hz": ("MFR (Hz)", "Hz"),
        "cv2": ("Irregularity (CV2)", "CV2"),
        "burst_index": ("Burst index (ISI<10ms)", "Fraction"),
    }
    fig, axes = plt.subplots(1, 3, figsize=(20, 4), constrained_layout=True)  # Wider for 3 conditions
    axes = np.array(axes).reshape(-1)
    for ax, (metric, (title, ylab)) in zip(axes, metric_to_label.items()):
        data_t = {ct: _finite_array([r.get(metric, np.nan) for r in rows_t_by_type.get(ct, [])]) for ct in cell_types}
        data_s = {ct: _finite_array([r.get(metric, np.nan) for r in rows_s_by_type.get(ct, [])]) for ct in cell_types}
        data_n = {ct: _finite_array([r.get(metric, np.nan) for r in rows_n_by_type.get(ct, [])]) for ct in cell_types} if normal else {}
        
        plot_raincloud_compare(
            ax,
            data_normal=data_n,
            data_sca=data_s,
            data_tus=data_t,
            label_normal="Normal",
            label_sca="SCA",
            label_tus="TUS",
            title=title,
            y_label=ylab,
            cell_types=cell_types,
            show_pvalues=show_pvalues,
        )
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_SpikeMetrics.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- 2) PSTH overlays + metrics ---
    psth_rows: List[Dict[str, object]] = []
    fig, axes = plt.subplots(len(cell_types), 1, figsize=STACK_FIGSIZE, sharex=True, constrained_layout=True)
    if len(cell_types) == 1:
        axes = [axes]  # type: ignore
    psth_axes = []
    psth_plot_end_ms = float(min(common_duration, 1500.0))
    psth_stat_t0, psth_stat_t1 = pps._clip_window(common_duration, t0, t1)
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        t_t, fr_t, frt_sem, _ = compute_psth_mean_std(
            tus.spike_times_by_type[ct],
            tus.spike_senders_by_type[ct],
            duration_ms=common_duration,
            bin_ms=psth_bin_ms,
            t_min_ms=0.0,
            t_max_ms=psth_plot_end_ms,
            population_size=pop_size,
        )
        t_s, fr_s, frs_sem, _ = compute_psth_mean_std(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            duration_ms=common_duration,
            bin_ms=psth_bin_ms,
            t_min_ms=0.0,
            t_max_ms=psth_plot_end_ms,
            population_size=pop_size,
        )
        if t_t.size and t_s.size:
            t_common = t_t if t_t.size <= t_s.size else t_s
            n = int(t_common.size)
            fr_t = fr_t[:n]
            fr_s = fr_s[:n]
            frt_sem = frt_sem[:n]
            frs_sem = frs_sem[:n]

            w_bins = int(round(psth_smooth_ms / float(psth_bin_ms))) if (float(psth_bin_ms) > 0 and psth_smooth_ms > 0) else 1
            fr_t = _moving_average_with_edge_padding(fr_t, w_bins)
            fr_s = _moving_average_with_edge_padding(fr_s, w_bins)
            frt_sem = _moving_average_with_edge_padding(frt_sem, w_bins)
            frs_sem = _moving_average_with_edge_padding(frs_sem, w_bins)

            plot_overlay_lines(ax, t_common, fr_t, fr_s, "TUS", "SCA", c, title=_to_short_cell_label(ct), y_label="FR (Hz)")
            ax.fill_between(t_common, np.maximum(0.0, fr_t - frt_sem), fr_t + frt_sem, color=c, alpha=0.12, linewidth=0, zorder=0)
            ax.fill_between(t_common, np.maximum(0.0, fr_s - frs_sem), fr_s + frs_sem, color=c, alpha=0.08, linewidth=0, zorder=0)
            ax.set_xlim(0.0, psth_plot_end_ms)
            fullscale_ymax, clipped_in_zoom = _psth_ymax(fr_t, fr_s, user_min=80.0)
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
                    f"[CLIP-CHECK] SCA vs TUS {ct}: observed max FR exceeds 80 Hz; "
                    f"fullscale_ymax={fullscale_ymax:.1f}"
                )
            if i == len(cell_types) - 1:
                ax.set_xlabel("Time (ms)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)

            mean_t, nt_total = mean_firing_rate_in_window(
                tus.spike_times_by_type[ct],
                tus.spike_senders_by_type[ct],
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
            pct = safe_percent_change(mean_t, mean_s)  # TUS vs baseline SCA
            win_label = f"{int(psth_stat_t0)}–{int(psth_stat_t1)}ms"
            ax.text(0.01, 0.96, f"Mean({win_label}): SCA={mean_s:.1f} Hz, TUS={mean_t:.1f} Hz, Δ={pct:+.1f}%", transform=ax.transAxes,
                    ha="left", va="top", fontsize=9, color="#222222")

            psth_rows.append(
                {
                    "cell_type": ct,
                    "window_start_ms": float(psth_stat_t0),
                    "window_end_ms": float(psth_stat_t1),
                    "rate_policy": PSTH_RATE_POLICY,
                    "fr_statistic": "population_mean_fr_hz",
                    "value_semantics": "population_mean_fr_hz_over_canonical_population",
                    "mean_fr_sca_hz": mean_s,
                    "mean_fr_tus_hz": mean_t,
                    "population_mean_fr_sca_hz": mean_s,
                    "population_mean_fr_tus_hz": mean_t,
                    "percent_change_tus_vs_sca": pct,
                    "percent_change_population_mean_fr_tus_vs_sca": pct,
                    "n_neurons_tus_population": nt_total,
                    "n_neurons_sca_population": ns_total,
                }
            )
            psth_rows.append({"cell_type": ct, "condition": "TUS", "rate_policy": PSTH_RATE_POLICY, "n_neurons_population": pop_size, **psth_metrics(t_common, fr_t)})
            psth_rows.append({"cell_type": ct, "condition": "SCA", "rate_policy": PSTH_RATE_POLICY, "n_neurons_population": pop_size, **psth_metrics(t_common, fr_s)})
        else:
            ax.set_axis_off()
    psth_path = _write_with_prefix(prefix, outdir, "Figure_Compare_PSTH.png")
    psth_full = _write_with_prefix(prefix, outdir, "Figure_Compare_PSTH_fullscale.png")
    psth_zoom = _write_with_prefix(prefix, outdir, "Figure_Compare_PSTH_zoomed.png")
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
    save_csv_rows(_write_with_prefix(prefix, outdir, "PSTH_metrics.csv"), psth_rows)

    # --- 3) PSD overlays + bandpower metrics ---
    psd_rows: List[Dict[str, object]] = []
    fig, axes = plt.subplots(len(cell_types), 1, figsize=STACK_FIGSIZE, sharex=True, constrained_layout=True)
    if len(cell_types) == 1:
        axes = [axes]  # type: ignore
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        f_t, p_t = compute_psd_from_fr(
            tus.spike_times_by_type[ct],
            tus.spike_senders_by_type[ct],
            duration_ms=common_duration,
            t0_ms=t0,
            t1_ms=t1,
            bin_ms=psd_bin_ms,
            max_hz=psd_max_hz,
            population_size=pop_size,
        )
        f_s, p_s = compute_psd_from_fr(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            duration_ms=common_duration,
            t0_ms=t0,
            t1_ms=t1,
            bin_ms=psd_bin_ms,
            max_hz=psd_max_hz,
            population_size=pop_size,
        )
        if f_t.size and f_s.size:
            ax.plot(f_s, p_s, color=c, lw=1.8, ls="--", label="SCA")
            ax.plot(f_t, p_t, color=c, lw=1.8, label="TUS")
            ax.set_ylabel("PSD (Hz²/Hz)")
            ax.set_title(f"{_to_short_cell_label(ct)} [{int(t0)}-{int(t1)}ms]", fontsize=11, fontweight="bold")
            ax.grid(True, alpha=0.25)
            if i == len(cell_types) - 1:
                ax.set_xlabel("Frequency (Hz)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)

            def _peak(freqs, pxx):
                if freqs.size == 0:
                    return (np.nan, np.nan)
                j = int(np.nanargmax(pxx))
                return (float(freqs[j]), float(pxx[j]))

            pkf_t, pkp_t = _peak(f_t, p_t)
            pkf_s, pkp_s = _peak(f_s, p_s)
            psd_meta = {
                "rate_policy": CANONICAL_RATE_POLICY,
                "n_neurons_population": int(pop_size),
                "analysis_start_ms": float(t0),
                "analysis_end_ms": float(t1),
                "psd_bin_ms": float(psd_bin_ms),
            }
            psd_rows.append({"cell_type": ct, "condition": "TUS", "peak_freq_hz": pkf_t, "peak_power": pkp_t, **psd_meta})
            psd_rows.append({"cell_type": ct, "condition": "SCA", "peak_freq_hz": pkf_s, "peak_power": pkp_s, **psd_meta})
            for (lo, hi) in DEFAULT_BANDS:
                psd_rows.append({"cell_type": ct, "condition": "TUS", "band": f"{lo:.0f}-{hi:.0f}Hz", "bandpower": bandpower(f_t, p_t, lo, hi), **psd_meta})
                psd_rows.append({"cell_type": ct, "condition": "SCA", "band": f"{lo:.0f}-{hi:.0f}Hz", "bandpower": bandpower(f_s, p_s, lo, hi), **psd_meta})
        else:
            ax.set_axis_off()
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_PSD.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)
    save_csv_rows(_write_with_prefix(prefix, outdir, "PSD_metrics.csv"), psd_rows)

    # --- 5) Advanced Analyses (New) ---
    # Phase-locking frequency/window must follow TUS metadata semantics.
    tus_freq_hz = _coerce_float(tus.metadata.get("prf_hz", np.nan), DEFAULT_TUS_FALLBACK_PRF_HZ)
    if tus_freq_hz <= 0.0:
        tus_freq_hz = float(DEFAULT_TUS_FALLBACK_PRF_HZ)
    phase_t0_raw = _coerce_float(tus.metadata.get("stim_start", t0), t0)
    phase_t1_raw = _coerce_float(tus.metadata.get("stim_stop", t1), t1)
    phase_t0, phase_t1 = pps._clip_window(common_duration, phase_t0_raw, phase_t1_raw)
    if phase_t1 <= phase_t0:
        phase_t0, phase_t1 = float(t0), float(t1)

    # A) Phase Locking (Figure_PhaseLocking.png)
    # TUS condition only? Or compare to SCA (virtual phase)? 
    # Let's show TUS Phase Histogram for all cell types.
    fig, axes = plt.subplots(1, 3, figsize=(15, 4), constrained_layout=True)
    axes = np.array(axes).reshape(-1)
    for i, ct in enumerate(cell_types):
        ax = axes[i]
        c = pps.COLORS.get(ct, "#333333")
        # Combine all spikes from all neurons of this type for population phase hist
        if ct in tus.spike_times_by_type and len(tus.spike_times_by_type[ct]) > 0:
             all_spikes_t = tus.spike_times_by_type[ct]
        else:
             all_spikes_t = np.array([])
        
        plot_phase_histogram(ax, all_spikes_t, tus_freq_hz, phase_t0, phase_t1, c, "TUS")
        
        # Calculate VS for title
        vs, mean_phase, z = calculate_vector_strength(all_spikes_t, tus_freq_hz, phase_t0, phase_t1)
        ax.set_title(f"{_to_short_cell_label(ct)} (TUS) VS={vs:.2f}, Z={z:.1f}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Phase (rad)")
        if i == 0:
            ax.set_ylabel("Density")
            
    fig.suptitle(f"Phase Locking to {tus_freq_hz:.1f}Hz TUS [{int(phase_t0)}-{int(phase_t1)}ms]", fontsize=13)
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_PhaseLocking.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # B) Poincare Maps (Figure_Poincare.png)
    # Rows: Cell Types, Cols: Normal, SCA, TUS
    fig, axes = plt.subplots(len(cell_types), 3, figsize=(12, 3.5*len(cell_types)), constrained_layout=True)
    if len(cell_types) == 1:
        axes = np.array([axes])
        
    cols = ["Normal", "SCA", "TUS"]
    for i, ct in enumerate(cell_types):
        # Normal
        ax = axes[i, 0]
        if normal and ct in normal.spike_times_by_type:
            spks = normal.spike_times_by_type[ct] if len(normal.spike_times_by_type[ct]) > 0 else np.array([])
            plot_poincare_map(ax, spks, t0, t1, NORMAL_COLOR, "Normal")
        ax.set_title(f"{_to_short_cell_label(ct)} Normal")
        ax.set_ylabel("ISI_{n+1} (ms)")
        
        # SCA
        ax = axes[i, 1]
        spks = sca.spike_times_by_type[ct] if len(sca.spike_times_by_type[ct]) > 0 else np.array([])
        plot_poincare_map(ax, spks, t0, t1, SCA_COLOR, "SCA")
        ax.set_title(f"{_to_short_cell_label(ct)} SCA")
        if i == len(cell_types)-1:
             ax.set_xlabel("ISI_{n} (ms)")
             
        # TUS
        ax = axes[i, 2]
        spks = tus.spike_times_by_type[ct] if len(tus.spike_times_by_type[ct]) > 0 else np.array([])
        plot_poincare_map(ax, spks, t0, t1, TUS00540_COLOR, "TUS")
        ax.set_title(f"{_to_short_cell_label(ct)} TUS")

    fig.suptitle(f"Poincaré Maps (ISI) [{int(t0)}-{int(t1)}ms]", fontsize=13)
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_Poincare.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # C) CCG: PC vs DN_E and PC vs DN_I (Figure_CCG.png)
    # Rows: PC-DN_E, PC-DN_I. Cols: Normal, SCA, TUS.
    fig, axes = plt.subplots(2, 3, figsize=(12, 7), constrained_layout=True)
    target_pairs = [("Purkinje Cell", "DN Excitatory"), ("Purkinje Cell", "DN Inhibitory")]
    
    for row_idx, (ct1, ct2) in enumerate(target_pairs):
        # Normal
        ax = axes[row_idx, 0]
        if normal:
            spk1 = normal.spike_times_by_type.get(ct1, np.array([]))
            spk2 = normal.spike_times_by_type.get(ct2, np.array([]))
            spk1 = spk1[(spk1>=t0)&(spk1<=t1)]
            spk2 = spk2[(spk2>=t0)&(spk2<=t1)]
            x, y, _ = compute_corrected_ccg(spk1, spk2, bin_ms=2.0)
            ax.plot(x, y, color=NORMAL_COLOR, label="Normal")
            ax.set_title(f"{_to_short_cell_label(ct1)}->{_to_short_cell_label(ct2)} Normal\n(Jitter Corrected)", fontsize=9)
            ax.grid(True, alpha=0.2)
        
        # SCA
        ax = axes[row_idx, 1]
        spk1 = sca.spike_times_by_type.get(ct1, np.array([]))
        spk2 = sca.spike_times_by_type.get(ct2, np.array([]))
        spk1 = spk1[(spk1>=t0)&(spk1<=t1)]
        spk2 = spk2[(spk2>=t0)&(spk2<=t1)]
        x, y, _ = compute_corrected_ccg(spk1, spk2, bin_ms=2.0)
        ax.plot(x, y, color=SCA_COLOR, label="SCA")
        ax.set_title(f"{_to_short_cell_label(ct1)}->{_to_short_cell_label(ct2)} SCA\n(Jitter Corrected)", fontsize=9)
        ax.grid(True, alpha=0.2)

        # TUS
        ax = axes[row_idx, 2]
        spk1 = tus.spike_times_by_type.get(ct1, np.array([]))
        spk2 = tus.spike_times_by_type.get(ct2, np.array([]))
        spk1 = spk1[(spk1>=t0)&(spk1<=t1)]
        spk2 = spk2[(spk2>=t0)&(spk2<=t1)]
        x, y, _ = compute_corrected_ccg(spk1, spk2, bin_ms=2.0)
        ax.plot(x, y, color=TUS00540_COLOR, label="TUS")
        ax.set_title(f"{_to_short_cell_label(ct1)}->{_to_short_cell_label(ct2)} TUS\n(Jitter Corrected)", fontsize=9)
        ax.grid(True, alpha=0.2)
        
        if row_idx == 1:
            for c_i in range(3): axes[row_idx, c_i].set_xlabel("Lag (ms)")

    fig.suptitle(f"Cross-Correlogram (Population) [{int(t0)}-{int(t1)}ms]", fontsize=13)
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_CCG.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # D) Entropy (Figure_Entropy.png)
    # Bar chart
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    x_pos = np.arange(len(cell_types))
    width = 0.25
    
    # Normal
    if normal:
        ents = []
        for ct in cell_types:
            spks = normal.spike_times_by_type.get(ct, np.array([]))
            ents.append(compute_entropy(spks, t0, t1))
        ax.bar(x_pos - width, ents, width, label='Normal', color=NORMAL_COLOR)

    # SCA
    ents = []
    for ct in cell_types:
        spks = sca.spike_times_by_type.get(ct, np.array([]))
        ents.append(compute_entropy(spks, t0, t1))
    ax.bar(x_pos, ents, width, label='SCA', color=SCA_COLOR)
    
    # TUS
    ents = []
    for ct in cell_types:
        spks = tus.spike_times_by_type.get(ct, np.array([]))
        ents.append(compute_entropy(spks, t0, t1))
    ax.bar(x_pos + width, ents, width, label='TUS', color=TUS00540_COLOR)
    
    ax.set_xticks(x_pos)
    ax.set_xticklabels([_to_short_cell_label(ct) for ct in cell_types])
    ax.set_ylabel("Shannon Entropy (bits)")
    ax.set_title(f"ISI Entropy [{int(t0)}-{int(t1)}ms]", fontsize=13)
    ax.legend(loc='lower right')
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_Entropy.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- 4) Analog overlays (Ca_real + currents) ---
    analog_rows: List[Dict[str, object]] = []
    analog_t = load_analog_by_type_multi([tus.h5_path], cell_types=cell_types, currents=currents)
    analog_s = load_analog_by_type_multi([sca.h5_path], cell_types=cell_types, currents=currents)

    # Ca_real y-limits across both conditions/types
    ca_ymin = np.inf
    ca_ymax = -np.inf
    for ct in cell_types:
        for src in (analog_t, analog_s):
            if "Ca_real" not in src.get(ct, {}):
                continue
            _t, _mu, _sd = src[ct]["Ca_real"]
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
        if "Ca_real" in analog_t.get(ct, {}) and "Ca_real" in analog_s.get(ct, {}):
            tT, muT, sdT = analog_t[ct]["Ca_real"]
            tS, muS, sdS = analog_s[ct]["Ca_real"]
            ax.plot(tS, muS, color=c, lw=1.8, ls="--", alpha=0.85, label="SCA")
            ax.fill_between(tS, muS - sdS, muS + sdS, color=c, alpha=0.08, linewidth=0)
            ax.plot(tT, muT, color=c, lw=1.8, alpha=1.0, label="TUS")
            ax.fill_between(tT, muT - sdT, muT + sdT, color=c, alpha=0.12, linewidth=0)
            ax.set_title(_to_short_cell_label(ct), fontsize=11, fontweight="bold")
            ax.set_ylabel("Ca_real")
            ax.grid(True, alpha=0.25)
            if i == len(cell_types) - 1:
                ax.set_xlabel("Time (ms)")
            ax.legend(loc="upper right", ncol=2, fontsize=8)
            if np.isfinite(ca_ymin) and np.isfinite(ca_ymax):
                ax.set_ylim(ca_ymin, ca_ymax)
            analog_rows.append({"cell_type": ct, "var": "Ca_real", "condition": "TUS", **analog_metrics(tT, muT, t0, t1)})
            analog_rows.append({"cell_type": ct, "var": "Ca_real", "condition": "SCA", **analog_metrics(tS, muS, t0, t1)})
        else:
            ax.set_axis_off()
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_Ca_real.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    vars_present = []
    for var in currents:
        ok = any(var in analog_t.get(ct, {}) for ct in cell_types) or any(var in analog_s.get(ct, {}) for ct in cell_types)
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
                short = _to_short_cell_label(ct)
                if var in analog_s.get(ct, {}):
                    tS, muS, _sdS = analog_s[ct][var]
                    ax.plot(tS, muS, color=c, lw=1.4, ls="--", label=f"{short} SCA")
                    analog_rows.append({"cell_type": ct, "var": var, "condition": "SCA", **analog_metrics(tS, muS, t0, t1)})
                if var in analog_t.get(ct, {}):
                    tT, muT, _sdT = analog_t[ct][var]
                    ax.plot(tT, muT, color=c, lw=1.4, label=f"{short} TUS")
                    analog_rows.append({"cell_type": ct, "var": var, "condition": "TUS", **analog_metrics(tT, muT, t0, t1)})
            ax.axhline(0.0, color="k", lw=0.6, ls="--", alpha=0.4)
            ax.set_title(var, fontsize=11, fontweight="bold")
            ax.set_ylabel("pA")
            ax.grid(True, alpha=0.25)
            ax.legend(loc="best", fontsize=7, ncol=2)
        for j in range(len(vars_present), len(axes)):
            axes[j].set_axis_off()
        fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_Currents.png"), dpi=300, bbox_inches="tight")
        plt.close(fig)

    save_csv_rows(_write_with_prefix(prefix, outdir, "Analog_metrics.csv"), analog_rows)

    # --- 5) One-page summary figure ---
    fig = plt.figure(figsize=(12.5, 7.2), constrained_layout=True)
    gs = fig.add_gridspec(2, 3)
    ax_psth = fig.add_subplot(gs[:, 0])
    y_offset = 0.0
    for ct in cell_types:
        c = pps.COLORS.get(ct, "#333333")
        pop_size = canonical_population_size(ct)
        t_t, fr_t, _ = compute_psth(
            tus.spike_times_by_type[ct],
            tus.spike_senders_by_type[ct],
            common_duration,
            psth_bin_ms,
            population_size=pop_size,
        )
        t_s, fr_s, _ = compute_psth(
            sca.spike_times_by_type[ct],
            sca.spike_senders_by_type[ct],
            common_duration,
            psth_bin_ms,
            population_size=pop_size,
        )
        if t_t.size == 0 or t_s.size == 0:
            continue
        t_common = t_t if t_t.size <= t_s.size else t_s
        n = int(t_common.size)
        fr_t = fr_t[:n]
        fr_s = fr_s[:n]
        ax_psth.plot(t_common, fr_s + y_offset, color=c, lw=1.4, ls="--")
        ax_psth.plot(t_common, fr_t + y_offset, color=c, lw=1.4)
        label = _to_short_cell_label(ct)
        y_lab = float(y_offset + (np.nanmax(fr_t) if np.isfinite(np.nanmax(fr_t)) else 0.0) + 2.0)
        ax_psth.text(float(t_common[0]) if t_common.size else 0.0, y_lab, label, color=c, fontsize=9, fontweight="bold")
        y_offset += 35.0
    ax_psth.set_title("PSTH overlay (SCA=dashed, TUS=solid)", fontsize=11, fontweight="bold")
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
        data_t = {ct: _finite_array([r.get(metric, np.nan) for r in rows_t_by_type.get(ct, [])]) for ct in cell_types}
        data_s = {ct: _finite_array([r.get(metric, np.nan) for r in rows_s_by_type.get(ct, [])]) for ct in cell_types}
        data_n = {ct: _finite_array([r.get(metric, np.nan) for r in rows_n_by_type.get(ct, [])]) for ct in cell_types} if normal else {}
        plot_raincloud_compare(ax, data_n, data_s, data_t, "Normal", "SCA", "TUS", title, ylab, cell_types, show_pvalues=False)
    fig.savefig(_write_with_prefix(prefix, outdir, "Figure_Compare_Summary.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


# ----------------------------- Main pipeline -----------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Compare SCA vs multiple TUS outputs (pairwise), writing all results into one folder with prefixes.")
    parser.add_argument("--sca", default=DEFAULT_SCA_H5, help="Path to SCA .h5")
    parser.add_argument("--normal", default=DEFAULT_NORMAL_H5, help="Path to Normal .h5 (optional)")
    parser.add_argument(
        "--tus",
        default=",".join(DEFAULT_TUS_H5S),
        help="Comma-separated TUS .h5 paths, e.g. a.h5,b.h5",
    )
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR, help="Output directory")
    parser.add_argument("--t0", type=float, default=800.0, help="Analysis window start (ms) for per-neuron stats/PSD/analog metrics")
    parser.add_argument("--t1", type=float, default=1200.0, help="Analysis window end (ms) for per-neuron stats/PSD/analog metrics")
    parser.add_argument("--psth_bin_ms", type=float, default=10.0, help="PSTH bin width (ms)")
    parser.add_argument(
        "--psth_smooth_ms",
        type=float,
        default=30.0,
        help="PSTH smoothing window (ms) for mean/SEM curves (default: 30ms).",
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

    sca = load_spikes_by_type(args.sca, cell_types=cell_types)
    
    normal = None
    if args.normal and os.path.exists(args.normal):
        try:
            normal = load_spikes_by_type(args.normal, cell_types=cell_types)
            print(f"Loaded Normal: {args.normal}")
        except Exception as e:
            print(f"Warning: Failed to load Normal file {args.normal}: {e}")
    elif args.normal:
         print(f"Warning: Normal file {args.normal} not found. Proceeding without Normal condition.")

    tus_paths = [p.strip() for p in str(args.tus).split(",") if p.strip()]
    if not tus_paths:
        raise RuntimeError("No TUS files provided. Use --tus a.h5,b.h5")

    for tus_path in tus_paths:
        tus = load_spikes_by_type(tus_path, cell_types=cell_types)
        common_duration = float(min(sca.duration_ms, tus.duration_ms))
        t0, t1 = pps._clip_window(common_duration, args.t0, args.t1)
        prefix = _tus_prefix_from_path(tus_path)

        run_pairwise_sca_vs_tus(
            prefix=prefix,
            outdir=outdir,
            sca=sca,
            tus=tus,
            normal=normal,  # Pass normal
            common_duration=common_duration,
            t0=t0,
            t1=t1,
            cell_types=cell_types,
            currents=currents,
            psth_bin_ms=float(args.psth_bin_ms),
            psth_smooth_ms=float(getattr(args, "psth_smooth_ms", 30.0)),
            psd_bin_ms=float(args.psd_bin_ms),
            psd_max_hz=float(args.psd_max_hz),
            show_pvalues=bool(getattr(args, "show_pvalues", False)),
        )

    print(f"[OK] Outputs written to: {outdir}")
    return 0


# --- Advanced Analysis Helpers ---

def calculate_vector_strength(spike_times_ms: np.ndarray, freq_hz: float, t0: float, t1: float) -> Tuple[float, float, float]:
    """
    Calculate Entrainment (Vector Strength) and Mean Phase.
    Returns: (VS, MeanPhase_Rad, Rayleigh_Z_Score)
    """
    spikes = spike_times_ms[(spike_times_ms >= t0) & (spike_times_ms <= t1)]
    if spikes.size == 0:
        return 0.0, 0.0, 0.0
        
    period_ms = 1000.0 / freq_hz
    phases = (spikes % period_ms) / period_ms * 2 * np.pi
    
    # Vector Strength
    R_vec = np.sum(np.exp(1j * phases))
    R = np.abs(R_vec) / spikes.size
    mean_phase = np.angle(R_vec) 
    if mean_phase < 0:
        mean_phase += 2 * np.pi
        
    Z = spikes.size * (R ** 2)
    return float(R), float(mean_phase), float(Z)

def plot_phase_histogram(ax: plt.Axes, spike_times_ms: np.ndarray, freq_hz: float, t0: float, t1: float, color: str, label: str):
    """Plot Phase Histogram (Linear 0-2pi)."""
    spikes = spike_times_ms[(spike_times_ms >= t0) & (spike_times_ms <= t1)]
    if spikes.size == 0:
        return
    
    period_ms = 1000.0 / freq_hz
    phases = (spikes % period_ms) / period_ms * 2 * np.pi
    
    bins = np.linspace(0, 2*np.pi, 21)
    counts, _ = np.histogram(phases, bins=bins, density=True)
    centers = 0.5 * (bins[1:] + bins[:-1])
    counts = _moving_average_with_edge_padding(counts, 1) # Smooth
    
    ax.plot(centers, counts, color=color, lw=2, label=label)
    ax.fill_between(centers, 0, counts, color=color, alpha=0.1)

def plot_poincare_map(ax: plt.Axes, spike_times_ms: np.ndarray, t0: float, t1: float, color: str, label: str, max_isi: float = 200.0):
    """Plot ISI(n) vs ISI(n+1)."""
    spikes = spike_times_ms[(spike_times_ms >= t0) & (spike_times_ms <= t1)]
    if spikes.size < 3:
        return
    isis = np.diff(spikes)
    isi_n = isis[:-1]
    isi_n1 = isis[1:]
    
    mask = (isi_n < max_isi) & (isi_n1 < max_isi)
    ax.scatter(isi_n[mask], isi_n1[mask], color=color, alpha=0.7, s=8, label=label, edgecolors='none')

def compute_ccg(spikes_ref: np.ndarray, spikes_target: np.ndarray, bin_ms: float = 2.0, window_ms: float = 50.0) -> Tuple[np.ndarray, np.ndarray]:
    """
    Compute Raw Cross-Correlogram between two spike trains. 
    Returns (bin_centers, probability_density_or_counts).
    Inputs should be sorted for performance, but this function will sort them if needed.
    """
    if spikes_ref.size == 0 or spikes_target.size == 0:
        return np.array([]), np.array([])
        
    # Ensure sorted for searchsorted
    spikes_ref = np.sort(spikes_ref)
    spikes_target = np.sort(spikes_target)
        
    bins = np.arange(-window_ms, window_ms + bin_ms, bin_ms)
    
    # Vectorized searchsorted based CCG
    # For each spike in ref, find range in target [t-w, t+w]
    # This is much faster than python loops for large N
    
    # Find insertion points
    left_edges = spikes_ref - window_ms
    right_edges = spikes_ref + window_ms
    
    idx_l = np.searchsorted(spikes_target, left_edges)
    idx_r = np.searchsorted(spikes_target, right_edges)
    
    deltas = []
    # If distinct counts are small, Loop might be faster? No, list extend is fast.
    # But if total coincidences are huge, memory is issue. 
    # With 400ms window, N~1000, coincidence is manageable.
    for i in range(len(spikes_ref)):
        start, end = idx_l[i], idx_r[i]
        if end > start:
            # target spikes in window
            d = spikes_target[start:end] - spikes_ref[i]
            deltas.append(d)
            
    if not deltas:
        centers = 0.5*(bins[1:]+bins[:-1])
        return centers, np.zeros(len(bins)-1)
        
    all_deltas = np.concatenate(deltas)
    counts, _ = np.histogram(all_deltas, bins=bins)
    
    # Normalize: Probability of target spike per reference spike
    # Coincidence count / N_ref
    norm_factor = len(spikes_ref)
    if norm_factor > 0:
        counts = counts.astype(float) / norm_factor
    
    centers = 0.5 * (bins[1:] + bins[:-1])
    return centers, counts

def compute_corrected_ccg(spikes_ref: np.ndarray, spikes_target: np.ndarray, bin_ms: float = 2.0, window_ms: float = 50.0, jitter_window_ms: float = 20.0, n_jitters: int = 20) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute Jitter-Corrected CCG.
    Returns (centers, corrected_ccg, raw_ccg).
    Corrected = Raw - Mean(Jittered)
    """
    centers, raw = compute_ccg(spikes_ref, spikes_target, bin_ms, window_ms)
    if centers.size == 0:
        return centers, raw, raw
        
    jitter_sum = np.zeros_like(raw)
    valid_jitters = 0
    
    t_min = min(spikes_ref.min(), spikes_target.min()) if spikes_ref.size and spikes_target.size else 0
    t_max = max(spikes_ref.max(), spikes_target.max()) if spikes_ref.size and spikes_target.size else 1
    
    # Pre-sort ref only once
    spikes_ref_sorted = np.sort(spikes_ref)
    
    for _ in range(n_jitters):
        # Jitter target
        noise = np.random.uniform(-jitter_window_ms, jitter_window_ms, size=spikes_target.size)
        spikes_target_jittered = spikes_target + noise
        spikes_target_jittered = np.sort(spikes_target_jittered) # Re-sort after jitter
        
        _, j_ccg = compute_ccg(spikes_ref_sorted, spikes_target_jittered, bin_ms, window_ms)
        if j_ccg.size == raw.size:
            jitter_sum += j_ccg
            valid_jitters += 1
            
    if valid_jitters > 0:
        mean_jitter = jitter_sum / valid_jitters
        corrected = raw - mean_jitter
    else:
        corrected = raw
        
    return centers, corrected, raw

def compute_entropy(spike_times_ms: np.ndarray, t0: float, t1: float) -> float:
    """Compute Shannon Entropy of ISI distribution."""
    spikes = spike_times_ms[(spike_times_ms >= t0) & (spike_times_ms <= t1)]
    if spikes.size < 3:
        return 0.0
    isis = np.diff(spikes)
    # Bin limits? 0 to 200ms
    bins = np.linspace(0, 200, 50)
    counts, _ = np.histogram(isis, bins=bins, density=True)
    # P * log P
    p = counts[counts > 0] * (bins[1] - bins[0]) # approx probability
    # fix normalization
    p = p / np.sum(p)
    ent = -np.sum(p * np.log2(p))
    return float(ent)

if __name__ == "__main__":
    raise SystemExit(main())
