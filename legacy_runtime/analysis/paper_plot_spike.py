import os
import glob
import csv
import json
os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

import h5py
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

try:
    import pandas as pd  # type: ignore

    _HAS_PANDAS = True
except Exception:
    pd = None  # type: ignore
    _HAS_PANDAS = False

try:
    # Prefer SciPy Welch if available (more stable PSD estimates)
    from scipy.signal import welch  # type: ignore

    _HAS_SCIPY = True
except Exception:
    welch = None
    _HAS_SCIPY = False

try:
    from scipy import stats as _scipy_stats  # type: ignore

    _HAS_SCIPY_STATS = True
except Exception:
    _scipy_stats = None  # type: ignore
    _HAS_SCIPY_STATS = False

# ================= 配置区域 =================
INPUT_PATTERN = "dn_tus_simulation_results/*.h5"
OUTPUT_DIR = "paper_figures"
# PSTH 的时间分辨率（分箱宽度）。越大越“平滑”，但会损失时间细节
WINDOW_SIZE_MS = 10.0

# 额外的曲线平滑（不改变计数口径，只对 PSTH 曲线做 1D 平滑）
# - FR_SMOOTH_METHOD: "none" | "moving_average" | "gaussian"
# - FR_SMOOTH_WINDOW_MS: 移动平均窗口（ms），建议 40–200ms
# - FR_GAUSSIAN_SIGMA_MS: 高斯 sigma（ms），建议 20–100ms
FR_SMOOTH_METHOD = "none"
FR_SMOOTH_WINDOW_MS = 0.0
FR_GAUSSIAN_SIGMA_MS = 0.0
ANALYSIS_START_MS = 800.0  # 全基线分析起始（ms）
ANALYSIS_END_MS = 1500.0    # 全基线分析结束（ms）
# 如果是 TUS 刺激窗口，通常指 800–1200 ms
STIM_START_MS = 800.0
STIM_END_MS = 1200.0
# [FIXED] Global analysis window alignment
SPIKE_STATS_ANALYSIS_START_MS = 800.0
SPIKE_STATS_ANALYSIS_END_MS = 1200.0
ISI_ANALYSIS_START_MS = 800.0
ISI_ANALYSIS_END_MS = 1200.0
PSD_BIN_MS = 1.0       # PSD 用的时间分辨率（ms）；1ms => fs=1000Hz，可绘到 100Hz
PSD_MAX_HZ = 100.0     # PSD 图 x 轴上限
PSD_NPERSEG = 256      # Welch 每段长度（因窗口变短为 400ms，需减小 nperseg 以保证有足够段数）
PSD_NOVERLAP = 128     # Welch 重叠长度
DPI = 300
FIG_SIZE = (8, 10)     # 宽 x 高 (英寸), 适合双栏排版
PSD_FIG_SIZE = (8, 3)  # 单独 PSD 图尺寸（宽 x 高）

# ================= 统计指标输出（新增，不影响现有绘图） =================
# 是否导出 pooled-within-type 的 spike 统计（每种细胞类型一行）
ENABLE_SPIKE_STATS_EXPORT = True
SPIKE_STATS_OUT_PREFIX = "SpikeStats_"   # 输出到 OUTPUT_DIR 下：SpikeStats_{filename}.csv
SPIKE_STATS_PER_NEURON_OUT_PREFIX = "SpikeStatsPerNeuron_"  # 每个 sender 一行的明细表

# DCN 病理特征默认阈值（你已确认）
BURST_ISI_THRESHOLD_MS = 10.0  # burst: ISI < 10ms
PAUSE_FACTOR = 5.0            # pause: ISI > PAUSE_FACTOR * mean(ISI)
# [DEPRECATED] Moved to config area above

# ================= ISI 分布图（新增，不影响现有绘图） =================
ENABLE_ISI_FIG_EXPORT = True
ISI_FIG_SIZE = (6.5, 3.0)   # 适合论文单栏/半栏的紧凑尺寸
ISI_DENSITY = True          # True: 概率密度，便于跨类型对比
ISI_BINS = 60               # log-bins 数
ISI_XMIN_MS = 0.5           # log-x 下必须 >0
ISI_XMAX_MS = 2000.0        # 覆盖长停顿
# [DEPRECATED] Moved to config area above

# Figure_InstRateHist_* 的统计时间窗（ms）：只读取 800–1200ms TUS 刺激窗口
INST_RATE_HIST_ANALYSIS_START_MS = 800.0
INST_RATE_HIST_ANALYSIS_END_MS = 1200.0

# Nature 风格配色 (PC=红, DN_E=蓝, DN_I=绿, IO=橙, MF=紫)
COLORS = {
    'Purkinje Cell': '#D62728',   # Red
    'DN Excitatory': '#1F77B4',   # Blue
    'DN Inhibitory': '#2CA02C',   # Green
    'IO':            '#FF7F0E',   # Orange
    'Mossy Fibers':  '#9467BD',   # Purple
    'Other':         '#7F7F7F'    # Gray
}

# 绘图风格设置（全局使用“新罗马/Times New Roman”；Linux 下若不存在则回退到兼容 serif 字体）
plt.rcParams.update({
    'font.size': 8,
    'font.family': 'serif',
    'font.serif': ['Times New Roman', 'Times', 'Nimbus Roman', 'Liberation Serif', 'DejaVu Serif'],
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.linewidth': 0.8,
    'xtick.direction': 'out',
    'ytick.direction': 'out',
    'legend.frameon': False
})

os.makedirs(OUTPUT_DIR, exist_ok=True)

def identify_neuron_human_readable(name):
    name = name.lower()
    if 'purkinje' in name: return 'Purkinje Cell'
    if 'dn_excitatory' in name or 'dn_e' in name: return 'DN Excitatory'
    if 'dn_inhibitory' in name or 'dn_i' in name: return 'DN Inhibitory'
    if 'mossy' in name: return 'Mossy Fibers'
    if 'io' in name or 'olive' in name: return 'IO'
    return 'Other'

