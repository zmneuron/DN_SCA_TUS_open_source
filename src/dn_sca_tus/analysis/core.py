from __future__ import annotations

import csv
import json
from pathlib import Path

import h5py
import numpy as np

from ..benchmark.metrics import population_metrics, pause_transfer_metrics, spike_train_metrics
from ..benchmark.dn_tus_metrics import bootstrap_effect_ci, direction_consistency
from .recording import embedded_simulation, recording_scope, observation_window, require_recorded_window


def simulation_h5_files(run_dir: Path) -> list[Path]:
    data_dir = run_dir / "data"
    repeat_files = sorted((data_dir / "repeats").glob("*.h5"))
    if repeat_files:
        return repeat_files
    return sorted(path for path in data_dir.glob("*.h5") if path.name != "input_scaffold.hdf5")


def _spike_datasets(handle: h5py.File) -> list[tuple[str, h5py.Dataset]]:
    datasets: list[tuple[str, h5py.Dataset]] = []

    def visitor(name, obj):
        if isinstance(obj, h5py.Dataset) and obj.ndim in (1, 2):
            lower = name.lower()
            if "spike" in lower or lower.endswith("events/times"):
                datasets.append((name, obj))

    handle.visititems(visitor)
    return datasets


def _recorder_groups(handle: h5py.File) -> list[tuple[str, h5py.Group]]:
    groups = []
    if "recorders" not in handle:
        return groups
    for name, obj in handle["recorders"].items():
        if (
            isinstance(obj, h5py.Group)
            and "spike_recorder" in name.lower()
            and {"times", "senders"}.issubset(obj.keys())
        ):
            groups.append((name, obj))
    return groups


def _population_label(name: str) -> str:
    lowered = name.lower()
    for label in (
        "dn_excitatory_glutamatergic",
        "dn_inhibitory_nucleo_olivary",
        "dn_inhibitory_local",
        "purkinje_cell",
        "io",
        "mossy_fibers",
    ):
        if label in lowered:
            return label
    aliases = {
        "dn_excitatory": "dn_excitatory_glutamatergic",
        "dn_inhibitory": "dn_inhibitory_gabaergic",
        "purkinje": "purkinje_cell",
        "mossy": "mossy_fibers",
    }
    for alias, label in aliases.items():
        if alias in lowered:
            return label
    return "unknown"


