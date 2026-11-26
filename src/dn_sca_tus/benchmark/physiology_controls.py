"""Observed synaptic kernels and paired timing controls at zero ultrasound.

These protocols diagnose the configured implementation. They do not substitute
for condition-matched physiological targets or a full PC-DN-IO circuit.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np

from .metrics import spike_train_metrics
from .physiology import PhysiologyAssets, _cell, _connect, _result, _spike_source


RELAY_DELAY_MS = 0.1  # Physical delay stays fixed in time-step comparisons.
KERNEL_STATES = {i: f"syn_kernel{i}__X__syn{i}_spike" for i in (1, 2, 3, 4)}
SYNAPTIC_PATHWAYS = {
    "purkinje_to_dn_excitatory_glutamatergic": "dn_excitatory_glutamatergic",
    "purkinje_to_dn_inhibitory_nucleo_olivary": "dn_inhibitory_nucleo_olivary",
    "purkinje_to_dn_inhibitory_local": "dn_inhibitory_local",
    "mossy_fibers_to_dn_excitatory_glutamatergic": "dn_excitatory_glutamatergic",
    "mossy_fibers_to_dn_excitatory_glutamatergic_slow": "dn_excitatory_glutamatergic",
    "mossy_fibers_to_dn_inhibitory_nucleo_olivary": "dn_inhibitory_nucleo_olivary",
    "mossy_fibers_to_dn_inhibitory_local": "dn_inhibitory_local",
    "dn_inhibitory_local_to_excitatory": "dn_excitatory_glutamatergic",
    "dn_inhibitory_local_to_local": "dn_inhibitory_local",
    "dn_inhibitory_local_to_nucleo_olivary": "dn_inhibitory_nucleo_olivary",
    "dn_inhibitory_nucleo_olivary_to_io": "io",
}


def _grid_times(times, dt_ms):
    values = np.asarray(times, dtype=float)
    if values.ndim != 1 or not np.isfinite(values).all() or np.any(values <= 0) or np.any(np.diff(values) <= 0):
        raise ValueError("Input events must be finite, positive and strictly increasing")
    if not np.isfinite(dt_ms) or dt_ms <= 0 or not np.allclose(values / dt_ms, np.rint(values / dt_ms), atol=1e-8, rtol=0):
        raise ValueError("Input events must lie on the requested simulation grid")
    return values


def alpha_kernel(times_ms, arrival_ms, tau_ms):
    if not np.isfinite(tau_ms) or tau_ms <= 0:
        raise ValueError("Positive finite alpha-kernel time constant required")
    elapsed = np.maximum(np.asarray(times_ms, dtype=float) - float(arrival_ms), 0.)
    return np.e * elapsed / tau_ms * np.exp(-elapsed / tau_ms)


def measure_kernel_responses(times_ms, conductance_nS, arrivals_ms, *, tau_ms, assay_start_index=0):
    """Separate overlapping alpha responses with known physical arrival times.

    Coefficients describe actual recorded kernel states, not peaks of overlapping
    currents. They are measurements of this kernel model, not fitted biology.
    """
    times, values, arrivals = (np.asarray(x, dtype=float) for x in (times_ms, conductance_nS, arrivals_ms))
    if times.ndim != 1 or values.shape != times.shape or not len(times) or not np.isfinite(values).all():
        raise ValueError("Finite aligned kernel traces required")
    if not np.isfinite(times).all() or np.any(np.diff(times) <= 0) or arrivals.ndim != 1 or not len(arrivals) or not np.isfinite(arrivals).all() or np.any(np.diff(arrivals) <= 0):
        raise ValueError("Increasing sample and arrival times required")
    if arrivals[0] < times[0] or arrivals[-1] + 5 * tau_ms > times[-1]:
        raise ValueError("Record pre-input baseline and at least five kernel time constants after the last event")
    if not isinstance(assay_start_index, int) or not 0 <= assay_start_index < len(arrivals):
        raise ValueError("Assay must select at least one measured event")
    keep = times >= arrivals[0] - 1.
    design = np.column_stack([alpha_kernel(times[keep], event, tau_ms) for event in arrivals])
    amplitudes, _, rank, _ = np.linalg.lstsq(design, values[keep], rcond=None)
    if rank != len(arrivals):
        raise ValueError("Input kernels are not separately identifiable on this time grid")
    fitted = design @ amplitudes
    norm = float(np.linalg.norm(values[keep]))
    assay = amplitudes[assay_start_index:]
    first = float(assay[0])
    return {
        "all_event_amplitudes_nS": amplitudes.tolist(),
        "event_amplitudes_nS": assay.tolist(),
        "assay_start_index": assay_start_index,
        "first_event_amplitude_nS": first,
        "paired_pulse_ratio": float(assay[1] / first) if len(assay) == 2 and abs(first) > 1e-12 else None,
        "last_to_first_ratio": float(assay[-1] / first) if len(assay) > 1 and abs(first) > 1e-12 else None,
        "kernel_relative_residual": float(np.linalg.norm(fitted - values[keep]) / norm) if norm > 1e-12 else None,
        "minimum_kernel_nS": float(np.min(values)), "maximum_kernel_nS": float(np.max(values)),
        "kernel_area_nS_ms": float(np.trapz(values, times)),
        "tau_alpha_ms": float(tau_ms), "measurement_status": "available" if norm > 1e-12 else "no_evoked_response",
    }


def tsodyks2_event_amplitudes(events_ms, *, weight, U, u, x, tau_rec, tau_fac):
    """Independent event-law comparison to installed NEST tsodyks2_synapse.h.

    The first event uses configured x/u without a silent-period update. A change
    to U alone does not set initial u. This is an implementation reference only.
    """
    times = np.asarray(events_ms, dtype=float)
    output = []
    for i, event in enumerate(times):
        if i:
            interval = event - times[i - 1]
            x = 1. + (x - x * u - 1.) * np.exp(-interval / tau_rec)
            u = U + u * (1. - U) * (np.exp(-interval / tau_fac) if tau_fac > 0 else 0.)
        output.append(abs(weight) * x * u)
    return np.asarray(output)


def _runtime_context(nest, cell, synapses):
    return {
        "nest_version": nest.__version__, "dt_ms": nest.resolution,
        "seed": nest.rng_seed, "local_num_threads": nest.local_num_threads,
        "ultrasound_enabled": False,
        "cell_synaptic_parameters": {key: cell.get(key) for i in (1, 2, 3, 4) for key in (f"tau_syn{i}", f"E_rev{i}")},
        "effective_synapses": synapses, "relay_delay_ms": RELAY_DELAY_MS,
    }


def synaptic_protocol(assets, connection_name, pattern):
    simulation, _ = assets.load()
    cell_type = SYNAPTIC_PATHWAYS[connection_name]
    synapses = simulation["connection_models"][connection_name]["synapses"]
    constants = simulation["cell_models"][cell_type]["constants"]
    # NEST does not update x/u at the first event. A conditioning event is needed
    # before a long silent interval can produce a rested assay from x=0.
    rest = max(1000., 10. * max(float(s.get("tau_rec", 0.)) for s in synapses))
    tail = max(200., 8. * max(float(constants.get(f"tau_syn{s['receptor_type']}", 2.)) for s in synapses))
    start = 100. + rest
    if pattern == "single": events = [100., start]
    elif pattern == "paired_50ms": events = [100., start, start + 50.]
    elif pattern == "train_recovery": events = [100.] + (start + np.arange(20) * 20.).tolist() + [start + 19 * 20. + 1000.]
    elif pattern == "startup_single": events = [100.]
    else: raise ValueError(f"Unknown synaptic protocol: {pattern}")
    return {"events_ms": events, "duration_ms": events[-1] + tail + 10., "rest_ms": rest,
            "pattern": pattern, "train_pulses": 20 if pattern == "train_recovery" else None,
            "recovery_gap_ms": 1000. if pattern == "train_recovery" else None,
            "assay_start_index": 0 if pattern == "startup_single" else 1,
            "conditioning_event_ms": None if pattern == "startup_single" else 100.}


def synaptic_probe(connection_name, pattern, *, dt_ms=.1, seed=26101101, assets=None):
    assets = assets or PhysiologyAssets.normal_v2()
    protocol = synaptic_protocol(assets, connection_name, pattern)
    times = _grid_times(protocol["events_ms"], dt_ms)
    cell_type = SYNAPTIC_PATHWAYS[connection_name]
    nest, cell, spikes, meter, simulation, parameters = _cell(
        assets, cell_type, dt_ms=dt_ms, seed=seed, extra_recordables=tuple(KERNEL_STATES.values()))
    source = _spike_source(nest, times, RELAY_DELAY_MS)
    source_recorder = nest.Create("spike_recorder"); nest.Connect(source, source_recorder)
    applied = []
    for synapse in simulation["connection_models"][connection_name]["synapses"]:
        applied.append(_connect(nest, source, cell, synapse, parameters.get(f"w__{connection_name}", synapse["weight"])))
    connection_state = {key: np.atleast_1d(value).tolist() for key, value in nest.GetConnections(source=source, target=cell).get(
        ["weight", "U", "u", "x", "tau_rec", "tau_fac", "delay"]).items()}
    nest.Simulate(protocol["duration_ms"])
    result = _result(assets, cell, spikes, meter, connection_name=connection_name, cell_type=cell_type,
                     protocol=protocol, runtime=_runtime_context(nest, cell, applied))
    emitted = np.asarray(source_recorder.events["times"])
    if len(emitted) != len(times) or not np.allclose(emitted, times + RELAY_DELAY_MS, atol=1e-8, rtol=0):
        raise RuntimeError("Observed relay timing disagrees with the stimulus contract")
    result["traces"]["presynaptic_events_ms"] = emitted
    measured = {}
    for receptor in sorted({s["receptor_type"] for s in applied}):
        delays = {s["delay"] for s in applied if s["receptor_type"] == receptor}
        if len(delays) != 1:
            raise ValueError("Separate measurement required for unequal delays on one receptor")
        arrivals = emitted + next(iter(delays))
        measured[str(receptor)] = measure_kernel_responses(
            result["traces"]["times"], result["traces"][KERNEL_STATES[receptor]], arrivals,
            tau_ms=float(cell.get(f"tau_syn{receptor}")), assay_start_index=protocol["assay_start_index"])
        result["traces"][f"arrivals_receptor_{receptor}_ms"] = arrivals
        if pattern == "train_recovery":
            amplitudes = measured[str(receptor)]["event_amplitudes_nS"]
            measured[str(receptor)]["train_last_to_first_ratio"] = amplitudes[-2] / amplitudes[0] if abs(amplitudes[0]) > 1e-12 else None
            measured[str(receptor)]["recovery_to_first_ratio"] = amplitudes[-1] / amplitudes[0] if abs(amplitudes[0]) > 1e-12 else None
    if len(applied) == 1:
        expected = tsodyks2_event_amplitudes(emitted, **{key: values[0] for key, values in connection_state.items() if key != "delay"})
        item = measured[str(applied[0]["receptor_type"])]
        item["nest_event_law_expected_nS"] = expected.tolist()
        item["nest_event_law_max_error_nS"] = float(np.max(np.abs(np.asarray(item["all_event_amplitudes_nS"]) - expected)))
    result["runtime"]["synapse_initial_readback"] = connection_state
    current = result["traces"]["I_syn"]
    result["receptor_metrics"] = measured
    result["metrics"] = {"minimum_synaptic_current_pA": float(np.min(current)), "maximum_synaptic_current_pA": float(np.max(current))}
    result["boundary"] = "Actual configured kernel/STP response after stated silent interval; no voltage clamp or biological validation."
    return result


def controlled_pc_inputs(*, seed, condition, n_pc=20, duration_ms=8000., burn_in_ms=2000.,
                         epoch_ms=1000., pause_ms=50., grid_ms=.1):
    """Paired event counts; independently shifted controls preserve circular ISIs.

    Pause events are relocated outside all scoring windows. The no-pause and
    pause conditions have different ISI distributions, which are reported.
    """
    if condition not in {"no_pause", "shared_pause", "time_shuffled"}:
        raise ValueError("Unknown PC timing condition")
    if (duration_ms, burn_in_ms, epoch_ms, pause_ms, grid_ms) != (8000., 2000., 1000., 50., .1) or n_pc != 20:
        raise ValueError("This frozen diagnostic protocol uses 8 s, 20 PC, six 1 s epochs and 50 ms pauses")
    rng = np.random.default_rng(np.random.SeedSequence([seed, 101]))
    shuffle_rng = np.random.default_rng(np.random.SeedSequence([seed, 102]))
    centers = np.arange(burn_in_ms + 500., duration_ms, epoch_ms)
    trains = []
    for pc in range(n_pc):
        phase = 10. if pc < n_pc // 2 else int(rng.integers(1, 200)) * grid_ms
        chunks = [np.arange(phase, burn_in_ms, 20.)]
        for center in centers:
            base = np.arange(phase, epoch_ms, 20.)
            invalid = (base >= 500.) & (base < 550.)
            # Always make these draws so all conditions use the same base inputs.
            free = np.setdiff1d(np.arange(500, 2500), np.rint(base / grid_ms).astype(int))
            replacements = rng.choice(free, int(np.sum(invalid)), replace=False) * grid_ms
            paused = np.sort(np.concatenate([base[~invalid], replacements]))
            shift = int(shuffle_rng.integers(2000, 8001)) * grid_ms
            local = base if condition == "no_pause" else paused
            if condition == "time_shuffled": local = np.sort((np.rint(local / grid_ms).astype(int) + round(shift / grid_ms)) % 10000) * grid_ms
            chunks.append(local + center - 500.)
        train = np.round(np.concatenate(chunks), 8)
        if len(train) != 400 or np.any(np.diff(train) <= 0):
            raise ValueError("PC timing construction lost events or created collisions")
        trains.append(train)
    return trains, centers


def event_window_metrics(spikes_ms, centers_ms, *, latency_ms=0., pause_ms=50.):
    spikes = np.asarray(spikes_ms)
    rows = []
    for event in np.asarray(centers_ms) + latency_ms:
        intervals = {"baseline": (event - pause_ms, event), "during": (event, event + pause_ms),
                     "post": (event + pause_ms, event + 2 * pause_ms)}
        rates = {key: float(np.sum((spikes >= a) & (spikes < b)) / ((b - a) / 1000.)) for key, (a, b) in intervals.items()}
        rows.append({"arrival_reference_ms": float(event), **rates})
    if not rows: raise ValueError("Actual event references required")
    pooled = {key + "_rate_hz": float(np.mean([r[key] for r in rows])) for key in ("baseline", "during", "post")}
    pooled["during_minus_baseline_hz"] = pooled["during_rate_hz"] - pooled["baseline_rate_hz"]
    return pooled, rows


def pc_control_response(*, seed, condition, connection_off=False, common_mf=False, dt_ms=.1, assets=None):
    assets = assets or PhysiologyAssets.normal_v2()
    cell_type = "dn_excitatory_glutamatergic"
    nest, cell, spikes, meter, simulation, parameters = _cell(
        assets, cell_type, dt_ms=dt_ms, seed=seed, extra_recordables=tuple(KERNEL_STATES.values()))
    trains, centers = controlled_pc_inputs(seed=seed, condition=condition)
    pc_name = f"purkinje_to_{cell_type}"
    applied = []
    for train in trains:
        source = _spike_source(nest, _grid_times(train, dt_ms), RELAY_DELAY_MS)
        for spec in simulation["connection_models"][pc_name]["synapses"]:
            applied.append(_connect(nest, source, cell, spec, 0. if connection_off else parameters.get(f"w__{pc_name}", spec["weight"])))
    # Same deterministic excitatory events across all PC interventions. The
    # zero-weight condition keeps generator count and neuronal RNG setup fixed.
    mf_times = np.sort(np.concatenate([center + np.array([0., 10., 20., 30., 40.]) for center in centers]))
    for _ in range(5):
        source = _spike_source(nest, _grid_times(mf_times, dt_ms), RELAY_DELAY_MS)
        for name in ("mossy_fibers_to_dn_excitatory_glutamatergic", "mossy_fibers_to_dn_excitatory_glutamatergic_slow"):
            for spec in simulation["connection_models"][name]["synapses"]:
                applied.append(_connect(nest, source, cell, spec, parameters.get(f"w__{name}", spec["weight"]) if common_mf else 0.))
    nest.Simulate(8000.)
    result = _result(assets, cell, spikes, meter, cell_type=cell_type, runtime=_runtime_context(nest, cell, applied),
                     condition=condition, connection_off=connection_off, common_mf=common_mf)
    latency = float(simulation["connection_models"][pc_name]["synapses"][0]["delay"]) + RELAY_DELAY_MS
    metrics, event_rows = event_window_metrics(result["spikes_ms"], centers, latency_ms=latency)
    metrics["whole_observation_rate_hz"] = spike_train_metrics(result["spikes_ms"], start_ms=2000., stop_ms=8000.)["rate_hz"]
    result.update({"metrics": metrics, "event_windows": event_rows,
                   "input_event_counts": [len(t) for t in trains],
                   "input_isi_cv": [float(np.std(np.diff(t)) / np.mean(np.diff(t))) for t in trains],
                   "input_hash": hashlib.sha256(json.dumps([t.tolist() for t in trains]).encode()).hexdigest(),
                   "seed_streams": {"cell": seed, "PC_input": [seed, 101], "PC_shuffle": [seed, 102], "MF_input": "fixed_event_schedule"},
                   "boundary": "Single-DN synthetic input experiment; events within a seed are not independent animals or network replicates."})
    result["traces"].update({"pc_input_times_ms": np.concatenate(trains),
                             "pc_input_indices": np.repeat(np.arange(20), [len(t) for t in trains]),
                             "event_centers_ms": centers, "mf_events_ms": mf_times})
    return result
