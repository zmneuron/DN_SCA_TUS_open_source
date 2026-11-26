#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import numpy as np

try:
    from scipy.stats import mannwhitneyu as _mw_u  # type: ignore

    _HAS_SCIPY = True
except Exception:
    _mw_u = None
    _HAS_SCIPY = False

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in os.sys.path:
    os.sys.path.insert(0, str(PROJECT_ROOT))

from paper_results._settings import KNOWN_POPULATION_SIZES, ZERO_PAD_POPULATION_METRICS

DEFAULT_METRICS = (
    "mfr_hz",
    "cv2",
    "burst_index",
    "pause_rate_hz",
    "pause_mean_ms",
    "pause_max_ms",
)


def _slug(label: str) -> str:
    slug = re.sub(r"[^0-9a-zA-Z]+", "_", str(label).strip().lower()).strip("_")
    return slug or "condition"


def _finite(values: Iterable[float]) -> np.ndarray:
    arr = np.asarray(list(values), dtype=float)
    return arr[np.isfinite(arr)]


def _float_or_nan(value: object) -> float:
    try:
        return float(value)
    except Exception:
        return math.nan


def _median_iqr(values: np.ndarray) -> tuple[float, float, float]:
    if values.size == 0:
        return (math.nan, math.nan, math.nan)
    return (
        float(np.nanmedian(values)),
        float(np.nanpercentile(values, 25)),
        float(np.nanpercentile(values, 75)),
    )


def _safe_ratio(a: float, b: float) -> float:
    if not np.isfinite(a) or not np.isfinite(b) or b == 0.0:
        return math.nan
    return float(a / b)


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _mann_whitney_u_pvalue(x: np.ndarray, y: np.ndarray) -> float:
    x = _finite(x)
    y = _finite(y)
    if x.size < 2 or y.size < 2:
        return math.nan

    if _HAS_SCIPY and _mw_u is not None:
        try:
            return float(_mw_u(x, y, alternative="two-sided").pvalue)
        except Exception:
            pass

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

    n1 = int(x.size)
    n2 = int(y.size)
    r1 = float(np.sum(ranks[:n1]))
    u1 = r1 - (n1 * (n1 + 1)) / 2.0
    u2 = float(n1 * n2) - u1
    u = min(u1, u2)
    mu = n1 * n2 / 2.0
    sigma = (n1 * n2 * (n1 + n2 + 1) / 12.0) ** 0.5
    if sigma <= 0:
        return math.nan
    z_stat = (u - mu + 0.5) / sigma
    return float(2.0 * (1.0 - _normal_cdf(abs(z_stat))))


def _cliffs_delta(x: np.ndarray, y: np.ndarray) -> float:
    x = _finite(x)
    y = _finite(y)
    if x.size == 0 or y.size == 0:
        return math.nan
    gt = 0
    lt = 0
    for xv in x:
        gt += int(np.sum(xv > y))
        lt += int(np.sum(xv < y))
    return float((gt - lt) / float(x.size * y.size))


def _bootstrap_ci(values: np.ndarray, *, n_boot: int = 4000, seed: int = 42) -> tuple[float, float]:
    values = _finite(values)
    if values.size < 2:
        return (math.nan, math.nan)
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(n_boot, values.size), replace=True)
    stats = np.nanmedian(samples, axis=1)
    return (float(np.nanpercentile(stats, 2.5)), float(np.nanpercentile(stats, 97.5)))


def _bootstrap_delta_ci(a: np.ndarray, b: np.ndarray, *, n_boot: int = 4000, seed: int = 42) -> tuple[float, float]:
    a = _finite(a)
    b = _finite(b)
    if a.size < 2 or b.size < 2:
        return (math.nan, math.nan)
    rng = np.random.default_rng(seed)
    a_samples = rng.choice(a, size=(n_boot, a.size), replace=True)
    b_samples = rng.choice(b, size=(n_boot, b.size), replace=True)
    deltas = np.nanmedian(b_samples, axis=1) - np.nanmedian(a_samples, axis=1)
    return (float(np.nanpercentile(deltas, 2.5)), float(np.nanpercentile(deltas, 97.5)))


