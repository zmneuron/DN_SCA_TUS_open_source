"""Recording scope and observation windows, independent of observed spiking."""
from __future__ import annotations

import json
from pathlib import Path

import h5py
import numpy as np


def embedded_simulation(scaffold: Path) -> tuple[dict, dict[str, int]]:
    if not scaffold.is_file():
        return {}, {}
    with h5py.File(scaffold, "r") as handle:
        counts = {name: int(group.attrs["len"]) for name, group in handle.get("placement", {}).items()}
        for dataset in handle.get("files", {}).values():
            if json.loads(dataset.attrs.get("meta", "{}")).get("active_config"):
                payload = json.loads(dataset[()])
                return payload["simulations"]["nest_basal_activity"], counts
    return {}, counts


def recording_scope(handle, group, population: str, simulation: dict, counts: dict) -> tuple[np.ndarray, int, str]:
    """Prefer actual recorder connections; recover legacy counts only for full recording.

    A legacy count is usable for a population average, but does not invent the
    identities of silent neurons. Its restricted provenance is returned explicitly.
    """
    senders = np.asarray(group["senders"], dtype=np.int64)
    if "recorded_neuron_ids" in group.attrs:
        ids = np.asarray(group.attrs["recorded_neuron_ids"], dtype=np.int64)
        if len(np.unique(ids)) != len(ids) or not np.all(np.isin(senders, ids)):
            raise ValueError("Recorder GID membership is invalid")
        return ids, len(ids), "recorder_connections"
    complete = any(
        device.get("device") == "spike_recorder"
        and device.get("targetting", {}).get("strategy") == "cell_model"
        and device.get("targetting", {}).get("cell_models") == [population]
        for device in simulation.get("devices", {}).values()
    )
    count = counts.get(population)
    if not complete or count is None:
        raise ValueError("Full recording scope is unavailable; active senders are not a population denominator")
    active = np.unique(senders)
    if len(active) > count:
        raise ValueError("Observed sender count exceeds scaffold population")
    # Legacy full-population multimeters can recover the otherwise silent IDs.
    for name, other in handle.get("recorders", {}).items():
        if "multimeter" not in name or "senders" not in other:
            continue
        from .core import _population_label
        if _population_label(name) == population:
            ids = np.unique(np.asarray(other["senders"], dtype=np.int64))
            if len(ids) == count and np.all(np.isin(active, ids)):
                return ids, count, "legacy_full_recording_and_multimeter_ids"
    return active, count, "legacy_full_recording_count_only"


def observation_window(handle, worker: dict, simulation: dict) -> tuple[float, float]:
    if "analysis_window_ms" in worker:
        bounds = worker["analysis_window_ms"]
    elif worker.get("dn_tus_windows_ms"):
        bounds = worker["dn_tus_windows_ms"]["pre"]
    else:
        meta = handle.get("metadata")
        duration = meta.attrs.get("duration_ms") if meta is not None else None
        if duration is None:
            duration = simulation.get("duration")
        if duration is None:
            raise ValueError("Observation duration is unavailable")
        bounds = [worker.get("burn_in_ms", 0.0), duration]
    start, stop = map(float, bounds)
    if not np.isfinite([start, stop]).all() or not 0 <= start < stop:
        raise ValueError("Invalid observation window")
    meta = handle.get("metadata")
    duration = meta.attrs.get("duration_ms") if meta is not None else None
    if duration is not None and stop > float(duration):
        raise ValueError("Observation window exceeds recorded duration")
    return start, stop


def require_recorded_window(group, start: float, stop: float) -> None:
    if start < float(group.attrs.get("recording_start_ms", 0.0)) or stop > float(group.attrs.get("recording_stop_ms", float("inf"))):
        raise ValueError("Analysis window exceeds recorder coverage")
