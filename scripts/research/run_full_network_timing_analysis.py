#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_contract.json"
DEFAULT_OUTPUT = ROOT / "results/full_network_timing_v1"
DEFAULT_SCAFFOLD = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/runs/enhancement/all-off/20260728T162528Z-research-open_data_dn_tus_hypothesis_v1/data/input_scaffold.hdf5"
DEFAULT_REPEAT_GLOB = "results/open_data_dn_tus_hypothesis_v1/n10_paired/runs/enhancement/all-off/20260728T162528Z-research-open_data_dn_tus_hypothesis_v1/data/repeats/open_data_dn_tus_hypothesis_v1__run*.h5"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_contract(path: Path = CONTRACT) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("status") != "frozen_before_analysis":
        raise ValueError("full-network timing contract is not frozen")
    return payload


def load_pc_dn_mapping(scaffold: Path, contract: dict[str, Any]) -> dict[int, np.ndarray]:
    conn = contract["connectivity"]
    mapping: dict[int, list[int]] = {local: [] for local in range(contract["populations"]["dn_e"]["count"])}
    with h5py.File(scaffold, "r") as handle:
        group = handle[f"connectivity/{conn['tag']}/out"]
        for chunk_id in conn["source_chunk_ids"]:
            global_locs = np.asarray(group[chunk_id]["global_locs"][:, 0], dtype=int)
            local_locs = np.asarray(group[chunk_id]["local_locs"][:, 0], dtype=int)
            source_offset = 0 if chunk_id == "0" else conn["source_chunk_sizes"][chunk_id]
            if chunk_id != "0":
                source_offset = conn["source_chunk_sizes"]["0"]
            for dn_local, pc_local in zip(global_locs, local_locs):
                mapping[int(dn_local)].append(int(pc_local + source_offset))
    result = {key: np.asarray(sorted(value), dtype=int) for key, value in mapping.items()}
    expected = int(conn["expected_indegree"])
    if sum(len(value) for value in result.values()) != int(conn["expected_connection_count"]):
        raise ValueError("scaffold connection count does not match frozen contract")
    if any(len(value) != expected for value in result.values()):
        counts = sorted({len(value) for value in result.values()})
        raise ValueError(f"DN_E indegree mismatch: observed {counts}, expected {expected}")
    if len({pc for values in result.values() for pc in values}) != contract["populations"]["purkinje"]["count"]:
        raise ValueError("not all Purkinje cells are represented in the mapping")
    return result


def read_recorder(path: Path, prefix: str) -> dict[int, np.ndarray]:
    with h5py.File(path, "r") as handle:
        matches = [name for name in handle["recorders"] if name.startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f"expected one recorder with prefix {prefix!r}, found {matches}")
        group = handle[f"recorders/{matches[0]}"]
        times = np.asarray(group["times"], dtype=float)
        senders = np.asarray(group["senders"], dtype=int)
    result: dict[int, np.ndarray] = {}
    for sender in np.unique(senders):
        result[int(sender)] = np.sort(times[senders == sender])
    return result


def event_anchors(source_trains: list[np.ndarray], threshold: int, window_ms: float, resolution_ms: float) -> np.ndarray:
    if not source_trains:
        return np.empty(0, dtype=float)
    stop = max((float(times[-1]) for times in source_trains if times.size), default=0.0) - window_ms
    if stop <= 0:
        return np.empty(0, dtype=float)
    bin_count = int(np.floor(stop / resolution_ms)) + 1
    window_bins = int(round(window_ms / resolution_ms))
    occupancy = np.zeros((len(source_trains), bin_count + window_bins), dtype=np.uint8)
    for row, times in enumerate(source_trains):
        indices = np.floor(times / resolution_ms).astype(int)
        indices = np.unique(indices[(indices >= 0) & (indices < occupancy.shape[1])])
        occupancy[row, indices] = 1
    cumulative = np.pad(np.cumsum(occupancy, axis=1, dtype=np.uint16), ((0, 0), (1, 0)))
    active_sources = np.sum((cumulative[:, window_bins : window_bins + bin_count] - cumulative[:, :bin_count]) > 0, axis=0)
    qualifying = (np.flatnonzero(active_sources >= threshold) * resolution_ms).tolist()
    collapsed = []
    next_allowed = -np.inf
    for anchor in qualifying:
        if anchor >= next_allowed:
            collapsed.append(anchor)
            next_allowed = anchor + window_ms
    return np.asarray(collapsed, dtype=float)


def window_rate(times: np.ndarray, anchors: np.ndarray, start_ms: float, stop_ms: float) -> np.ndarray:
    width_s = (stop_ms - start_ms) / 1000.0
    if not len(anchors):
        return np.empty(0, dtype=float)
    counts = np.asarray([
        np.searchsorted(times, anchor + stop_ms, side="left") - np.searchsorted(times, anchor + start_ms, side="left")
        for anchor in anchors
    ], dtype=float)
    return counts / width_s


def bootstrap_ci(values: np.ndarray, replicates: int, seed: int) -> tuple[float, float]:
    if not values.size:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    samples = values[rng.integers(0, values.size, size=(replicates, values.size))].mean(axis=1)
    return (float(np.quantile(samples, 0.025)), float(np.quantile(samples, 0.975)))


