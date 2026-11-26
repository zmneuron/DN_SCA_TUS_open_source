#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.research.run_full_network_timing_analysis import read_recorder


CONTRACT = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_contract.json"
RUN_MANIFEST = ROOT / "results/pc_dn_source_silencing_v1/source_silencing_run_manifest.json"
DEFAULT_OUTPUT = ROOT / "results/pc_dn_source_silencing_v1/analysis"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_contract() -> dict[str, Any]:
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if payload.get("status") != "frozen_before_intervention_execution":
        raise ValueError("source-silencing contract is not frozen")
    for relative_path, expected in payload["source_hashes"].items():
        if sha256(ROOT / relative_path) != expected:
            raise ValueError(f"frozen source hash mismatch: {relative_path}")
    return payload


def cell_metrics(times: np.ndarray, start: float, stop: float) -> dict[str, float]:
    selected = np.sort(times[(times >= start) & (times < stop)])
    duration_s = (stop - start) / 1000.0
    isi = np.diff(selected)
    if isi.size >= 2:
        denominator = isi[1:] + isi[:-1]
        valid = denominator > 0
        cv2 = float(np.mean(2.0 * np.abs(isi[1:][valid] - isi[:-1][valid]) / denominator[valid])) if np.any(valid) else float("nan")
    else:
        cv2 = float("nan")
    return {
        "rate_hz": float(selected.size / duration_s),
        "cv2": cv2,
        "burst_fraction": float(np.mean(isi < 10.0)) if isi.size else float("nan"),
        "pause_fraction": float(np.mean(isi > 100.0)) if isi.size else float("nan"),
    }


def aggregate_dn_metrics(trains: dict[int, np.ndarray], start: float, stop: float) -> dict[str, float]:
    rows = [cell_metrics(trains.get(gid, np.empty(0)), start, stop) for gid in range(573, 798)]
    return {
        metric: float(np.nanmedian([row[metric] for row in rows]))
        for metric in ("rate_hz", "cv2", "burst_fraction", "pause_fraction")
    }


def pc_pause_anchors(pc_trains: dict[int, np.ndarray], contract: dict[str, Any]) -> np.ndarray:
    cfg = contract["analysis"]["pc_pause_rebound"]
    duration = int(contract["execution"]["simulation_duration_ms"])
    bin_ms = int(cfg["pc_population_bin_ms"])
    edges = np.arange(0, duration + bin_ms, bin_ms)
    all_times = np.concatenate([pc_trains.get(gid, np.empty(0)) for gid in range(213, 573)])
    counts, _ = np.histogram(all_times, bins=edges)
    start, stop = (int(value) for value in cfg["valid_anchor_interval_ms"])
    valid_bins = np.arange(start // bin_ms, stop // bin_ms + 1)
    threshold = float(np.quantile(counts[valid_bins], 0.05))
    preceding_bins = 50 // bin_ms
    rolling_pre = np.convolve(counts, np.ones(preceding_bins, dtype=int), mode="full")[: len(counts)]
    pre_median = float(np.median(rolling_pre[valid_bins]))
    candidates = [
        index
        for index in valid_bins
        if counts[index] <= threshold and rolling_pre[index] >= pre_median
    ]
    refractory_bins = int(cfg["anchor_refractory_ms"]) // bin_ms
    selected: list[int] = []
    next_allowed = -1
    for candidate in candidates:
        if candidate >= next_allowed:
            selected.append(candidate)
            next_allowed = candidate + refractory_bins
    return np.asarray(selected, dtype=float) * bin_ms


def population_window_rate(trains: dict[int, np.ndarray], anchors: np.ndarray, window: tuple[float, float]) -> float:
    if not anchors.size:
        return float("nan")
    all_times = np.sort(np.concatenate([trains.get(gid, np.empty(0)) for gid in range(573, 798)]))
    counts = [
        np.searchsorted(all_times, anchor + window[1], side="left")
        - np.searchsorted(all_times, anchor + window[0], side="left")
        for anchor in anchors
    ]
    return float(np.mean(counts) / 225 / ((window[1] - window[0]) / 1000.0))


def pause_rebound_metrics(trains: dict[int, np.ndarray], anchors: np.ndarray, contract: dict[str, Any]) -> dict[str, float]:
    cfg = contract["analysis"]["pc_pause_rebound"]
    baseline_window = tuple(float(value) for value in cfg["dn_baseline_window_ms"])
    pause_window = tuple(float(value) for value in cfg["dn_pause_window_ms"])
    rebound_window = tuple(float(value) for value in cfg["dn_rebound_window_ms"])
    baseline = population_window_rate(trains, anchors, baseline_window)
    pause = population_window_rate(trains, anchors, pause_window)
    rebound = population_window_rate(trains, anchors, rebound_window)
    return {
        "pc_pause_anchor_count": int(anchors.size),
        "pc_pause_baseline_rate_hz": baseline,
        "pc_pause_rate_hz": pause,
        "pc_pause_rebound_rate_hz": rebound,
        "pc_pause_delta_hz": pause - baseline,
        "pc_pause_rebound_delta_hz": rebound - baseline,
    }


def bootstrap_ci(values: np.ndarray, replicates: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    samples = values[rng.integers(0, len(values), size=(replicates, len(values)))].mean(axis=1)
    return float(np.quantile(samples, 0.025)), float(np.quantile(samples, 0.975))


def analyze(output_dir: Path) -> dict[str, Any]:
    contract = load_contract()
    manifest = json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("status") != "completed_and_readback_verified":
        raise ValueError("source-silencing run readback is not verified")
    if manifest.get("contract_sha256") != sha256(CONTRACT):
        raise ValueError("run manifest does not reference current frozen contract")
    baseline_dir = ROOT / contract["paired_conditions"]["baseline"]["existing_run"]
    source_dir = Path(manifest["run_dir"])
    baseline_files = sorted((baseline_dir / "data/repeats").glob("*.h5"))
    source_files = sorted((source_dir / "data/repeats").glob("*.h5"))
    if len(baseline_files) != 10 or len(source_files) != 10:
        raise ValueError("paired repeat count mismatch")
    start, stop = (float(value) for value in contract["analysis"]["active_window_ms"])
    seed_rows: list[dict[str, Any]] = []
    metrics = ("rate_hz", "cv2", "burst_fraction", "pause_fraction")
    for run_index, (baseline_path, source_path) in enumerate(zip(baseline_files, source_files), start=1):
        baseline_dn = read_recorder(baseline_path, "dn_excitatory_glutamatergic_")
        source_dn = read_recorder(source_path, "dn_excitatory_glutamatergic_")
        baseline_pc = read_recorder(baseline_path, "Purkinje_")
        anchors = pc_pause_anchors(baseline_pc, contract)
        baseline_metrics = aggregate_dn_metrics(baseline_dn, start, stop)
        source_metrics = aggregate_dn_metrics(source_dn, start, stop)
        baseline_rebound = pause_rebound_metrics(baseline_dn, anchors, contract)
        source_rebound = pause_rebound_metrics(source_dn, anchors, contract)
        row: dict[str, Any] = {
            "run_index": run_index,
            "baseline_file": str(baseline_path),
            "source_silenced_file": str(source_path),
        }
        for metric in metrics:
            row[f"baseline_{metric}"] = baseline_metrics[metric]
            row[f"source_silenced_{metric}"] = source_metrics[metric]
            row[f"delta_{metric}"] = source_metrics[metric] - baseline_metrics[metric]
        for metric in baseline_rebound:
            row[f"baseline_{metric}"] = baseline_rebound[metric]
            row[f"source_silenced_{metric}"] = source_rebound[metric]
            if metric != "pc_pause_anchor_count":
                row[f"delta_{metric}"] = source_rebound[metric] - baseline_rebound[metric]
        seed_rows.append(row)
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "source_silencing_seed_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(seed_rows[0]))
        writer.writeheader()
        writer.writerows(seed_rows)
    delta_metrics = [f"delta_{metric}" for metric in metrics] + [
        "delta_pc_pause_rate_hz",
        "delta_pc_pause_rebound_rate_hz",
        "delta_pc_pause_delta_hz",
        "delta_pc_pause_rebound_delta_hz",
    ]
    bootstrap = contract["analysis"]["bootstrap"]
    summaries = {}
    for offset, metric in enumerate(delta_metrics):
        values = np.asarray([row[metric] for row in seed_rows], dtype=float)
        summaries[metric] = {
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "bootstrap_95_ci": list(bootstrap_ci(values, int(bootstrap["replicates"]), int(bootstrap["random_seed"]) + offset)),
            "positive_seed_count": int(np.sum(values > 0)),
            "negative_seed_count": int(np.sum(values < 0)),
        }
    primary = summaries["delta_rate_hz"]
    primary_pass = primary["bootstrap_95_ci"][0] > 0 and primary["positive_seed_count"] >= 7
    result = {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "passed_model_pc_dn_inhibitory_causal_rate_gate" if primary_pass else "failed_model_pc_dn_inhibitory_causal_rate_gate",
        "contract": str(CONTRACT.relative_to(ROOT)),
        "contract_sha256": sha256(CONTRACT),
        "run_manifest": str(RUN_MANIFEST.relative_to(ROOT)),
        "run_manifest_sha256": sha256(RUN_MANIFEST),
        "paired_seed_count": len(seed_rows),
        "primary_causal_gate": {
            "metric": "source_silenced minus baseline DN_E median cell rate_hz",
            **primary,
            "passed": primary_pass,
        },
        "secondary_metric_summaries": {key: value for key, value in summaries.items() if key != "delta_rate_hz"},
        "model_decision": {
            "frozen_model_pc_to_dn_e_inhibitory_rate_causality_demonstrated": primary_pass,
            "millisecond_signed_timing_identified": False,
            "experimental_pc_dn_causality_demonstrated": False,
            "direct_dn_ultrasound_demonstrated": False,
            "sensory_pathways_excluded": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False,
        },
    }
    (output_dir / "source_silencing_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = analyze(args.output_dir.resolve())
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["primary_causal_gate"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