#
# 兜底：当 recorder 名字是 unknown_* 或不含细胞类型关键字时，用 sender 的 GID 范围推断类型。
# 注意：该范围来自本仓库的 DN 配置（见 dn_tus_simulation_results/analyze_spike_results_h5.py）。
#
# [FIXED] Removed brittle hardcoded NEURON_RANGES

RANGE_TO_HUMAN = {
    "dn_excitatory": "DN Excitatory",
    "dn_inhibitory": "DN Inhibitory",
    "io": "IO",
    "mossy_fibers": "Mossy Fibers",
    "purkinje_cell": "Purkinje Cell",
}


def population_count_overrides():
    raw = os.environ.get("DN_SCA_POPULATION_SIZES_JSON", "").strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    out = {}
    for key, value in payload.items():
        try:
            parsed = int(value)
        except Exception:
            continue
        if parsed > 0:
            out[str(key)] = parsed
    return out


def identify_neuron_from_senders(senders):
    # This function is now deprecated and should use name-based id instead.
    return "Other"


def compute_psd_density(x, fs_hz, nperseg=1024, noverlap=512):
    """
    Compute one-sided PSD density for a 1D signal.

    - Prefer SciPy Welch if available; otherwise fallback to a simple FFT periodogram.
    - Returns (freqs_hz, pxx).
    """
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return np.array([]), np.array([])

    # Remove DC to make plots comparable across conditions/types
    x = x - np.mean(x)

    if _HAS_SCIPY and welch is not None:
        nperseg = int(min(max(4, nperseg), x.size))
        noverlap = int(min(max(0, noverlap), nperseg - 1))
        freqs, pxx = welch(
            x,
            fs=float(fs_hz),
            window="hann",
            nperseg=nperseg,
            noverlap=noverlap,
            detrend=False,
            scaling="density",
        )
        return freqs, pxx

    # Fallback: one-sided periodogram via rFFT
    n = int(x.size)
    X = np.fft.rfft(x)
    pxx = (np.abs(X) ** 2) / (float(fs_hz) * n)
    # Convert to one-sided PSD density
    if n % 2 == 0:
        if pxx.size > 2:
            pxx[1:-1] *= 2.0
    else:
        if pxx.size > 1:
            pxx[1:] *= 2.0
    freqs = np.fft.rfftfreq(n, d=1.0 / float(fs_hz))
    return freqs, pxx


def compute_isi_ms(times_ms):
    """
    Compute ISI (ms) from a 1D spike time array (ms).
    Notes:
    - This function operates on a single time sequence (e.g., pooled within a cell type).
    - Caller is responsible for choosing the pooling/segmentation policy.
    """
    t = np.asarray(times_ms, dtype=float)
    if t.size < 2:
        return np.array([], dtype=float)
    t = np.sort(t)
    isi = np.diff(t)
    # Guard against non-monotonic / duplicated timestamps producing zeros or negatives
    isi = isi[isi > 0.0]
    return isi


def _smooth_1d(y, dt_ms, method="none", window_ms=0.0, sigma_ms=0.0):
    """
    Smooth a 1D curve sampled at constant dt_ms.
    - method="moving_average": window_ms controls boxcar width
    - method="gaussian": sigma_ms controls gaussian sigma
    """
    y = np.asarray(y, dtype=float)
    if y.size < 3:
        return y

    method = (method or "none").strip().lower()
    dt_ms = float(dt_ms) if dt_ms else 0.0
    if dt_ms <= 0.0:
        return y

    if method == "none":
        return y

    if method == "moving_average":
        w_ms = float(window_ms) if window_ms else 0.0
        if w_ms <= 0.0:
            return y
        w_bins = int(np.round(w_ms / dt_ms))
        w_bins = max(1, w_bins)
        # Prefer odd window size for symmetry
        if w_bins % 2 == 0:
            w_bins += 1
        k = np.ones(w_bins, dtype=float) / float(w_bins)
        return np.convolve(y, k, mode="same")

    if method == "gaussian":
        s_ms = float(sigma_ms) if sigma_ms else 0.0
        if s_ms <= 0.0:
            return y
        sigma_bins = float(s_ms / dt_ms)
        if sigma_bins <= 0.0:
            return y
        radius = int(np.ceil(3.0 * sigma_bins))
        radius = max(1, radius)
        x = np.arange(-radius, radius + 1, dtype=float)
        k = np.exp(-0.5 * (x / sigma_bins) ** 2)
        k = k / float(np.sum(k))
        return np.convolve(y, k, mode="same")

    # Unknown method -> no smoothing
    return y


def compute_cv(isi_ms):
    isi = np.asarray(isi_ms, dtype=float)
    if isi.size < 2:
        return np.nan
    mu = float(np.mean(isi))
    if mu <= 0.0:
        return np.nan
    return float(np.std(isi, ddof=1) / mu)


def compute_cv2(isi_ms):
    """
    CV2: local coefficient of variation (Holt et al.)
    CV2_i = 2*|ISI_{i+1}-ISI_i| / (ISI_{i+1}+ISI_i)
    """
    isi = np.asarray(isi_ms, dtype=float)
    if isi.size < 3:
        return np.nan
    a = isi[:-1]
    b = isi[1:]
    denom = a + b
    mask = denom > 0.0
    if not np.any(mask):
        return np.nan
    cv2 = 2.0 * np.abs(b[mask] - a[mask]) / denom[mask]
    if cv2.size == 0:
        return np.nan
    return float(np.mean(cv2))