def analyze_seed(path: Path, mapping: dict[int, np.ndarray], contract: dict[str, Any], run_index: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    population = contract["populations"]
    pc = read_recorder(path, population["purkinje"]["recorder_prefix"])
    dn = read_recorder(path, population["dn_e"]["recorder_prefix"])
    pc_trains = [pc.get(population["purkinje"]["gid_start"] + i, np.empty(0)) for i in range(population["purkinje"]["count"])]
    resolution = float(contract["analysis"]["time_resolution_ms"])
    event_window = float(contract["analysis"]["event_window_ms"])
    threshold = int(contract["analysis"]["minimum_connected_pc_count"])
    primary = contract["analysis"]["primary_response_window_ms"]
    baseline = contract["analysis"]["baseline_window_ms"]
    target_rows: list[dict[str, Any]] = []
    differences: list[float] = []
    event_count = 0
    informative_targets = 0
    mapping_complete = True
    for dn_local, connected_pc_locals in mapping.items():
        target_gid = population["dn_e"]["gid_start"] + dn_local
        source_trains = [pc_trains[index] for index in connected_pc_locals]
        if any(index >= len(pc_trains) for index in connected_pc_locals) or target_gid not in dn:
            mapping_complete = False
            continue
        anchors = event_anchors(source_trains, threshold, event_window, resolution)
        if len(anchors) >= int(contract["analysis"]["minimum_event_count_per_dn"]):
            informative_targets += 1
        response = window_rate(dn[target_gid], anchors, float(primary[0]), float(primary[1]))
        pre = window_rate(dn[target_gid], anchors, float(baseline[0]), float(baseline[1]))
        if len(response):
            differences.extend((response - pre).tolist())
            event_count += len(response)
        target_rows.append({"run_index": run_index, "dn_local": dn_local, "dn_gid": target_gid, "connected_pc_count": len(connected_pc_locals), "event_count": int(len(anchors)), "response_rate_hz": float(np.mean(response)) if len(response) else None, "baseline_rate_hz": float(np.mean(pre)) if len(pre) else None, "difference_hz": float(np.mean(response - pre)) if len(response) else None})
    seed_effect = float(np.mean(differences)) if differences else float("nan")
    seed_row = {"run_index": run_index, "path": str(path), "mapping_complete": mapping_complete, "event_count": event_count, "informative_target_count": informative_targets, "target_count": len(mapping), "informative_target_fraction": informative_targets / len(mapping), "seed_effect_hz": seed_effect}
    return seed_row, target_rows


def run_analysis(scaffold: Path, repeats: list[Path], contract: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    mapping = load_pc_dn_mapping(scaffold, contract)
    seed_rows: list[dict[str, Any]] = []
    target_rows: list[dict[str, Any]] = []
    for index, path in enumerate(sorted(repeats), start=1):
        seed_row, rows = analyze_seed(path, mapping, contract, index)
        seed_rows.append(seed_row)
        target_rows.extend(rows)
    effects = np.asarray([row["seed_effect_hz"] for row in seed_rows if np.isfinite(row["seed_effect_hz"])], dtype=float)
    analysis_cfg = contract["analysis"]
    ci = bootstrap_ci(effects, int(analysis_cfg["bootstrap"]["replicates"]), int(analysis_cfg["bootstrap"]["seed"]))
    event_gate = all(row["event_count"] >= int(analysis_cfg["minimum_event_count_for_gate"]) and row["informative_target_fraction"] >= 0.8 for row in seed_rows)
    mapping_gate = all(row["mapping_complete"] for row in seed_rows) and len(seed_rows) == 10
    sign = np.sign(np.nanmedian(effects)) if effects.size else 0.0
    same_sign = int(np.sum(np.sign(effects) == sign)) if sign else 0
    dynamic_gate = bool(event_gate and mapping_gate and ci[0] > 0 and ci[1] > 0 and same_sign >= 7 or event_gate and mapping_gate and ci[0] < 0 and ci[1] < 0 and same_sign >= 7)
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "seed_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(seed_rows[0]))
        writer.writeheader()
        writer.writerows(seed_rows)
    with (output_dir / "target_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(target_rows[0]))
        writer.writeheader()
        writer.writerows(target_rows)
    result = {"status": "passed_normal_network_timing_gate" if dynamic_gate else "failed_or_uninformative_normal_network_timing", "contract": str(CONTRACT.relative_to(ROOT)), "contract_sha256": sha256(CONTRACT), "scaffold": str(scaffold), "scaffold_sha256": sha256(scaffold), "repeat_count": len(seed_rows), "mapping": {"connection_count": int(sum(len(v) for v in mapping.values())), "dn_e_count": len(mapping), "indegree": sorted({len(v) for v in mapping.values()})}, "seed_metrics": seed_rows, "bootstrap_ci_hz": list(ci), "median_seed_effect_hz": float(np.nanmedian(effects)) if effects.size else None, "same_sign_seed_count": same_sign, "gates": {"mapping_complete": mapping_gate, "event_informative": event_gate, "dynamic_timing": dynamic_gate}, "decision": {"normal_pc_to_dn_e_timing_constraint": dynamic_gate, "direct_dn_ultrasound_demonstrated": False, "sensory_pathway_excluded": False, "state_dependent_tus_allowed": False, "formal_candidate_promotion_allowed": False, "parameter_retuning_allowed": False}}
    (output_dir / "full_network_timing_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run frozen full-network PC-to-DN_E timing analysis")
    parser.add_argument("--scaffold", type=Path, default=DEFAULT_SCAFFOLD)
    parser.add_argument("--repeat-glob", default=DEFAULT_REPEAT_GLOB)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    contract = load_contract()
    repeats = sorted(ROOT.glob(args.repeat_glob)) if not Path(args.repeat_glob).is_absolute() else sorted(Path().glob(args.repeat_glob))
    if len(repeats) != 10:
        raise SystemExit(f"expected exactly 10 frozen repeats, found {len(repeats)}")
    result = run_analysis(args.scaffold.resolve(), repeats, contract, args.output_dir.resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "passed_normal_network_timing_gate" else 1


if __name__ == "__main__":
    raise SystemExit(main())