def _bh_fdr(p_values: list[float]) -> list[float]:
    finite = [(idx, p) for idx, p in enumerate(p_values) if np.isfinite(p)]
    out = [math.nan] * len(p_values)
    if not finite:
        return out
    finite.sort(key=lambda item: item[1])
    n = len(finite)
    adjusted = [0.0] * n
    for rank, (_, p) in enumerate(finite, start=1):
        adjusted[rank - 1] = min(1.0, p * n / rank)
    for i in range(n - 2, -1, -1):
        adjusted[i] = min(adjusted[i], adjusted[i + 1])
    for (idx, _), q in zip(finite, adjusted):
        out[idx] = float(q)
    return out


def _csv_rows(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _population_size(cell_type: str, fallback: int) -> int:
    raw = os.environ.get("DN_SCA_POPULATION_SIZES_JSON", "").strip()
    if raw:
        try:
            payload = json.loads(raw)
            value = int(payload.get(cell_type, fallback)) if isinstance(payload, dict) else int(fallback)
            return value if value > 0 else int(fallback)
        except Exception:
            pass
    return int(KNOWN_POPULATION_SIZES.get(cell_type, fallback))


def _metric_values(rows: list[dict[str, str]], metric: str, cell_type: str, rate_policy: str) -> np.ndarray:
    values = _finite(_float_or_nan(r.get(metric, "nan")) for r in rows)
    if rate_policy != "population_with_silent_zero_fill" or metric not in ZERO_PAD_POPULATION_METRICS:
        return values
    n_total = _population_size(cell_type, len(values))
    if n_total <= 0:
        return np.array([], dtype=float)
    padded = np.zeros(n_total, dtype=float)
    n_copy = min(len(values), n_total)
    if n_copy > 0:
        padded[:n_copy] = values[:n_copy]
    return padded


def _run_level_rows(label: str, csv_paths: list[str], metrics: tuple[str, ...], rate_policy: str) -> list[dict[str, object]]:
    rows_out: list[dict[str, object]] = []
    for csv_path in csv_paths:
        raw_rows = _csv_rows(csv_path)
        grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
        for row in raw_rows:
            run_id = str(row.get("run_id") or Path(csv_path).stem)
            cell_type = str(row.get("cell_type", "")).strip()
            if not cell_type:
                continue
            grouped[(run_id, cell_type)].append(row)

        for (run_id, cell_type), group_rows in grouped.items():
            source_h5 = str(group_rows[0].get("source_h5") or "")
            file_label = str(group_rows[0].get("file") or Path(csv_path).stem)
            t0 = float(group_rows[0].get("analysis_start_ms", "nan"))
            t1 = float(group_rows[0].get("analysis_end_ms", "nan"))
            for metric in metrics:
                values = _metric_values(group_rows, metric, cell_type, rate_policy)
                med, p25, p75 = _median_iqr(values)
                rows_out.append(
                    {
                        "condition": label,
                        "run_id": run_id,
                        "source_csv": csv_path,
                        "source_h5": source_h5,
                        "file": file_label,
                        "cell_type": cell_type,
                        "metric": metric,
                        "rate_policy": rate_policy,
                        "analysis_start_ms": t0,
                        "analysis_end_ms": t1,
                        "run_value": med,
                        "run_p25": p25,
                        "run_p75": p75,
                        "n_neurons_effective": int(values.size),
                        "n_neurons_population": _population_size(cell_type, len(values)),
                    }
                )
    return rows_out


def _save_csv(path: str, rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    columns: list[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                columns.append(key)
                seen.add(key)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_condition(spec: str) -> tuple[str, list[str]]:
    if "=" not in spec:
        raise ValueError(f"Invalid --condition specification: {spec}")
    label, csvs = spec.split("=", 1)
    paths = [part.strip() for part in csvs.split(",") if part.strip()]
    if not label.strip() or not paths:
        raise ValueError(f"Invalid --condition specification: {spec}")
    return label.strip(), paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate per-neuron CSVs into run-level summary statistics.")
    parser.add_argument("--condition", action="append", required=True, help="Format: Label=csv1[,csv2,...]")
    parser.add_argument("--out", required=True, help="Output CSV path for the run-level summary table")
    parser.add_argument(
        "--rate-policy",
        default="population_with_silent_zero_fill",
        choices=("population_with_silent_zero_fill", "active_window_active_only"),
        help="How to aggregate per-neuron values inside each run",
    )
    parser.add_argument(
        "--metrics",
        default=",".join(DEFAULT_METRICS),
        help="Comma-separated metrics to aggregate",
    )
    args = parser.parse_args()

    conditions = [parse_condition(spec) for spec in args.condition]
    if len(conditions) != 2:
        raise ValueError("aggregate_run_level_stats.py currently expects exactly two --condition entries.")

    metrics = tuple(part.strip() for part in args.metrics.split(",") if part.strip())
    run_rows: list[dict[str, object]] = []
    for label, paths in conditions:
        run_rows.extend(_run_level_rows(label, paths, metrics, args.rate_policy))

    if not run_rows:
        raise RuntimeError("No run-level rows were generated from the provided CSV inputs.")

    summary_rows: list[dict[str, object]] = []
    label_a, label_b = conditions[0][0], conditions[1][0]
    slug_a, slug_b = _slug(label_a), _slug(label_b)
    grouped: dict[tuple[str, str], dict[str, list[dict[str, object]]]] = defaultdict(lambda: defaultdict(list))
    for row in run_rows:
        grouped[(str(row["cell_type"]), str(row["metric"]))][str(row["condition"])].append(row)

    for (cell_type, metric), by_condition in sorted(grouped.items()):
        rows_a = by_condition.get(label_a, [])
        rows_b = by_condition.get(label_b, [])
        xa = _finite(row["run_value"] for row in rows_a)
        xb = _finite(row["run_value"] for row in rows_b)
        med_a, p25_a, p75_a = _median_iqr(xa)
        med_b, p25_b, p75_b = _median_iqr(xb)
        ci_a_low, ci_a_high = _bootstrap_ci(xa, seed=41)
        ci_b_low, ci_b_high = _bootstrap_ci(xb, seed=43)
        delta_ci_low, delta_ci_high = _bootstrap_delta_ci(xa, xb, seed=47)
        p_run = _mann_whitney_u_pvalue(xa, xb)
        summary_rows.append(
            {
                "inference_level": "run",
                "rate_policy": args.rate_policy,
                "cell_type": cell_type,
                "metric": metric,
                "analysis_start_ms": rows_a[0]["analysis_start_ms"] if rows_a else rows_b[0]["analysis_start_ms"],
                "analysis_end_ms": rows_a[0]["analysis_end_ms"] if rows_a else rows_b[0]["analysis_end_ms"],
                f"{slug_a}_median": med_a,
                f"{slug_a}_p25": p25_a,
                f"{slug_a}_p75": p75_a,
                f"{slug_a}_run_ci_low": ci_a_low,
                f"{slug_a}_run_ci_high": ci_a_high,
                f"{slug_a}_n_runs": int(xa.size),
                f"{slug_b}_median": med_b,
                f"{slug_b}_p25": p25_b,
                f"{slug_b}_p75": p75_b,
                f"{slug_b}_run_ci_low": ci_b_low,
                f"{slug_b}_run_ci_high": ci_b_high,
                f"{slug_b}_n_runs": int(xb.size),
                f"delta_median_{slug_b}_minus_{slug_a}": (med_b - med_a) if np.isfinite(med_a) and np.isfinite(med_b) else math.nan,
                "delta_run_ci_low": delta_ci_low,
                "delta_run_ci_high": delta_ci_high,
                f"ratio_median_{slug_b}_over_{slug_a}": _safe_ratio(med_b, med_a),
                f"cliffs_delta_{slug_b}_vs_{slug_a}": _cliffs_delta(xb, xa),
                "p_mannwhitneyu_run_level": p_run,
            }
        )

    q_values = _bh_fdr([float(row["p_mannwhitneyu_run_level"]) for row in summary_rows])
    for row, q_value in zip(summary_rows, q_values):
        row["p_fdr_bh_run_level"] = q_value

    out_path = str(Path(args.out))
    per_run_path = str(Path(out_path).with_name(Path(out_path).stem + "_per_run.csv"))
    _save_csv(per_run_path, run_rows)
    _save_csv(out_path, summary_rows)
    print(f"[OK] Wrote run-level summary: {out_path}")
    print(f"[OK] Wrote per-run summaries: {per_run_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
