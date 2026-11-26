#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import yaml


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_contract.json"
CONFIG_PATH = ROOT / "models/mainline/normal_v2.yaml"
PARAMETER_PATH = ROOT / "models/mainline/normal_v2_parameters.json"
DEFAULT_OUTPUT_DIR = ROOT / "results/pc_dcn_timing_probe_v1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_contract(payload: dict[str, Any]) -> None:
    if payload.get("status") != "frozen_before_probe_execution":
        raise ValueError("timing probe contract is not frozen")
    for relative_path, expected_hash in payload["source_hashes"].items():
        path = ROOT / relative_path
        if sha256(path) != expected_hash:
            raise ValueError(f"frozen source hash mismatch: {relative_path}")


def install_model_module(nest) -> None:
    model_path = Path(
        os.environ.get("DNSCA_CEREBMODULE_PATH", ROOT / "assets/nest_module/cerebmodule.so")
    ).expanduser().resolve()
    try:
        nest.GetDefaults("eglif_cond_alpha_multisyn_ca")
    except Exception:
        nest.Install(str(model_path))


def normalized_constants(nest, model: str, constants: dict[str, Any]) -> dict[str, Any]:
    defaults = nest.GetDefaults(model)
    return {key: value for key, value in constants.items() if key in defaults}


def matched_pc_spike_trains(
    rng: np.random.Generator,
    *,
    condition: str,
    pc_count: int,
    rate_hz: float,
    duration_ms: float,
    burn_in_ms: float,
    synchrony_fraction: float,
    anchor_interval_ms: float,
) -> tuple[list[list[float]], np.ndarray]:
    event_count = int(round(rate_hz * duration_ms / 1000.0))
    synchronous_per_cell = int(round(event_count * synchrony_fraction))
    resolution_ms = 0.1
    anchors = np.arange(
        burn_in_ms + anchor_interval_ms,
        duration_ms - anchor_interval_ms,
        anchor_interval_ms,
    )
    anchors = np.round(anchors / resolution_ms) * resolution_ms
    grid = np.arange(resolution_ms, duration_ms - resolution_ms / 2.0, resolution_ms)
    trains: list[list[float]] = []
    for _ in range(pc_count):
        if condition == "matched_synchronous":
            selected_anchors = rng.choice(anchors, synchronous_per_cell, replace=False)
            available = np.setdiff1d(grid, selected_anchors, assume_unique=False)
            asynchronous = rng.choice(
                available,
                event_count - synchronous_per_cell,
                replace=False,
            )
            asynchronous = np.concatenate([asynchronous, selected_anchors])
        else:
            asynchronous = rng.choice(grid, event_count, replace=False)
        asynchronous = np.round(np.sort(asynchronous) / resolution_ms) * resolution_ms
        trains.append(asynchronous.tolist())
    return trains, anchors


def event_rate(times: np.ndarray, anchors: np.ndarray, start_ms: float, stop_ms: float) -> float:
    count = sum(
        np.searchsorted(times, anchor + stop_ms, side="left")
        - np.searchsorted(times, anchor + start_ms, side="left")
        for anchor in anchors
    )
    return float(count / (len(anchors) * (stop_ms - start_ms) / 1000.0))


def run_condition(
    *,
    seed: int,
    condition: str,
    probe: dict[str, Any],
    config: dict[str, Any],
    parameters: dict[str, Any],
) -> dict[str, Any]:
    import nest

    nest.ResetKernel()
    install_model_module(nest)
    nest.resolution = 0.1
    target = probe["target_cell_type"]
    cell_spec = config["simulations"]["nest_basal_activity"]["cell_models"][target]
    constants = normalized_constants(nest, cell_spec["model"], dict(cell_spec["constants"]))
    constants["I_e"] = float(parameters["params"][f"I_e__{target}"])
    cell = nest.Create(cell_spec["model"], params=constants)
    recorder = nest.Create("spike_recorder")
    nest.Connect(cell, recorder)

    rng = np.random.default_rng(seed)
    trains, anchors = matched_pc_spike_trains(
        rng,
        condition=condition,
        pc_count=int(probe["pc_input_count"]),
        rate_hz=float(probe["per_pc_rate_hz"]),
        duration_ms=float(probe["duration_ms"]),
        burn_in_ms=float(probe["burn_in_ms"]),
        synchrony_fraction=float(probe["synchrony_fraction"]),
        anchor_interval_ms=float(probe["anchor_interval_ms"]),
    )
    generators = nest.Create("spike_generator", len(trains))
    pc_relays = nest.Create("parrot_neuron", len(trains))
    for generator, spike_times in zip(generators, trains):
        generator.set({"spike_times": spike_times})
    nest.Connect(generators, pc_relays, conn_spec="one_to_one")
    source_synapse = config["simulations"]["nest_basal_activity"]["connection_models"][
        "purkinje_to_dn_excitatory_glutamatergic"
    ]["synapses"][0]
    synapse = {key: value for key, value in source_synapse.items() if key != "model"}
    synapse["synapse_model"] = source_synapse["model"]
    synapse["weight"] = float(parameters["params"]["w__purkinje_to_dn_excitatory_glutamatergic"])
    nest.Connect(pc_relays, cell, conn_spec="all_to_all", syn_spec=synapse)
    nest.Simulate(float(probe["duration_ms"]))
    times = np.asarray(recorder.events["times"], dtype=float)
    eligible = anchors[(anchors >= float(probe["burn_in_ms"])) & (anchors < float(probe["duration_ms"]) - 5.0)]
    baseline_window = tuple(map(float, probe["baseline_window_relative_ms"]))
    primary_window = tuple(map(float, probe["primary_response_window_relative_ms"]))
    full_window = tuple(map(float, probe["full_source_response_window_relative_ms"]))
    total_input_spikes = sum(len(train) for train in trains)
    active_duration_s = (float(probe["duration_ms"]) - float(probe["burn_in_ms"])) / 1000.0
    return {
        "seed": seed,
        "condition": condition,
        "total_input_spike_count": total_input_spikes,
        "anchor_count": len(eligible),
        "dn_e_total_spike_count": int(times.size),
        "dn_e_active_rate_hz": float(np.count_nonzero(times >= probe["burn_in_ms"]) / active_duration_s),
        "baseline_rate_hz": event_rate(times, eligible, *baseline_window),
        "primary_2_5ms_rate_hz": event_rate(times, eligible, *primary_window),
        "full_0_5ms_rate_hz": event_rate(times, eligible, *full_window),
        "pc_to_dn_e_weight": synapse["weight"],
        "pc_to_dn_e_delay_ms": float(synapse["delay"]),
    }


def bootstrap_median_ci(values: np.ndarray, seed: int, draws: int = 20_000) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, values.size, size=(draws, values.size))
    medians = np.median(values[indices], axis=1)
    low, high = np.quantile(medians, [0.025, 0.975])
    return float(low), float(high)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_probe(output_dir: Path) -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    verify_contract(contract)
    probe = contract["frozen_probe"]
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    parameters = json.loads(PARAMETER_PATH.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    condition_rows: list[dict[str, Any]] = []
    paired_rows: list[dict[str, Any]] = []
    for seed_offset in range(int(probe["paired_seed_count"])):
        seed = int(probe["seed_base"]) + seed_offset
        per_condition = {
            condition: run_condition(
                seed=seed,
                condition=condition,
                probe=probe,
                config=config,
                parameters=parameters,
            )
            for condition in probe["conditions"]
        }
        condition_rows.extend(per_condition.values())
        asynchronous = per_condition["matched_asynchronous"]
        synchronous = per_condition["matched_synchronous"]
        paired_rows.append(
            {
                "seed": seed,
                "input_spike_counts_equal": asynchronous["total_input_spike_count"]
                == synchronous["total_input_spike_count"],
                "sync_minus_async_primary_2_5ms_hz": synchronous["primary_2_5ms_rate_hz"]
                - asynchronous["primary_2_5ms_rate_hz"],
                "sync_minus_async_full_0_5ms_hz": synchronous["full_0_5ms_rate_hz"]
                - asynchronous["full_0_5ms_rate_hz"],
                "sync_minus_async_active_rate_hz": synchronous["dn_e_active_rate_hz"]
                - asynchronous["dn_e_active_rate_hz"],
            }
        )
    primary_deltas = np.asarray(
        [row["sync_minus_async_primary_2_5ms_hz"] for row in paired_rows], dtype=float
    )
    ci_low, ci_high = bootstrap_median_ci(primary_deltas, int(probe["seed_base"]) + 1000)
    config_synapse = config["simulations"]["nest_basal_activity"]["connection_models"][
        "purkinje_to_dn_excitatory_glutamatergic"
    ]["synapses"][0]
    weight = float(parameters["params"]["w__purkinje_to_dn_excitatory_glutamatergic"])
    delay = float(config_synapse["delay"])
    checks = {
        "source_hashes_match_frozen_contract": True,
        "static_pc_to_dn_e_weight_negative": weight < 0,
        "static_pc_to_dn_e_delay_at_most_5_ms": delay <= 5.0,
        "all_paired_input_spike_counts_equal": all(row["input_spike_counts_equal"] for row in paired_rows),
        "paired_median_sync_minus_async_response_hz_below_zero": float(np.median(primary_deltas)) < 0,
        "paired_bootstrap_95_ci_upper_below_zero": ci_high < 0,
        "minimum_negative_seed_fraction": float(np.mean(primary_deltas < 0))
        >= float(contract["gates"]["minimum_negative_seed_fraction"]),
    }
    status = "passed_frozen_normal_pc_dcn_timing_compatibility" if all(checks.values()) else "failed_frozen_normal_pc_dcn_timing_compatibility"
    condition_path = output_dir / "pc_dcn_timing_condition_metrics.csv"
    paired_path = output_dir / "pc_dcn_timing_paired_metrics.csv"
    write_csv(condition_path, condition_rows)
    write_csv(paired_path, paired_rows)
    result = {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": status,
        "model_id": contract["model_id"],
        "parameter_search_performed": False,
        "outcome_guided_retuning_performed": False,
        "direct_ultrasound_evidence_created": False,
        "disease_evidence_created": False,
        "formal_candidate_implication": False,
        "checks": checks,
        "summary": {
            "paired_seed_count": len(paired_rows),
            "negative_seed_count": int(np.count_nonzero(primary_deltas < 0)),
            "negative_seed_fraction": float(np.mean(primary_deltas < 0)),
            "median_sync_minus_async_primary_2_5ms_hz": float(np.median(primary_deltas)),
            "bootstrap_median_95_ci_hz": [ci_low, ci_high],
            "pc_to_dn_e_weight": weight,
            "pc_to_dn_e_delay_ms": delay,
        },
        "evidence_boundary": contract["evidence_boundary"],
        "contract": str(CONTRACT_PATH.relative_to(ROOT)),
        "contract_sha256": sha256(CONTRACT_PATH),
        "analysis_code_sha256": sha256(Path(__file__).resolve()),
        "artifacts": [str(condition_path), str(paired_path)],
    }
    result_path = output_dir / "pc_dcn_timing_probe_result.json"
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for path in (condition_path, paired_path, result_path):
        path.chmod(0o444)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def main() -> int:
    result = run_probe(parse_args().output_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
