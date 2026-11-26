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

ROOT_HINT = Path(__file__).resolve().parents[2]
if str(ROOT_HINT) not in sys.path:
    sys.path.insert(0, str(ROOT_HINT))

from scripts.research.run_full_network_timing_analysis import (
    ROOT,
    load_contract as load_v14_contract,
    load_pc_dn_mapping,
    read_recorder,
)


CONTRACT = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_contract.json"
DEFAULT_OUTPUT = ROOT / "results/pc_dn_common_input_controls_v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_contract(path: Path = CONTRACT) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("status") != "frozen_before_control_execution":
        raise ValueError("common-input control contract is not frozen")
    return payload


def adjacency_matrix(mapping: dict[int, np.ndarray], dn_count: int, pc_count: int) -> np.ndarray:
    adjacency = np.zeros((dn_count, pc_count), dtype=np.uint8)
    for target, sources in mapping.items():
        adjacency[target, sources] = 1
    return adjacency


def binned_spikes(trains: dict[int, np.ndarray], gid_start: int, count: int, duration_ms: int) -> np.ndarray:
    occupancy = np.zeros((count, duration_ms), dtype=np.uint8)
    for local_index in range(count):
        times = trains.get(gid_start + local_index, np.empty(0, dtype=float))
        bins = np.floor(times).astype(int)
        bins = np.unique(bins[(bins >= 0) & (bins < duration_ms)])
        occupancy[local_index, bins] = 1
    return occupancy


def active_source_windows(occupancy: np.ndarray, window_bins: int) -> np.ndarray:
    padded = np.pad(occupancy, ((0, 0), (0, window_bins)), mode="constant")
    cumulative = np.pad(np.cumsum(padded, axis=1, dtype=np.uint16), ((0, 0), (1, 0)))
    duration = occupancy.shape[1]
    return (cumulative[:, window_bins : window_bins + duration] - cumulative[:, :duration]) > 0


def collapse_anchors(qualifying: np.ndarray, refractory_bins: int, start_bin: int, stop_bin: int) -> np.ndarray:
    candidates = np.flatnonzero(qualifying)
    candidates = candidates[(candidates >= start_bin) & (candidates <= stop_bin)]
    selected: list[int] = []
    next_allowed = -1
    for candidate in candidates:
        if candidate >= next_allowed:
            selected.append(int(candidate))
            next_allowed = int(candidate) + refractory_bins
    return np.asarray(selected, dtype=int)


def event_effect(
    ensemble_counts: np.ndarray,
    dn_occupancy: np.ndarray,
    *,
    threshold: int,
    refractory_bins: int,
    start_bin: int,
    stop_bin: int,
    response: tuple[int, int],
    baseline: tuple[int, int],
) -> tuple[float, int, int]:
    cumulative = np.pad(np.cumsum(dn_occupancy, axis=1, dtype=np.uint32), ((0, 0), (1, 0)))
    differences: list[np.ndarray] = []
    event_count = 0
    informative_targets = 0
    for target in range(ensemble_counts.shape[0]):
        anchors = collapse_anchors(
            ensemble_counts[target] >= threshold,
            refractory_bins,
            start_bin,
            stop_bin,
        )
        if anchors.size >= 3:
            informative_targets += 1
        if not anchors.size:
            continue
        response_counts = cumulative[target, anchors + response[1]] - cumulative[target, anchors + response[0]]
        baseline_counts = cumulative[target, anchors + baseline[1]] - cumulative[target, anchors + baseline[0]]
        response_rate = response_counts.astype(float) / ((response[1] - response[0]) / 1000.0)
        baseline_rate = baseline_counts.astype(float) / ((baseline[1] - baseline[0]) / 1000.0)
        differences.append(response_rate - baseline_rate)
        event_count += anchors.size
    if not differences:
        return float("nan"), 0, informative_targets
    return float(np.mean(np.concatenate(differences))), event_count, informative_targets


def independent_circular_shift(occupancy: np.ndarray, rng: np.random.Generator, minimum_shift: int) -> np.ndarray:
    duration = occupancy.shape[1]
    offsets = rng.integers(minimum_shift, duration - minimum_shift + 1, size=occupancy.shape[0])
    shifted = np.empty_like(occupancy)
    for row, offset in enumerate(offsets):
        shifted[row] = np.roll(occupancy[row], int(offset))
    return shifted


def bootstrap_ci(values: np.ndarray, replicates: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    sampled = values[rng.integers(0, len(values), size=(replicates, len(values)))].mean(axis=1)
    return float(np.quantile(sampled, 0.025)), float(np.quantile(sampled, 0.975))


def analyze(output_dir: Path, contract_path: Path = CONTRACT) -> dict[str, Any]:
    contract_path = contract_path.resolve()
    contract = load_contract(contract_path)
    v14_contract = load_v14_contract()
    scaffold = ROOT / contract["inputs"]["scaffold"]
    worker_config_path = contract["inputs"].get("worker_config")
    if worker_config_path:
        worker_config = json.loads((ROOT / worker_config_path).read_text(encoding="utf-8"))
        if float(worker_config["sim_duration"]) != float(contract["fixed_analysis"]["duration_ms"]):
            raise ValueError("contract duration does not match authoritative worker_config")
    repeat_paths = sorted(ROOT.glob(contract["inputs"]["repeat_glob"]))
    if len(repeat_paths) != int(contract["fixed_analysis"]["seed_count"]):
        raise ValueError(f"expected ten repeats, found {len(repeat_paths)}")
    mapping = load_pc_dn_mapping(scaffold, v14_contract)
    population = v14_contract["populations"]
    adjacency = adjacency_matrix(mapping, population["dn_e"]["count"], population["purkinje"]["count"])
    fixed = contract["fixed_analysis"]
    duration = int(fixed["duration_ms"])
    window_bins = int(fixed["event_window_ms"])
    response = tuple(int(value) for value in fixed["primary_response_window_ms"])
    baseline = tuple(int(value) for value in fixed["baseline_window_ms"])
    start_bin, stop_bin = (int(value) for value in fixed["valid_anchor_interval_ms"])
    threshold = int(fixed["minimum_connected_pc_count"])
    refractory = int(fixed["anchor_collapse_refractory_ms"])
    shift_cfg = contract["negative_controls"]["independent_pc_circular_shift"]
    topology_cfg = contract["negative_controls"]["pc_identity_permutation"]
    shift_rng = np.random.default_rng(int(shift_cfg["random_seed"]))
    topology_rng = np.random.default_rng(int(topology_cfg["random_seed"]))
    seed_rows: list[dict[str, Any]] = []
    null_rows: list[dict[str, Any]] = []
    for run_index, repeat_path in enumerate(repeat_paths, start=1):
        pc_trains = read_recorder(repeat_path, population["purkinje"]["recorder_prefix"])
        dn_trains = read_recorder(repeat_path, population["dn_e"]["recorder_prefix"])
        pc_occupancy = binned_spikes(pc_trains, population["purkinje"]["gid_start"], population["purkinje"]["count"], duration)
        dn_occupancy = binned_spikes(dn_trains, population["dn_e"]["gid_start"], population["dn_e"]["count"], duration)
        active = active_source_windows(pc_occupancy, window_bins)
        observed_counts = adjacency @ active.astype(np.uint8)
        observed, observed_events, observed_targets = event_effect(
            observed_counts,
            dn_occupancy,
            threshold=threshold,
            refractory_bins=refractory,
            start_bin=start_bin,
            stop_bin=stop_bin,
            response=response,
            baseline=baseline,
        )
        shift_effects = []
        for permutation in range(1, int(shift_cfg["permutations_per_seed"]) + 1):
            shifted = independent_circular_shift(pc_occupancy, shift_rng, int(shift_cfg["minimum_absolute_shift_ms"]))
            counts = adjacency @ active_source_windows(shifted, window_bins).astype(np.uint8)
            effect, events, informative = event_effect(counts, dn_occupancy, threshold=threshold, refractory_bins=refractory, start_bin=start_bin, stop_bin=stop_bin, response=response, baseline=baseline)
            shift_effects.append(effect)
            null_rows.append({"run_index": run_index, "control": "independent_pc_circular_shift", "permutation": permutation, "effect_hz": effect, "event_count": events, "informative_target_count": informative})
        topology_effects = []
        for permutation in range(1, int(topology_cfg["permutations_per_seed"]) + 1):
            permuted_active = active[topology_rng.permutation(active.shape[0])]
            counts = adjacency @ permuted_active.astype(np.uint8)
            effect, events, informative = event_effect(counts, dn_occupancy, threshold=threshold, refractory_bins=refractory, start_bin=start_bin, stop_bin=stop_bin, response=response, baseline=baseline)
            topology_effects.append(effect)
            null_rows.append({"run_index": run_index, "control": "pc_identity_permutation", "permutation": permutation, "effect_hz": effect, "event_count": events, "informative_target_count": informative})
        shift_median = float(np.median(shift_effects))
        topology_median = float(np.median(topology_effects))
        seed_rows.append({
            "run_index": run_index,
            "repeat_path": str(repeat_path),
            "observed_effect_hz": observed,
            "observed_event_count": observed_events,
            "observed_informative_target_count": observed_targets,
            "time_shift_null_median_hz": shift_median,
            "topology_null_median_hz": topology_median,
            "observed_minus_time_shift_hz": observed - shift_median,
            "observed_minus_topology_hz": observed - topology_median,
        })
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("seed_control_metrics.csv", seed_rows), ("null_permutation_metrics.csv", null_rows)):
        with (output_dir / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    observed = np.asarray([row["observed_effect_hz"] for row in seed_rows])
    shift_adjusted = np.asarray([row["observed_minus_time_shift_hz"] for row in seed_rows])
    topology_adjusted = np.asarray([row["observed_minus_topology_hz"] for row in seed_rows])
    bootstrap = contract["bootstrap"]
    seed = int(bootstrap["random_seed"])
    cis = {
        "observed_hz": bootstrap_ci(observed, int(bootstrap["replicates"]), seed),
        "observed_minus_time_shift_hz": bootstrap_ci(shift_adjusted, int(bootstrap["replicates"]), seed + 1),
        "observed_minus_topology_hz": bootstrap_ci(topology_adjusted, int(bootstrap["replicates"]), seed + 2),
    }
    negative_counts = {
        "observed": int(np.sum(observed < 0)),
        "observed_minus_time_shift": int(np.sum(shift_adjusted < 0)),
        "observed_minus_topology": int(np.sum(topology_adjusted < 0)),
    }
    gates = {
        "observed_signed_negative": cis["observed_hz"][1] < 0 and negative_counts["observed"] >= 7,
        "time_shift_specific_negative": cis["observed_minus_time_shift_hz"][1] < 0 and negative_counts["observed_minus_time_shift"] >= 7,
        "topology_specific_negative": cis["observed_minus_topology_hz"][1] < 0 and negative_counts["observed_minus_topology"] >= 7,
    }
    signed_pass = all(gates.values())
    if signed_pass:
        status = "passed_signed_normal_network_timing_specificity"
    elif not gates["time_shift_specific_negative"] or not gates["topology_specific_negative"]:
        status = "failed_common_input_or_topology_not_excluded"
    else:
        status = "failed_absolute_signed_inhibitory_response"
    result = {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": status,
        "contract": str(contract_path.relative_to(ROOT)),
        "contract_sha256": sha256(contract_path),
        "source_hashes": {
            value: sha256(ROOT / value)
            for key, value in contract["inputs"].items()
            if key != "repeat_glob" and (ROOT / value).is_file()
        },
        "seed_count": len(seed_rows),
        "permutations_per_control_per_seed": int(shift_cfg["permutations_per_seed"]),
        "seed_metrics": seed_rows,
        "bootstrap_95_ci_hz": {key: list(value) for key, value in cis.items()},
        "negative_seed_counts": negative_counts,
        "gates": gates,
        "model_decision": {
            "signed_normal_pc_dn_timing_specificity_demonstrated": signed_pass,
            "common_input_excluded": gates["time_shift_specific_negative"],
            "topology_specificity_demonstrated": gates["topology_specific_negative"],
            "direct_dn_ultrasound_demonstrated": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False,
        },
    }
    (output_dir / "common_input_control_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    args = parser.parse_args()
    result = analyze(args.output_dir.resolve(), args.contract)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "passed_signed_normal_network_timing_specificity" else 1


if __name__ == "__main__":
    raise SystemExit(main())