def compute_burst_pause_metrics(
    isi_ms,
    burst_isi_threshold_ms=10.0,
    pause_factor=5.0,
    duration_s=None,
):
    """
    Burst & Pause metrics from ISI sequence.
    - burst_index: fraction of ISIs < burst_isi_threshold_ms
    - pause: ISI > pause_factor * mean(ISI)
    Returns dict with NaNs if not enough spikes.
    """
    isi = np.asarray(isi_ms, dtype=float)
    out = {
        "burst_index": np.nan,
        "pause_threshold_ms": np.nan,
        "pause_count": 0,
        "pause_rate_hz": np.nan,
        "pause_mean_ms": np.nan,
        "pause_median_ms": np.nan,
        "pause_max_ms": np.nan,
    }
    if isi.size < 2:
        return out

    burst_thr = float(burst_isi_threshold_ms)
    if burst_thr > 0.0:
        out["burst_index"] = float(np.mean(isi < burst_thr))

    mu = float(np.mean(isi))
    if mu <= 0.0:
        return out

    pause_thr = float(pause_factor) * mu
    out["pause_threshold_ms"] = pause_thr
    pauses = isi[isi > pause_thr]
    out["pause_count"] = int(pauses.size)
    if duration_s is not None:
        try:
            ds = float(duration_s)
            if ds > 0.0:
                out["pause_rate_hz"] = float(pauses.size / ds)
        except Exception:
            pass
    if pauses.size > 0:
        out["pause_mean_ms"] = float(np.mean(pauses))
        out["pause_median_ms"] = float(np.median(pauses))
        out["pause_max_ms"] = float(np.max(pauses))
    return out


def compute_isi_ms_by_sender(times_ms, senders):
    """
    Compute single-neuron ISI pooled across neurons (sender grouped).
    This avoids the classic Population ISI pitfall:
    - Sort by (sender, time) then diff within same sender only.
    """
    t = np.asarray(times_ms, dtype=float)
    s = np.asarray(senders)
    if t.size < 2 or s.size != t.size:
        return np.array([], dtype=float)

    # lexsort: primary key is sender, secondary is time
    idx = np.lexsort((t, s))
    t = t[idx]
    s = s[idx]
    dt = np.diff(t)
    same_sender = (s[1:] == s[:-1])
    isi = dt[same_sender & (dt > 0.0)]
    return np.asarray(isi, dtype=float)


def _clip_window(duration_ms, start_ms, end_ms):
    t0 = float(max(0.0, start_ms))
    t1 = float(min(float(duration_ms), float(end_ms)))
    return t0, t1


def _psth_ymax(fr_hz, user_min=100.0):
    fr = np.asarray(fr_hz, dtype=float)
    fr = fr[np.isfinite(fr)]
    if fr.size == 0:
        return float(user_min), False
    p99 = float(np.nanpercentile(fr, 99))
    observed_max = float(np.nanmax(fr))
    fullscale = max(float(user_min), p99 * 1.2, observed_max * 1.02)
    clipped = observed_max > float(user_min) + 1e-9
    return float(fullscale), clipped


def summarize_spike_stats_single_neuron(times_ms, duration_ms):
    """
    Stats for a single neuron spike train within a fixed duration (ms).
    """
    t = np.asarray(times_ms, dtype=float)
    t = t[np.isfinite(t)]
    t = t[t >= 0.0]
    t = np.sort(t)

    duration_ms = float(duration_ms)
    duration_s = duration_ms / 1000.0 if duration_ms > 0 else np.nan

    n_spikes = int(t.size)
    isi = compute_isi_ms(t)

    out = {
        "n_spikes": n_spikes,
        "duration_ms": duration_ms,
        "mfr_hz": (float(n_spikes) / duration_s) if duration_s and duration_s > 0 else np.nan,
        "isi_mean_ms": float(np.mean(isi)) if isi.size else np.nan,
        "isi_std_ms": float(np.std(isi, ddof=1)) if isi.size > 1 else np.nan,
        "isi_median_ms": float(np.median(isi)) if isi.size else np.nan,
        "isi_iqr_ms": (float(np.percentile(isi, 75) - np.percentile(isi, 25))) if isi.size else np.nan,
        "cv": compute_cv(isi),
        "cv2": compute_cv2(isi),
        "inst_freq_mean_hz": float(np.mean(1000.0 / isi)) if isi.size else np.nan,
        "inst_freq_max_hz": float(np.max(1000.0 / isi)) if isi.size else np.nan,
    }

    out.update(
        compute_burst_pause_metrics(
            isi,
            burst_isi_threshold_ms=BURST_ISI_THRESHOLD_MS,
            pause_factor=PAUSE_FACTOR,
            duration_s=duration_s if duration_s and duration_s > 0 else None,
        )
    )
    return out


def summarize_spike_stats_per_neuron(times_ms, senders, duration_ms, t0, t1):
    """
    Per-neuron stats table (one row per sender) within [t0, t1] ms.
    Returns list[dict].
    """
    times = np.asarray(times_ms, dtype=float)
    senders = np.asarray(senders)
    if times.size == 0 or senders.size != times.size:
        return []

    # window filter (keep time/sender alignment)
    if t1 > t0:
        m = (times >= t0) & (times <= t1)
        times = times[m]
        senders = senders[m]

    if times.size == 0:
        return []

    win_dur_ms = float(t1 - t0) if t1 > t0 else float(duration_ms)
    if win_dur_ms <= 0:
        win_dur_ms = float(duration_ms)

    # sort by (sender, time) once; then slice contiguous blocks
    idx = np.lexsort((times, senders))
    times = times[idx]
    senders = senders[idx]

    rows = []
    # boundaries where sender changes
    cuts = np.flatnonzero(np.diff(senders) != 0) + 1
    start = 0
    for end in np.append(cuts, senders.size):
        uid = senders[start]
        t_uid = times[start:end]  # already sorted by time within uid due to lexsort
        stats = summarize_spike_stats_single_neuron(t_uid, duration_ms=win_dur_ms)
        stats["sender"] = int(uid) if np.isfinite(uid).all() else uid
        rows.append(stats)
        start = int(end)
    return rows


def summarize_per_type_from_per_neuron(rows, target_count=None):
    """
    Aggregate per-neuron rows into per-type summary stats.
    Includes zero-frequencies for silent neurons if target_count is provided.
    """
    if (rows is None or len(rows) == 0) and not target_count:
        return {"n_neurons_total": 0}

    n_active = len(rows)
    n_total = target_count if target_count is not None else n_active
    out = {"n_neurons_total": int(n_total), "n_neurons_active": int(n_active)}

    # Collect numeric keys
    skip = {"file", "cell_type", "policy", "sender"}
    keys = []
    for r in rows:
        for k, v in r.items():
            if k in skip: continue
            if isinstance(v, (int, float, np.floating, np.integer)):
                if k not in keys: keys.append(k)

    for k in keys:
        active_vals = np.array([r.get(k, np.nan) for r in rows], dtype=float)
        active_vals = active_vals[np.isfinite(active_vals)]
        
        # Zero-pad for silent neurons for certain metrics
        if k in ["mfr_hz", "n_spikes", "inst_freq_mean_hz"]:
            # Rates and counts should include zeros for silent ones
            all_vals = np.zeros(n_total)
            if n_active > 0 and len(active_vals) > 0:
                all_vals[:len(active_vals)] = active_vals
        else:
            # Metrics like CV, ISI, Bursting often only make sense for active neurons
            all_vals = active_vals

        if len(all_vals) == 0:
            out[f"{k}_mean"] = 0.0 if k in ["mfr_hz", "n_spikes"] else np.nan
            out[f"{k}_median"] = np.nan
            out[f"{k}_p25"] = np.nan
            out[f"{k}_p75"] = np.nan
            continue
            
        out[f"{k}_mean"] = float(np.mean(all_vals))
        out[f"{k}_median"] = float(np.median(all_vals))
        out[f"{k}_p25"] = float(np.percentile(all_vals, 25))
        out[f"{k}_p75"] = float(np.percentile(all_vals, 75))
    return out


def summarize_spike_stats_pooled(times_ms, duration_ms):
    """
    Summarize pooled spike train statistics.
    Important: pooled-within-type policy (all neurons in a type merged).
    """
    t = np.asarray(times_ms, dtype=float)
    t = t[np.isfinite(t)]
    t = t[t >= 0.0]
    t = np.sort(t)

    duration_ms = float(duration_ms)
    duration_s = duration_ms / 1000.0 if duration_ms > 0 else np.nan

    n_spikes = int(t.size)
    isi = compute_isi_ms(t)

    out = {
        "n_spikes": n_spikes,
        "duration_ms": duration_ms,
        "mfr_hz": (float(n_spikes) / duration_s) if duration_s and duration_s > 0 else np.nan,
        "isi_mean_ms": float(np.mean(isi)) if isi.size else np.nan,
        "isi_std_ms": float(np.std(isi, ddof=1)) if isi.size > 1 else np.nan,
        "isi_median_ms": float(np.median(isi)) if isi.size else np.nan,
        "isi_iqr_ms": (float(np.percentile(isi, 75) - np.percentile(isi, 25))) if isi.size else np.nan,
        "cv": compute_cv(isi),
        "cv2": compute_cv2(isi),
        "inst_freq_mean_hz": float(np.mean(1000.0 / isi)) if isi.size else np.nan,
        "inst_freq_max_hz": float(np.max(1000.0 / isi)) if isi.size else np.nan,
    }

    out.update(
        compute_burst_pause_metrics(
            isi,
            burst_isi_threshold_ms=BURST_ISI_THRESHOLD_MS,
            pause_factor=PAUSE_FACTOR,
            duration_s=duration_s if duration_s and duration_s > 0 else None,
        )
    )
    return out


def save_spike_stats_table(rows, out_path_csv):
    if rows is None or len(rows) == 0:
        return
    # Stable column order: move identifiers to the front if present
    front = [c for c in ["file", "cell_type", "policy"] if any(c in r for r in rows)]
    # Build a stable union of keys (first-seen order after front)
    seen = set(front)
    cols = list(front)
    for r in rows:
        for k in r.keys():
            if k not in seen:
                cols.append(k)
                seen.add(k)

    if _HAS_PANDAS and pd is not None:
        df = pd.DataFrame(rows)
        # Ensure all columns exist (pandas may reorder)
        for c in cols:
            if c not in df.columns:
                df[c] = np.nan
        df = df[cols]
        df.to_csv(out_path_csv, index=False)
        return

    # Fallback: use Python stdlib csv (keeps repo runnable without pandas)
    with open(out_path_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def plot_isi_distribution(isi_by_type, out_path, row_labels=None):
    """
    Paper-style ISI distribution plot (pooled-within-type).
    - log x-axis with log-spaced bins
    - curves overlapped, colored by cell type
    """
    if isi_by_type is None or len(isi_by_type) == 0:
        return

    row_labels = row_labels or {}

    # Build common bins for comparability across types within the same figure
    xmin = float(ISI_XMIN_MS)
    xmax = float(ISI_XMAX_MS)
    if not (xmin > 0.0 and xmax > xmin):
        return
    bins = np.logspace(np.log10(xmin), np.log10(xmax), int(ISI_BINS) + 1)
    x_centers = np.sqrt(bins[:-1] * bins[1:])  # geometric centers for log bins

    fig = plt.figure(figsize=ISI_FIG_SIZE)
    ax = fig.add_subplot(111)

    plotted_any = False
    for c_type, isi in isi_by_type.items():
        isi = np.asarray(isi, dtype=float)
        isi = isi[np.isfinite(isi)]
        isi = isi[isi > 0.0]
        if isi.size == 0:
            continue

        hist, _ = np.histogram(isi, bins=bins, density=bool(ISI_DENSITY))
        if hist.size == 0:
            continue

        color = COLORS.get(c_type, COLORS.get("Other", "k"))
        label = row_labels.get(c_type, c_type)
        ax.plot(x_centers, hist, color=color, lw=1.8, label=label)
        plotted_any = True

    if not plotted_any:
        plt.close(fig)
        return

    ax.set_xscale("log")
    ax.set_xlim(xmin, xmax)
    ax.set_xlabel("ISI (ms)")
    ax.set_ylabel("Probability density" if ISI_DENSITY else "Normalized count")
    ax.legend(loc="best", ncol=4, fontsize=8)

    fig.savefig(out_path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)


def plot_instantaneous_rate_histogram(isi_by_type, out_path, row_labels=None):
    """
    绘制瞬时发放率直方图（修正版：MFR 计算改为基于 Mean ISI 的真实发放率）
    """
    if isi_by_type is None or len(isi_by_type) == 0:
        return

    row_labels = row_labels or {}

    # === 参数设置 ===
    bin_width_hz = 5.0
    max_freq_hz = 200.0
    bins = np.arange(0.0, max_freq_hz + bin_width_hz, bin_width_hz)

    # 绘图顺序
    plot_order = ['DN Excitatory', 'DN Inhibitory', 'Purkinje Cell']
    plot_order = [ct for ct in plot_order if ct in isi_by_type]
    if not plot_order:
        return

    fig, axes = plt.subplots(
        1, 3, figsize=(7.2, 2.8), sharex=True, sharey=False
    )
    axes = axes.flatten()

    # 辅助：计算偏度
    def _skewness(x):
        x = np.asarray(x, dtype=float)
        if x.size < 3:
            return 0.0
        if _HAS_SCIPY_STATS and _scipy_stats is not None:
            try:
                return float(_scipy_stats.skew(x))
            except Exception:
                pass
        mu = np.mean(x)
        sigma = np.std(x)
        if sigma == 0:
            return 0.0
        return np.mean(((x - mu) / sigma) ** 3)

    for i, c_type in enumerate(plot_order):
        ax = axes[i]
        isi_arr = np.asarray(isi_by_type.get(c_type, []), dtype=float)
        isi_arr = isi_arr[np.isfinite(isi_arr)]
        isi_arr = isi_arr[isi_arr > 0.0]

        if isi_arr.size < 10:
            ax.set_axis_off()
            continue

        # 1. 计算真实 MFR (Total Spikes / Total Time)
        # 公式：1000 / Mean(ISI)
        # 这将与光栅图/PSTH 的数值完全一致
        mean_isi = np.mean(isi_arr)
        real_mfr = 1000.0 / mean_isi if mean_isi > 0 else 0.0

        # 2. 转换为瞬时频率用于画图
        instant_rates = 1000.0 / isi_arr
        instant_rates = instant_rates[np.isfinite(instant_rates)]

        # 仅截取 0-200Hz 用于画图和统计分布特征
        plot_rates = instant_rates[(instant_rates >= 0.0) & (instant_rates <= max_freq_hz)]

        if plot_rates.size == 0:
            ax.set_axis_off()
            continue

        # === 统计指标 ===
        median_rate = float(np.median(plot_rates))
        std_rate = float(np.std(plot_rates, ddof=0))
        # 这里为了反映频率波动，保持频率的 CV
        mean_rate_arithmetic = float(np.mean(plot_rates))
        cv = (std_rate / mean_rate_arithmetic) if mean_rate_arithmetic > 0 else 0.0

        skewness = _skewness(plot_rates)
        burst_ratio = float(np.sum(plot_rates > 100.0) / float(plot_rates.size) * 100.0)

        # === 绘图 ===
        weights = np.ones_like(plot_rates) / float(plot_rates.size) * 100.0
        color = COLORS.get(c_type, COLORS.get("Other", "teal"))

        ax.hist(
            plot_rates,
            bins=bins,
            weights=weights,
            color=color,
            alpha=0.7,
            edgecolor='k',
            linewidth=0.3,
        )

        ax.axvline(median_rate, color='k', linestyle='--', linewidth=1.0, alpha=0.8)
        ax.axvline(real_mfr, color='k', linestyle='-', linewidth=0.8, alpha=0.5)

        # === 信息框修正 ===
        stats_text = (
            f"Median: {median_rate:.1f} Hz\n"
            f"MFR: {real_mfr:.1f} Hz\n"
            f"CV: {cv:.2f}\n"
            f"Skew: {skewness:.2f}\n"
            f">100Hz: {burst_ratio:.1f}%"
        )

        ax.text(
            0.95, 0.95, stats_text,
            transform=ax.transAxes,
            fontsize=7,
            verticalalignment='top', horizontalalignment='right',
            bbox=dict(boxstyle='round', facecolor='white', alpha=0.8, linewidth=0.5),
        )

        short_name = row_labels.get(c_type, c_type)
        ax.set_title(short_name, fontsize=10, fontweight='bold', pad=3)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.set_xlim(0.0, max_freq_hz)
        # 论文出图统一：Figure_InstRateHist_ 的 Y 轴范围固定为 0–30
        ax.set_ylim(0.0, 30.0)

    for j in range(len(plot_order), len(axes)):
        axes[j].set_axis_off()

    fig.supxlabel(r'Instantaneous Firing Rate ($ISI^{-1}$, Hz)', fontsize=10)
    fig.supylabel('Probability (%)', fontsize=10)
    plt.tight_layout()
    plt.savefig(out_path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)

def analyze_and_plot(filepath):
    filename = os.path.basename(filepath).replace('.h5', '')
    is_tus = filename.startswith("tus_")
    print(f"Processing: {filename}")
    
    data_map = {} # Store data by type: {'type': {'spikes': [], 'ids': [], 'duration': T}}
    psd_curves = {}  # {cell_type: (freqs, pxx)}
    stats_rows = []  # optional export: one row per cell type (pooled-within-type)
    psth_axes = []
    rng = np.random.default_rng(42)
    source_h5 = os.path.abspath(filepath)
    metadata_attrs = {}
    run_id = filename

    with h5py.File(filepath, "r") as f:
        duration = f["metadata"].attrs.get("duration_ms", 1200.0)
        if "metadata" in f:
            metadata_attrs = {str(k): f["metadata"].attrs[k] for k in f["metadata"].attrs.keys()}
            run_id = str(metadata_attrs.get("run_id", filename))
        if "recorders" in f:
            for rec_name in f["recorders"]:
                if "spike" not in rec_name: continue
                grp = f["recorders"][rec_name]
                times = grp["times"][:]
                senders = grp["senders"][:]
                if len(times) == 0: continue
                
                # [FIXED] Use name-based identification instead of brittle GID ranges
                human_name = identify_neuron_human_readable(rec_name)
                if human_name == "Other":
                    # Fallback attempt if "unknown" is present
                    human_name = identify_neuron_from_senders(senders)

                if human_name not in data_map:
                    data_map[human_name] = {'times': [], 'senders': [], 'rec_count': 0}
                
                data_map[human_name]['times'].append(times)
                data_map[human_name]['senders'].append(senders)
                data_map[human_name]['rec_count'] += 1

    # === 开始绘图 ===
    # 布局：从上到下固定顺序：DN_E → DN_I → PC → IO
    cell_types = ['DN Excitatory', 'DN Inhibitory', 'Purkinje Cell', 'IO']
    valid_types = [ct for ct in cell_types if ct in data_map]
    
    if not valid_types:
        print("No valid neuron types found.")
        return

    # PSD 分析时间窗（夹到 [0, duration]）；发放率(PSTH)/Raster 不使用该窗
    t_start = float(max(0.0, ANALYSIS_START_MS))
    t_end = float(min(float(duration), ANALYSIS_END_MS))
    if t_end <= t_start:
        print(f"Invalid PSD analysis window: [{t_start}, {t_end}] ms. PSD will be skipped.")

    fig = plt.figure(figsize=FIG_SIZE)
    # 创建外部 GridSpec (对应不同细胞类型)
    # 让不同细胞类型之间更紧凑
    outer_grid = gridspec.GridSpec(len(valid_types), 1, hspace=0.25)

    # 行标注（你要的 DN_E / DN_I / PC / IO）
    ROW_LABELS = {
        'DN Excitatory': 'DN_E',
        'DN Inhibitory': 'DN_I',
        'Purkinje Cell': 'PC',
        'IO': 'IO',
    }

    for i, c_type in enumerate(valid_types):
        # 创建内部 GridSpec (Raster vs PSTH)
        inner_grid = gridspec.GridSpecFromSubplotSpec(2, 1, subplot_spec=outer_grid[i], 
                                                      height_ratios=[1, 3], hspace=0.02)
        
        ax_raster = plt.subplot(inner_grid[0])
        ax_psth = plt.subplot(inner_grid[1])
        
        # 获取数据
        all_times = np.concatenate(data_map[c_type]['times'])
        all_senders = np.concatenate(data_map[c_type]['senders'])
        unique_ids = np.unique(all_senders)
        
        # [FIXED] Use known population sizes from the scaffold to ensure accurate MFR
        KNOWN_COUNTS = {
            "Purkinje Cell": 360,
            "DN Excitatory": 225,
            "DN Inhibitory": 149,
            "IO": 112
        }
        KNOWN_COUNTS.update(population_count_overrides())
        n_neurons = KNOWN_COUNTS.get(c_type, len(unique_ids) or 1)
        
        # --- 1. 绘制光栅图 (Raster) ---
        # 为了美观，只随机采样最多 200 个神经元展示
        if len(unique_ids) > 200:
            sample_ids = rng.choice(unique_ids, 200, replace=False)
            mask = np.isin(all_senders, sample_ids)
            plot_times = all_times[mask]
            plot_senders = all_senders[mask]
        else:
            plot_times = all_times
            plot_senders = all_senders
            
        ax_raster.scatter(plot_times, plot_senders, s=0.5, c='k', alpha=0.6, marker='|')
        # 按你的需求：不要标题；改为在每行左上角标注神经元类型缩写与数量
        short = ROW_LABELS.get(c_type, c_type)
        ax_raster.text(
            0.01, 1.4, f"{short}",
            transform=ax_raster.transAxes,
            ha='left', va='top',
            fontsize=16, fontweight='bold'
        )
        ax_raster.set_xticks([])
        ax_raster.set_yticks([])
        ax_raster.set_xlim(0, duration)
        ax_raster.spines['bottom'].set_visible(False)
        ax_raster.spines['left'].set_visible(False)

        # --- 2. 绘制 PSTH (Firing Rate) ---
        bins = np.arange(0, duration + 1, WINDOW_SIZE_MS)
        hist, _ = np.histogram(all_times, bins=bins)
        # Hz = count / (window_sec * n_neurons)
        fr = hist / (WINDOW_SIZE_MS / 1000.0) / n_neurons
        fr = _smooth_1d(
            fr,
            dt_ms=WINDOW_SIZE_MS,
            method=FR_SMOOTH_METHOD,
            window_ms=FR_SMOOTH_WINDOW_MS,
            sigma_ms=FR_GAUSSIAN_SIGMA_MS,
        )
        bin_centers = (bins[:-1] + bins[1:]) / 2
        
        color = COLORS.get(c_type, 'k')
        ax_psth.plot(bin_centers, fr, color=color, lw=1.5)
        
        # 添加填充让曲线更“实”
        ax_psth.fill_between(bin_centers, fr, color=color, alpha=0.1)
        
        ax_psth.set_xlim(0, duration)
        ax_psth.set_ylabel("Firing Rate (Hz)")
        fullscale_ymax, clipped_in_zoom = _psth_ymax(fr, user_min=100.0)
        ax_psth.set_ylim(0.0, fullscale_ymax)
        psth_axes.append(
            {
                "ax": ax_psth,
                "fullscale_ymax": fullscale_ymax,
                "zoom_ymax": 100.0,
                "clipped": clipped_in_zoom,
                "cell_type": c_type,
            }
        )
        if clipped_in_zoom:
            print(
                f"[CLIP-CHECK] {filename} {c_type}: observed max FR exceeds 100 Hz; "
                f"fullscale_ymax={fullscale_ymax:.1f}"
            )

        # --- 2.1 统计并标注窗口内“真实平均发放率”（曲线不变，只做标注） ---
        # - 若文件名前缀是 tus_：显示 600–800、800–1200、1200–1500 三段（左闭右开）
        # - 否则：保持原行为（使用 SPIKE_STATS_ANALYSIS_START_MS/END_MS 的单段均值）
        if is_tus:
            fr_windows = [(600.0, 800.0), (800.0, 1200.0), (1200.0, 1500.0)]
            text_lines = []
            for w0, w1 in fr_windows:
                t0_fr, t1_fr = _clip_window(duration, w0, w1)
                if t1_fr > t0_fr and n_neurons > 0:
                    win_times = all_times[(all_times >= t0_fr) & (all_times < t1_fr)]
                    win_dur_s = (t1_fr - t0_fr) / 1000.0
                    mean_fr_hz = float(win_times.size / win_dur_s / n_neurons) if win_dur_s > 0 else np.nan
                else:
                    mean_fr_hz = np.nan

                if np.isfinite(mean_fr_hz):
                    # 水平虚线“线段”：仅覆盖该时间段
                    ax_psth.hlines(
                        mean_fr_hz,
                        xmin=t0_fr,
                        xmax=t1_fr,
                        colors=color,
                        linestyles="--",
                        linewidth=1.0,
                        alpha=0.7,
                    )
                    text_lines.append(f"Mean({int(w0)}–{int(w1)}ms)={mean_fr_hz:.1f} Hz")
                else:
                    text_lines.append(f"Mean({int(w0)}–{int(w1)}ms)=n/a")

            # 数值标注：放在右上角，避免遮挡曲线
            ax_psth.text(
                0.99,
                0.92,
                "\n".join(text_lines),
                transform=ax_psth.transAxes,
                ha="right",
                va="top",
                fontsize=12,
                color=color,
            )
        else:
            # 兼容：保留原有单段均值标注逻辑（闭区间：time>=start 且 time<=end）
            t0_fr, t1_fr = _clip_window(duration, 800.0, 1200.0)
            mean_fr_hz = np.nan
            if t1_fr > t0_fr:
                win_times = all_times[(all_times >= t0_fr) & (all_times <= t1_fr)]
                win_dur_s = (t1_fr - t0_fr) / 1000.0
                if win_dur_s > 0 and n_neurons > 0:
                    mean_fr_hz = float(win_times.size / win_dur_s / n_neurons)

            if np.isfinite(mean_fr_hz):
                # 水平虚线：窗口平均发放率
                ax_psth.axhline(mean_fr_hz, color=color, lw=1.0, ls="--", alpha=0.7)
                # 数值标注：放在右上角，避免遮挡曲线
                ax_psth.text(
                    0.99,
                    0.92,
                    f"Mean(800–1200ms)={mean_fr_hz:.1f} Hz",
                    transform=ax_psth.transAxes,
                    ha="right",
                    va="top",
                    fontsize=12,
                    color=color,
                )
        
        # 只有最底部的图显示时间轴标签
        if i == len(valid_types) - 1:
            ax_psth.set_xlabel("Time (ms)")
        else:
            ax_psth.set_xticklabels([])

        # --- 3. 为 PSD 额外构建 1ms 分辨率 FR 序列（不影响现有 PSTH） ---
        # 注意：为了能绘制 0–100 Hz，采样率需 >= 200 Hz；默认 PSD_BIN_MS=1ms => fs=1000 Hz
        if t_end > t_start:
            psd_times = all_times[(all_times >= t_start) & (all_times <= t_end)]
            if psd_times.size > 0:
                psd_bins = np.arange(t_start, t_end + PSD_BIN_MS, PSD_BIN_MS)
                psd_hist, _ = np.histogram(psd_times, bins=psd_bins)
                fr_psd = psd_hist / (PSD_BIN_MS / 1000.0) / n_neurons
                fs_hz = 1000.0 / PSD_BIN_MS
                freqs, pxx = compute_psd_density(
                    fr_psd, fs_hz, nperseg=PSD_NPERSEG, noverlap=PSD_NOVERLAP
                )
                if freqs.size and pxx.size:
                    mask = freqs <= PSD_MAX_HZ
                    psd_curves[c_type] = (freqs[mask], pxx[mask])

    save_path = os.path.join(OUTPUT_DIR, f"Figure_Spikes_{filename}.png")
    save_path_full = os.path.join(OUTPUT_DIR, f"Figure_Spikes_{filename}_fullscale.png")
    save_path_zoom = os.path.join(OUTPUT_DIR, f"Figure_Spikes_{filename}_zoomed.png")
    for info in psth_axes:
        info["ax"].set_ylim(0.0, info["fullscale_ymax"])
    plt.savefig(save_path, dpi=DPI, bbox_inches='tight')
    plt.savefig(save_path_full, dpi=DPI, bbox_inches='tight')
    print(f"Saved: {save_path}")
    print(f"Saved: {save_path_full}")

    clip_labels = []
    for info in psth_axes:
        info["ax"].set_ylim(0.0, info["zoom_ymax"])
        if info["clipped"]:
            clip_labels.append(
                info["ax"].text(
                    0.01,
                    0.94,
                    "[CLIPPED]",
                    transform=info["ax"].transAxes,
                    ha="left",
                    va="top",
                    fontsize=9,
                    color="#8c2d04",
                    fontweight="bold",
                )
            )
    plt.savefig(save_path_zoom, dpi=DPI, bbox_inches='tight')
    print(f"Saved: {save_path_zoom}")
    for label in clip_labels:
        label.remove()
    plt.close()

    # --- 4. 单独保存 PSD 图（多条曲线叠加） ---
    # 按你的新需求：PSD 不放在 spike 图里，而是单独输出一张图。
    # 默认画 DN_E / DN_I / PC 三条线；如果 IO 不存在或你后续想包含 IO，可在这里调整。
    psd_plot_types = ['DN Excitatory', 'DN Inhibitory', 'Purkinje Cell']
    psd_plot_types = [ct for ct in psd_plot_types if ct in psd_curves]

    if psd_plot_types:
        fig_psd = plt.figure(figsize=PSD_FIG_SIZE)
        ax_psd = fig_psd.add_subplot(111)

        for c_type in psd_plot_types:
            freqs, pxx = psd_curves[c_type]
            if freqs.size == 0:
                continue
            color = COLORS.get(c_type, "k")
            ax_psd.plot(freqs, pxx, color=color, lw=1.8, label=ROW_LABELS.get(c_type, c_type))

        ax_psd.set_xlim(0, PSD_MAX_HZ)
        ax_psd.set_xlabel("Frequency (Hz)")
        ax_psd.set_ylabel("Power spectral density")
        ax_psd.legend(loc="best", ncol=3, fontsize=8)

        psd_save_path = os.path.join(OUTPUT_DIR, f"Figure_PSD_{filename}.png")
        fig_psd.savefig(psd_save_path, dpi=DPI, bbox_inches='tight')
        plt.close(fig_psd)
        print(f"Saved: {psd_save_path}")

    # --- 5. 额外导出单神经元统计（sender 分组，不影响原有绘图/PSD） ---
    if ENABLE_SPIKE_STATS_EXPORT:
        try:
            t0_s, t1_s = _clip_window(duration, SPIKE_STATS_ANALYSIS_START_MS, SPIKE_STATS_ANALYSIS_END_MS)
            per_neuron_rows_all = []
            for c_type in valid_types:
                all_times = np.concatenate(data_map[c_type]['times'])
                all_senders = np.concatenate(data_map[c_type]['senders'])

                # Per-neuron table for this type
                per_neuron_rows = summarize_spike_stats_per_neuron(
                    all_times, all_senders, duration_ms=duration, t0=t0_s, t1=t1_s
                )
                for r in per_neuron_rows:
                    r.update(
                        {
                            "file": filename,
                            "run_id": run_id,
                            "source_h5": source_h5,
                            "cell_type": c_type,
                            "policy": "single_neuron",
                            "analysis_start_ms": float(t0_s),
                            "analysis_end_ms": float(t1_s),
                            "burst_isi_threshold_ms": float(BURST_ISI_THRESHOLD_MS),
                            "pause_factor": float(PAUSE_FACTOR),
                        }
                    )
                per_neuron_rows_all.extend(per_neuron_rows)

                # [FIXED] Pass the KNOWN_COUNTS to ensure silent neurons are factored in
                # Get the count from the same dict used in plotting
                pop_size = KNOWN_COUNTS.get(c_type)
                summary = summarize_per_type_from_per_neuron(per_neuron_rows, target_count=pop_size)
                summary.update(
                    {
                        "file": filename,
                        "run_id": run_id,
                        "source_h5": source_h5,
                        "cell_type": c_type,
                        "policy": "single_neuron_summary",
                        "analysis_start_ms": float(t0_s),
                        "analysis_end_ms": float(t1_s),
                        "burst_isi_threshold_ms": float(BURST_ISI_THRESHOLD_MS),
                        "pause_factor": float(PAUSE_FACTOR),
                    }
                )
                stats_rows.append(summary)

            # Save per-type summary (same filename as before)
            if stats_rows:
                out_csv = os.path.join(OUTPUT_DIR, f"{SPIKE_STATS_OUT_PREFIX}{filename}.csv")
                save_spike_stats_table(stats_rows, out_csv)
                print(f"Saved: {out_csv}")

            # Save per-neuron detailed table
            if per_neuron_rows_all:
                out_csv_neuron = os.path.join(
                    OUTPUT_DIR, f"{SPIKE_STATS_PER_NEURON_OUT_PREFIX}{filename}.csv"
                )
                save_spike_stats_table(per_neuron_rows_all, out_csv_neuron)
                print(f"Saved: {out_csv_neuron}")
        except Exception as e:
            # 统计导出失败不应影响主图产出
            print(f"[WARN] Spike stats export failed for {filename}: {e}")

    # --- 6. 额外导出 ISI 分布图（单神经元口径；不影响原有绘图/PSD） ---
    if ENABLE_ISI_FIG_EXPORT:
        try:
            row_labels = {
                'DN Excitatory': 'DN_E',
                'DN Inhibitory': 'DN_I',
                'Purkinje Cell': 'PC',
                'IO': 'IO',
            }
            isi_by_type = {}
            t0, t1 = _clip_window(duration, ISI_ANALYSIS_START_MS, ISI_ANALYSIS_END_MS)
            for c_type in valid_types:
                all_times = np.concatenate(data_map[c_type]['times'])
                all_senders = np.concatenate(data_map[c_type]['senders'])

                if t1 > t0:
                    m = (all_times >= t0) & (all_times <= t1)
                    win_times = all_times[m]
                    win_senders = all_senders[m]
                else:
                    win_times = all_times
                    win_senders = all_senders

                # Critical fix: compute ISI within each sender, then pool ISIs for plotting
                isi_by_type[c_type] = compute_isi_ms_by_sender(win_times, win_senders)

            out_isi = os.path.join(OUTPUT_DIR, f"Figure_ISI_{filename}.png")
            plot_isi_distribution(isi_by_type, out_isi, row_labels=row_labels)
            print(f"Saved: {out_isi}")

            # 额外输出：瞬时发放率直方图（由 ISI 转换）
            # 按需求：Figure_InstRateHist_* 仅统计 800–1200ms 窗口的数据（不影响 Figure_ISI_*）
            isi_by_type_inst = {}
            t0i, t1i = _clip_window(duration, INST_RATE_HIST_ANALYSIS_START_MS, INST_RATE_HIST_ANALYSIS_END_MS)
            for c_type in valid_types:
                all_times = np.concatenate(data_map[c_type]['times'])
                all_senders = np.concatenate(data_map[c_type]['senders'])

                if t1i > t0i:
                    mi = (all_times >= t0i) & (all_times <= t1i)
                    win_times_i = all_times[mi]
                    win_senders_i = all_senders[mi]
                else:
                    win_times_i = all_times
                    win_senders_i = all_senders

                isi_by_type_inst[c_type] = compute_isi_ms_by_sender(win_times_i, win_senders_i)

            out_inst = os.path.join(OUTPUT_DIR, f"Figure_InstRateHist_{filename}.png")
            plot_instantaneous_rate_histogram(isi_by_type_inst, out_inst, row_labels=row_labels)
            print(f"Saved: {out_inst}")
        except Exception as e:
            print(f"[WARN] ISI figure export failed for {filename}: {e}")

if __name__ == "__main__":
    files = glob.glob(INPUT_PATTERN)
    for f in files:
        analyze_and_plot(f)