def _write_rows(path: Path, rows: list[dict]) -> None:
    if not rows:
        rows = [{"status": "not_available"}]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def _dn_tus_metrics(run_dir: Path, h5_files: list[Path], metrics_dir: Path) -> dict | None:
    worker_config_path = run_dir / "worker_config.json"
    if not worker_config_path.is_file():
        return None
    worker_config = json.loads(worker_config_path.read_text(encoding="utf-8"))
    protocol_id = worker_config.get("dn_tus_protocol_id")
    windows = worker_config.get("dn_tus_windows_ms")
    if not protocol_id or not isinstance(windows, dict):
        return None
    simulation, counts = embedded_simulation(run_dir / "data/input_scaffold.hdf5")
    diagnostics = []
    window_rows: list[dict] = []
    effect_rows: list[dict] = []
    for path in h5_files:
        with h5py.File(path, "r") as handle:
            for population, group, neuron_ids, count, scope in _population_recordings(handle, simulation, counts, path, diagnostics):
                times = np.asarray(group["times"], dtype=float)
                senders = np.asarray(group["senders"])
                by_window: dict[str, dict] = {}
                for window_name in ("pre", "during", "post"):
                    start_ms, stop_ms = map(float, windows[window_name])
                    observation_window(handle, {"analysis_window_ms": [start_ms, stop_ms]}, simulation)
                    require_recorded_window(group, start_ms, stop_ms)
                    summary, _ = population_metrics(
                        times,
                        senders,
                        neuron_ids=neuron_ids,
                        start_ms=start_ms,
                        stop_ms=stop_ms,
                        total_neuron_count=count,
                    )
                    by_window[window_name] = summary
                    window_rows.append(
                        {
                            "file": path.name,
                            "population": population,
                            "window": window_name,
                            "recording_scope": scope,
                            "start_ms": start_ms,
                            "stop_ms": stop_ms,
                            **summary,
                        }
                    )
                pre_rate = float(by_window["pre"]["population_mean_rate_hz"])
                during_rate = float(by_window["during"]["population_mean_rate_hz"])
                post_rate = float(by_window["post"]["population_mean_rate_hz"])
                effect_rows.append(
                    {
                        "file": path.name,
                        "population": population,
                        "pre_rate_hz": pre_rate,
                        "during_rate_hz": during_rate,
                        "post_rate_hz": post_rate,
                        "during_delta_hz": during_rate - pre_rate,
                        "post_delta_hz": post_rate - pre_rate,
                        "during_fractional_change": (
                            (during_rate - pre_rate) / pre_rate if pre_rate > 0 else float("nan")
                        ),
                        "post_fractional_change": (
                            (post_rate - pre_rate) / pre_rate if pre_rate > 0 else float("nan")
                        ),
                    }
                )
    expected_direction = str(worker_config.get("dn_tus_expected_direction", ""))
    cross_seed_rows: list[dict] = []
    for population in sorted({row["population"] for row in effect_rows}):
        deltas = np.asarray(
            [row["during_delta_hz"] for row in effect_rows if row["population"] == population],
            dtype=float,
        )
        if expected_direction == "enhancement":
            direction_runs = int(np.sum(deltas > 0))
        elif expected_direction == "suppression":
            direction_runs = int(np.sum(deltas < 0))
        else:
            direction_runs = 0
        direction = (
            direction_consistency(deltas, expected_direction)
            if deltas.size and expected_direction in {"enhancement", "suppression"}
            else None
        )
        confidence = bootstrap_effect_ci(deltas, seed=26050800) if deltas.size else None
        cross_seed_rows.append(
            {
                "population": population,
                "run_count": int(deltas.size),
                "median_during_delta_hz": float(np.median(deltas)) if deltas.size else 0.0,
                "p05_during_delta_hz": float(np.quantile(deltas, 0.05)) if deltas.size else 0.0,
                "p95_during_delta_hz": float(np.quantile(deltas, 0.95)) if deltas.size else 0.0,
                "expected_direction": expected_direction,
                "direction_consistent_runs": direction_runs,
                "direction_consistency_fraction": (
                    direction["consistency_fraction"] if direction else 0.0
                ),
                "bootstrap_ci95_lower_hz": confidence["lower"] if confidence else 0.0,
                "bootstrap_ci95_upper_hz": confidence["upper"] if confidence else 0.0,
            }
        )
    _write_rows(metrics_dir / "dn_tus_analysis_diagnostics.csv", diagnostics)
    _write_rows(metrics_dir / "dn_tus_window_metrics.csv", window_rows)
    _write_rows(metrics_dir / "dn_tus_effects.csv", effect_rows)
    _write_rows(metrics_dir / "dn_tus_cross_seed_summary.csv", cross_seed_rows)
    manifest = {
        "schema_version": 1,
        "protocol_id": protocol_id,
        "diagnostics": diagnostics,
        "status": "incomplete" if diagnostics else "available",
        "expected_direction": expected_direction,
        "analyzed_run_count": len(h5_files),
        "silent_zero_fill": True,
        "files": [
            "dn_tus_window_metrics.csv",
            "dn_tus_effects.csv",
            "dn_tus_cross_seed_summary.csv",
        ],
    }
    (metrics_dir / "dn_tus_analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def _population_recordings(handle, simulation, counts, path, diagnostics):
    by_population = {}
    for name, group in _recorder_groups(handle):
        population = str(group.attrs.get("population", _population_label(name)))
        if population == "unknown":
            continue
        by_population.setdefault(population, []).append(group)
    for population, groups in by_population.items():
        try:
            resolved = [(group, *recording_scope(handle, group, population, simulation, counts)) for group in groups]
            first, ids, count, scope = resolved[0]
            for other, other_ids, other_count, _ in resolved[1:]:
                if not (count == other_count and np.array_equal(ids, other_ids)
                        and np.array_equal(first["times"], other["times"])
                        and np.array_equal(first["senders"], other["senders"])):
                    raise ValueError("Conflicting recorders for the same population require an explicit merge contract")
            yield population, first, ids, count, scope
        except ValueError as exc:
            diagnostics.append({"file": path.name, "population": population, "status": "unavailable", "reason": str(exc)})


def _extended_metrics(h5_files: list[Path], metrics_dir: Path, run_dir: Path | None = None) -> dict:
    run_dir = run_dir or metrics_dir.parent
    simulation, counts = embedded_simulation(run_dir / "data/input_scaffold.hdf5")
    worker_path = run_dir / "worker_config.json"
    worker = json.loads(worker_path.read_text()) if worker_path.is_file() else {}
    population_rows, intrinsic_rows, diagnostics = [], [], []
    duplicate_recorders_skipped = 0
    for path in h5_files:
        with h5py.File(path, "r") as handle:
            try:
                start, stop = observation_window(handle, worker, simulation)
            except ValueError as exc:
                diagnostics.append({"file": path.name, "status": "unavailable", "reason": str(exc)})
                continue
            records = list(_population_recordings(handle, simulation, counts, path, diagnostics))
            known_recorders = sum(_population_label(name) != "unknown" for name, _ in _recorder_groups(handle))
            duplicate_recorders_skipped += max(0, known_recorders - len(records))
            for population, group, ids, count, scope in records:
                require_recorded_window(group, start, stop)
                summary, per_cell = population_metrics(
                    np.asarray(group["times"], dtype=float), np.asarray(group["senders"]),
                    neuron_ids=ids, start_ms=start, stop_ms=stop, total_neuron_count=count,
                )
                common = {"file": path.name, "population": population,
                          "start_ms": start, "stop_ms": stop, "recording_scope": scope}
                population_rows.append({**common, **summary})
                intrinsic_rows.extend({**common, **row} for row in per_cell)
    cross_seed_rows = []
    for population in sorted({row["population"] for row in population_rows}):
        rates = np.asarray([row["population_mean_rate_hz"] for row in population_rows if row["population"] == population], dtype=float)
        cross_seed_rows.append({"population": population, "run_count": int(rates.size),
            "median_rate_hz": float(np.median(rates)), "p05_rate_hz": float(np.quantile(rates, 0.05)),
            "p95_rate_hz": float(np.quantile(rates, 0.95))})
    outputs = {
        "normal_population_metrics.csv": population_rows,
        "normal_intrinsic_metrics.csv": intrinsic_rows,
        "normal_rebound_metrics.csv": [],
        "normal_pc_pause_transfer.csv": [],
        "normal_synaptic_dynamics.csv": [],
        "normal_cross_seed_summary.csv": cross_seed_rows,
        "analysis_diagnostics.csv": diagnostics,
    }
    for filename, rows in outputs.items():
        _write_rows(metrics_dir / filename, rows)
    manifest = {
        "schema_version": 2, "files": list(outputs), "silent_zero_fill": True,
        "active_neuron_median": True, "analyzed_run_count": len(h5_files),
        "duplicate_recorders_skipped": duplicate_recorders_skipped,
        "status": "incomplete" if diagnostics else ("available" if population_rows else "no_population_recorders"),
        "diagnostics": diagnostics, "physiology_validation": "not_evaluated",
        "intrinsic_rows_kind": "network_spike_statistics_not_single_cell_protocol",
        "boundary": "Spontaneous spikes do not establish intrinsic, rebound, pause or synaptic physiology.",
    }
    (metrics_dir / "normal_benchmark_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def analyze_run(run_dir: Path, *, output_dir: Path | None = None) -> dict:
    run_dir = run_dir.expanduser().resolve()
    h5_files = simulation_h5_files(run_dir)
    if not h5_files:
        raise FileNotFoundError(f"No simulation H5 files under {run_dir / 'data'}")
    rows: list[dict] = []
    for path in h5_files:
        with h5py.File(path, "r") as handle:
            datasets = _spike_datasets(handle)
            rows.append(
                {
                    "file": path.relative_to(run_dir / "data").as_posix(),
                    "h5_size_bytes": path.stat().st_size,
                    "spike_dataset_count": len(datasets),
                    "spike_value_count": int(sum(np.asarray(dataset).size for _, dataset in datasets)),
                    "spike_dataset_paths": ";".join(name for name, _ in datasets),
                }
            )
    metrics_dir = Path(output_dir).resolve() if output_dir is not None else run_dir / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)
    with (metrics_dir / "h5_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)
    extended = _extended_metrics(h5_files, metrics_dir, run_dir)
    dn_tus = _dn_tus_metrics(run_dir, h5_files, metrics_dir)
    payload = {
        "run_dir": str(run_dir),
        "analysis_version": "recording_scope_v2",
        "files": rows,
        "extended_metrics": extended,
        "dn_tus_metrics": dn_tus,
        "interpretation": (
            "normal-state structural and population metrics; DN-TUS outputs are "
            "protocol-window effects and do not by themselves upgrade evidence level"
        ),
    }
    (metrics_dir / "analysis_summary.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload
