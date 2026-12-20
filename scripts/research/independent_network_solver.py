#!/usr/bin/env python3
"""Recompute the reduced spiking network independently from its *static* CSV graph.

The reference uses no native time stepping. The native circuit is loaded in a
temporary snapshot solely as the system under test and exporter of initial data.
All comparisons and limits are in research/full_network_rebuild_20261219/solver/.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp


ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "research/full_network_rebuild_20261219/solver"
SOURCE = Path("src/dn_sca_tus/full_network/backend")
BASELINE = "2bbb590105e6863b177d7f83bde57b9d3062388e"
DT = (0.1, 0.05, 0.025)
SEED = 20261219
STATE = ("V_mV", "g_ex_nS", "g_in_nS", "g_mf_slow_nS")
DOSE = ("native_arrived_peak_sum_nS", "delivered_peak_sum_nS", "delivered_alpha_area_nS_ms")
ZERO = (np.zeros(4), 0., np.zeros((4, 4)), np.zeros(4), np.zeros(4))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot(source, directory):
    """Pin Python wrapper, C source, parameters and scaffold to a single version."""
    revision = source if source == "WORKTREE" else subprocess.check_output(
        ["git", "rev-parse", "--verify", source + "^{commit}"], cwd=ROOT, text=True
    ).strip()
    hashes = {}
    for name in ("neural.py", "neural_kernel.c", "neural_parameters.json", "scaffold_edges.npz"):
        path = SOURCE / name
        data = (ROOT / path).read_bytes() if revision == "WORKTREE" else subprocess.check_output(
            ["git", "show", f"{revision}:{path.as_posix()}"], cwd=ROOT
        )
        (directory / name).write_bytes(data)
        hashes[name] = sha256(data).hexdigest()
    spec = importlib.util.spec_from_file_location("native_under_test", directory / "neural.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    params = json.loads((directory / "neural_parameters.json").read_text())
    return module.NeuralCircuit, params, revision, hashes


def isolated(circuit, params, dt, **kwargs):
    weights = {key: 0. for section in ("scaffold_paths", "new_paths") for key in params[section]}
    return circuit(seed=SEED, dt_ms=dt, exchange_ms=dt, overrides=weights, **kwargs)


def static_cells(net, folder):
    """Only scientific inputs cross the boundary between the two solvers."""
    net.export_graph(folder)
    with (folder / "cells.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def first_passage(p, start_mV):
    """Continuous deterministic LIF threshold event with constant bias."""
    tau = float(p["C_pF"]) / float(p["gL_nS"])
    steady = float(p["EL_mV"]) + float(p["bias_pA"]) / float(p["gL_nS"])
    threshold = float(p["threshold_mV"])
    if steady <= threshold:
        return math.inf
    return tau * math.log((steady - start_mV) / (steady - threshold))


def tonic(circuit, params, folder, raw):
    populations = ("PC_L", "Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
    rows = []
    for dt in DT:
        net = isolated(circuit, params, dt)
        try:
            initial = static_cells(net, folder)
            ids = [int(net.population_gids(pop)[0]) for pop in populations]
            volts = np.empty((round(120 / dt) + 1, len(ids)))
            volts[0] = [float(initial[i]["initial_V_mV"]) for i in ids]
            for sample in volts[1:]:
                net.advance(*ZERO)
                sample[:] = [net.state(i)["V_mV"] for i in ids]
            raw[f"A_{dt}_V_mV"] = volts
            times, gids = net.spikes()
            for gid, voltage in zip(ids, volts.T):
                p = initial[gid]
                reset = float(p["reset_mV"])
                refractory = float(p["refractory_ms"])
                t1 = first_passage(p, voltage[0])
                period = refractory + first_passage(p, reset)
                continuous = np.arange(t1, 120. + 1e-10, period)
                measured = times[gids == gid]
                row = dict(population=p["population"], gid=gid, dt_ms=dt, bias_pA=float(p["bias_pA"]),
                           initial_mV=voltage[0], continuous_times_ms=continuous.tolist(),
                           observed_times_ms=measured.tolist(), expected_isi_ms=period)
                if len(measured) < 2 or len(continuous) < 2:
                    row.update(passed=False, reason="insufficient_spikes_to_test_isi")
                else:
                    first_error = abs(measured[0] - t1)
                    isi_error = np.max(np.abs(np.diff(measured) - period))
                    matched = min(len(continuous), len(measured))
                    drift = np.max(np.abs(measured[:matched] - continuous[:matched]))
                    held = round(refractory / dt)
                    events = np.rint(measured / dt).astype(int)
                    clamp_error = max(np.max(np.abs(voltage[k:k + held + 1] - reset)) for k in events)
                    completed = [k for k in events if k + held + 1 < len(voltage)]
                    resumed = bool(completed) and all(voltage[k + held + 1] > reset for k in completed)
                    ok = (len(measured) == len(continuous) and first_error <= dt + 1e-10
                          and isi_error <= dt + 1e-10 and clamp_error <= 1e-10 and resumed)
                    row.update(passed=bool(ok), first_error_ms=first_error, max_isi_error_ms=isi_error,
                               max_drift_ms=drift, max_clamp_error_mV=clamp_error, resumed=resumed,
                               full_clamp_intervals=len(completed))
                rows.append(row)
        finally:
            net.close()
    return dict(passed=all(row["passed"] for row in rows), rows=rows)


PULSES = ((1., 0, 1.5), (2., 1, .8), (3., 2, 1.5), (4., 0, .5))


def alpha(elapsed_ms, tau_ms, peak_nS):
    z = np.maximum(0., np.asarray(elapsed_ms) / tau_ms)
    return peak_nS * z * np.exp(1. - z)


def continuous_synapses(p, times):
    """Piecewise DOP853 with analytical alpha inputs and no C state."""
    taus = [float(p[key]) for key in ("tau_ex_ms", "tau_in_ms", "tau_slow_ms")]
    cap, gl, el, bias = [float(p[key]) for key in ("C_pF", "gL_nS", "EL_mV", "bias_pA")]
    conductance = np.zeros((len(times), 3))
    for start, target, peak in PULSES:
        conductance[:, target] += alpha(times - start, taus[target], peak)

    def voltage_rhs(t, state):
        current = gl * (el - state) + bias
        for start, target, peak in PULSES:
            if t > start:
                z = (t - start) / taus[target]
                current += peak * z * math.exp(1. - z) * ((-80. if target == 1 else 0.) - state)
        return current / cap

    boundaries = [0.] + [p[0] for p in PULSES] + [times[-1]]
    voltage = np.full(len(times), np.nan)
    voltage[0] = float(p["initial_V_mV"])
    v0 = voltage[0]
    for start, stop in zip(boundaries, boundaries[1:]):
        sample = (times > start) & (times <= stop)
        solution = solve_ivp(voltage_rhs, (start, stop), [v0], method="DOP853", rtol=1e-12,
                             atol=1e-13, max_step=.1, t_eval=times[sample])
        if not solution.success or abs(solution.t[-1] - stop) > 1e-12:
            raise RuntimeError("continuous reference did not cover interval")
        voltage[sample] = solution.y[0]
        v0 = solution.y[0, -1]
    return np.column_stack((voltage, conductance))


def postsynaptic(circuit, params, folder, raw):
    rows = []
    for dt in DT:
        net = isolated(circuit, params, dt,
                       intrinsic_overrides={"Lat_E_L": {"init_mV": -65., "bias_pA": 0.}})
        try:
            gid = int(net.population_gids("Lat_E_L")[0])
            p = static_cells(net, folder)[gid]
            for t, receptor, weight in PULSES:
                net.inject_conductance("Lat_E_L", 0, round(t / dt), receptor, weight)
            times = np.arange(round(30 / dt) + 1) * dt
            reference = continuous_synapses(p, times)
            native = np.empty_like(reference)
            for j in range(len(times)):
                if j:
                    net.advance(*ZERO)
                state = net.state(gid)
                native[j] = [state[key] for key in STATE]
            raw[f"B_{dt}_native"] = native
            raw[f"B_{dt}_continuous"] = reference
            errors = np.max(np.abs(native - reference), axis=0)
            spikes = int(np.count_nonzero(net.spikes()[1] == gid))
            starts = []
            for conductance in native.T[1:]:
                positive = np.flatnonzero(conductance != 0.)
                starts.append(int(positive[0]) if positive.size else None)
            expected = [round(t / dt) + 1 for t in (1., 2., 3.)]
            ratio = errors[0] / rows[-1]["max_error"]["V_mV"] if rows else None
            ok = (spikes == 0 and starts == expected and np.max(errors[1:]) <= 1e-10
                  and errors[0] <= .1 and (ratio is None or ratio <= .65))
            rows.append(dict(passed=bool(ok), gid=gid, dt_ms=dt, spikes=spikes, first_nonzero_ticks=starts,
                             expected_first_nonzero_ticks=expected, max_error=dict(zip(STATE, errors)),
                             voltage_error_ratio=ratio))
        finally:
            net.close()
    return dict(passed=all(row["passed"] for row in rows), pulses_ms_port_nS=PULSES, rows=rows)


@dataclass
class Projection:
    index: int
    name: str
    port: int
    lag: int
    peak: float
    utilization: float
    recovery: float
    facilitation: float
    x0: float
    u0: float


def exported_connections(folder, dt):
    with (folder / "pathways.csv").open(newline="") as stream:
        paths = [Projection(int(p["path_id"]), p["name"], ("EX", "IN", "SLOW", "LATIN").index(p["receptor"]),
                            round(float(p["delay_ms"]) / dt), float(p["peak_nS"]), float(p["U"]),
                            float(p["tau_rec_ms"]), float(p["tau_fac_ms"]), float(p["initial_x"]),
                            float(p["initial_u"])) for p in csv.DictReader(stream)]
    groups = {}
    with gzip.open(folder / "edges.csv.gz", "rt", newline="") as stream:
        for edge in csv.DictReader(stream):
            key = (int(edge["source_gid"]), int(edge["path_id"]))
            route = paths[key[1]]
            if (abs(route.lag * dt - float(edge["delay_ms"])) > 1e-10
                    or ("EX", "IN", "SLOW", "LATIN")[route.port] != edge["receptor"]):
                raise ValueError("static edge and pathway mismatch")
            groups.setdefault(key, []).append(int(edge["target_gid"]))
    fanout = {}
    for (gid, pid), targets in groups.items():
        fanout.setdefault(gid, []).append((paths[pid], np.asarray(targets, dtype=int)))
    return paths, fanout


def release(route, time_ms, previous=None):
    """Store post-release available resources, different from the native state."""
    if route.recovery == 0:
        return route.peak, None
    if previous is None:
        available, used = route.x0, route.u0
    else:
        stamp, remaining, last_used = previous
        elapsed = time_ms - stamp
        available = 1. - (1. - remaining) * math.exp(-elapsed / route.recovery)
        carried = last_used * math.exp(-elapsed / route.facilitation) if route.facilitation > 0 else 0.
        used = carried + (1. - carried) * route.utilization
    amount = available * used
    return route.peak * amount, (time_ms, available - amount, used)


def escape_innovations(seed, gid):
    """SplitMix64 innovations, evaluated with unbounded Python integers."""
    mask = 2**64 - 1
    state = seed ^ ((gid + 1) * 0xD1B54A32D192ED03 & mask)
    while True:
        state = (state + 0x9E3779B97F4A7C15) & mask
        value = state
        for shift, factor in ((30, 0xBF58476D1CE4E5B9), (27, 0x94D049BB133111EB)):
            value = (value ^ (value >> shift)) * factor & mask
        value ^= value >> 31
        yield -math.log(((value >> 12) + .5) / 2**52)


def input_block(block, changing):
    if not changing:
        return "MP", ZERO
    phase = 2 * np.pi * (block / 200. + np.arange(4) / 4.)
    spindle = .5 + .45 * np.sin(phase[:, None] + np.arange(4)[None, :])
    load, shear = .5 + .4 * np.cos(phase), .5 * np.sin(phase)
    return ("MP", "MR", "M0", "MP")[block // 50], (phase, .85, spindle, load, shear)


def independent_inputs(block_input, params):
    phase, engagement, spindle, load, shear = block_input
    if not params["swing_burst"] or params["stance_fraction"] <= 0.:
        raise ValueError("reference is registered for the asymmetric burst waveform only")
    duty = params["stance_fraction"]
    fraction = ((phase + params["phase_offset_rad"]) / (2 * np.pi)) % 1.
    x = np.where(fraction < duty, 1. - 2. * fraction / duty, 1.)
    z = np.where(fraction < duty, 1., -1.)
    rhythm = engagement * np.maximum(0., np.column_stack((x, -x, -z, z)))
    skin = np.clip(np.clip(load, 0., 1.)[:, None] +
                   np.clip(shear, -1., 1.)[:, None] * np.array([.5, -.5]), 0., 1.)
    return rhythm.ravel(), np.clip(spindle, 0., 1.).ravel(), skin.ravel()


class IndependentNetwork:
    """NumPy solver driven by exported initial values and its own event queue."""

    def __init__(self, cells, paths, fanout, params, dt, seed):
        self.params, self.dt, self.paths, self.fanout = params, dt, paths, fanout
        n = self.n = len(cells)
        if [int(c["gid"]) for c in cells] != list(range(n)):
            raise ValueError("address ordering changed")
        self.pop = np.asarray([c["population"] for c in cells])
        self.groups = tuple(dict.fromkeys(self.pop.tolist()))
        self.ia, self.skin, self.vl = [self.pop == k for k in ("Ia", "Skin", "VL_R")]
        self.encoder = self.ia | self.skin
        self.io = np.flatnonzero(self.pop == "IO_L")
        self.motor = self.pop == "MN"
        self.driven = np.isin(self.pop, ("SpIN", "MN", "MF_L"))
        pools = []
        for c in cells:
            if not c["limb"]:
                pools.append(0)
                continue
            limb = ("LF", "RF", "LH", "RH").index(c["limb"])
            muscles = (("shear_plus", "shear_minus") if c["population"] == "Skin"
                       else ("protract", "retract", "flex", "extend"))
            pools.append(len(muscles) * limb + muscles.index(c["muscle"]))
        self.pool = np.asarray(pools)
        self.units = self.pool * 8 + np.asarray([int(c["local_id"]) % 8 for c in cells])

        def col(name, default=0.):
            return np.array([float(c[name] or default) for c in cells])

        self.v = col("initial_V_mV") + col("encoder_phase_initial_cycles")
        self.cap = col("C_pF", 1.)
        self.gl, self.el, self.th = col("gL_nS"), col("EL_mV"), col("threshold_mV")
        self.reset, self.bias = col("reset_mV"), col("bias_pA")
        self.gain = col("rhythm_gain_pA")
        self.enc_offset, self.enc_gain = col("baseline_encoder_Hz"), col("encoder_gain_Hz")
        self.refractory = np.rint(col("refractory_ms") / dt).astype(int)
        if not np.allclose(self.refractory * dt, col("refractory_ms"), atol=1e-10, rtol=0.):
            raise ValueError("non-grid refractory period in full-network experiment")
        self.release_at = np.zeros(n, dtype=int)
        self.tau = np.vstack([col(key, 1.) for key in ("tau_ex_ms", "tau_in_ms", "tau_slow_ms")])
        self.decay = np.exp(-dt / self.tau)
        self.mass = np.zeros_like(self.tau)
        self.age_moment = np.zeros_like(self.tau)
        self.g = np.zeros_like(self.tau)
        self.io_draws = [escape_innovations(seed, int(gid)) for gid in self.io]
        self.needed = np.array([next(seq) for seq in self.io_draws])
        self.hazard = np.zeros_like(self.needed)
        self.pending, self.plasticity = {}, {}
        self.activity = np.zeros((len(paths), 3), dtype=np.int64)
        self.rate = np.zeros(n)
        for outgoing in fanout.values():
            for route, targets in outgoing:
                if route.port == 3:
                    np.add.at(self.rate, targets, route.peak * params["rate_filter_initial_Hz"] / 1000.)
        self.smoothing = -math.expm1(-dt / params["slow_rate_tau_ms"])
        self.mode, self.frozen = "MP", None
        self.tick, self.events, self.dose_series = 0, [], []

    def emit(self, gid):
        self.events.append((self.tick, gid))
        for route, targets in self.fanout.get(gid, ()):
            key = (gid, route.index)
            peak, memory = release(route, self.tick * self.dt, self.plasticity.get(key))
            if memory is not None:
                self.plasticity[key] = memory
            self.activity[route.index, 0] += len(targets)
            if peak > 0.:
                self.activity[route.index, 1] += len(targets)
                self.pending.setdefault(self.tick + route.lag, []).append((route, targets, peak))

    def advance(self, mode, values):
        if mode == "M0" and self.mode != mode:
            self.frozen = self.rate.copy()
        self.mode = mode
        rhythm, spindle, skin = independent_inputs(values, self.params)
        signals = np.zeros(self.n)
        signals[self.ia] = spindle[self.pool[self.ia]]
        signals[self.skin] = skin[self.pool[self.skin]]
        phase_step = (self.enc_offset + self.enc_gain * signals) * self.dt / 1000.
        current = self.bias.copy()
        current[self.driven] += self.gain[self.driven] * rhythm[self.pool[self.driven]]
        motor_units = np.zeros(128, dtype=int)
        io = self.params["io_escape"]
        for _ in range(round(.5 / self.dt)):
            arrivals = np.zeros((4, self.n))
            for route, targets, weight in self.pending.pop(self.tick, ()):
                np.add.at(arrivals[route.port], targets, weight)
                self.activity[route.index, 2] += len(targets)
            self.rate += self.smoothing * (arrivals[3] / self.dt - self.rate)
            delivered = arrivals[3] if mode == "MP" else self.dt * (self.rate if mode == "MR" else self.frozen)
            self.dose_series.append((arrivals[3].sum(), delivered.sum()))
            arrivals[0] += delivered

            # Alpha(x) = e/tau times the exponentially weighted first age moment.
            self.mass += arrivals[:3]
            self.age_moment = self.decay * (self.age_moment + self.dt * self.mass)
            self.mass *= self.decay
            self.g = math.e * self.age_moment / self.tau
            active = (~self.encoder) & (self.tick >= self.release_at)
            membrane = (self.gl * self.el + current - 80. * self.g[1]
                        - (self.gl + self.g.sum(axis=0)) * self.v)
            self.v[active] += (self.dt * membrane / self.cap)[active]
            fired = active & (self.v >= self.th)
            hazard_step = io["lambda0_per_ms"] * self.dt * np.exp(
                (self.v[self.io] - self.th[self.io]) / io["tau_voltage_mV"]
            )
            self.hazard += hazard_step * active[self.io]
            escaped = self.hazard >= self.needed
            fired[self.io] = escaped
            for index in np.flatnonzero(escaped):
                self.hazard[index] = 0.
                self.needed[index] = next(self.io_draws[index])
            self.tick += 1
            self.v[fired] = self.reset[fired]
            self.release_at[fired] = self.tick + self.refractory[fired]
            self.v += phase_step
            encoded = self.encoder & (self.v >= 1.)
            self.v[encoded] -= 1.
            fired |= encoded
            for gid in np.flatnonzero(fired):
                self.emit(int(gid))
                if self.motor[gid]:
                    motor_units[self.units[gid]] += 1
        return motor_units.reshape(4, 4, 8)

    def terminal_dose(self):
        # Right-endpoint quadrature computed from individual impulse ages.
        # No additional time-stepped latent synapse is shared with the native code.
        impulses = np.asarray(self.dose_series)
        tau = np.unique(self.tau[0, self.vl]).item()
        ages = np.arange(1, len(impulses) + 1) * self.dt
        kernel_area = np.cumsum(alpha(ages, tau, 1.)) * self.dt
        area = np.dot(impulses[:, 1], kernel_area[::-1])
        return np.array([*impulses.sum(axis=0), area])


def event_mismatch(native, independent):
    for index in range(min(len(native), len(independent))):
        if not np.array_equal(native[index], independent[index]):
            break
    else:
        if len(native) == len(independent):
            return None
        index = min(len(native), len(independent))
    return dict(event_index=index, native=native[index].tolist() if index < len(native) else None,
                independent=independent[index].tolist() if index < len(independent) else None)


def full_case(net, params, folder, raw, dt, changing):
    """Compare using only the common graph and predeclared inputs."""
    cells = static_cells(net, folder)
    paths, fanout = exported_connections(folder, dt)
    other = IndependentNetwork(cells, paths, fanout, params, dt, SEED)
    prefix = f"C_{dt}_" + ("switch_" if changing else "zero_")
    native_units, native_motor, reference_units = [], [], []
    for block in range(200):
        mode, values = input_block(block, changing)
        reference_units.append(other.advance(mode, values))
        net.mode = mode
        native_motor.append(net.advance(*values))
        native_units.append(net.recent_motor_unit_counts)
    times, gids = net.spikes()
    ticks = np.rint(times / dt).astype(np.int64)
    native_events = np.column_stack((ticks, gids))
    events = np.asarray(other.events, dtype=np.int64).reshape(-1, 2)
    mismatch = event_mismatch(native_events, events)
    population_counts = np.array([np.count_nonzero(other.pop[events[:, 1]] == g) for g in other.groups])
    if tuple(net.population_names) != other.groups:
        raise ValueError("population order mismatch")
    native_end = np.zeros((len(cells), 4))
    for gid in range(len(cells)):
        state = net.state(gid)
        if other.encoder[gid]:
            native_end[gid, 0] = state["encoder_phase_cycles"]
        else:
            native_end[gid] = [state[k] for k in STATE]
    end = np.column_stack((other.v, other.g.T))
    error = np.abs(native_end - end)
    state_error = dict(zip(STATE, error[~other.encoder].max(axis=0)))
    state_error["encoder_phase_cycles"] = error[other.encoder, 0].max()
    native_dose, dose = net.terminal_dose(), other.terminal_dose()
    dose_error = {k: abs(native_dose[k] - expected) for k, expected in zip(DOSE, dose)}
    ref_units = np.asarray(reference_units)
    reference_motor = ref_units.sum(axis=-1)
    checks = dict(
        graph_size=len(cells) == 2576 and len(paths) == 50,
        ticks_on_grid=bool(np.allclose(times, ticks * dt, rtol=0., atol=1e-10)),
        ordered_events=mismatch is None,
        population_counts=np.array_equal(population_counts, net.population_counts),
        motor_per_block=np.array_equal(native_motor, reference_motor),
        units_per_block=np.array_equal(native_units, ref_units),
        all_end_states=all(float(v) <= 1e-8 for v in state_error.values()),
        terminal_dose=all(float(v) <= 1e-8 for v in dose_error.values()),
    )
    arrays = dict(native_events=native_events, ref_events=events, native_end=native_end, ref_end=end,
                  native_units=np.asarray(native_units), ref_units=ref_units,
                  native_motor=np.asarray(native_motor), ref_motor=reference_motor,
                  ref_arrived_delivered=np.asarray(other.dose_series), ref_path_activity=other.activity)
    raw.update({prefix + name: values for name, values in arrays.items()})
    return dict(
        passed=all(checks.values()), checks=checks, dt_ms=dt, changing=changing, duration_ms=100.,
        cells=len(cells), pathways=len(paths), edges=sum(len(t) for routes in fanout.values() for _, t in routes),
        export_sha256={f: digest(folder / f) for f in ("cells.csv", "pathways.csv", "edges.csv.gz")},
        ordered_event_count=dict(native=len(native_events), independent=len(events)),
        first_event_mismatch=mismatch, end_state_max_abs_error=state_error,
        counts_native=dict(zip(other.groups, net.population_counts.tolist())),
        counts_independent=dict(zip(other.groups, population_counts.tolist())),
        motor_count=int(np.sum(native_units)), motor_count_independent=int(np.sum(ref_units)),
        dose_native=native_dose, dose_independent=dict(zip(DOSE, dose)), dose_abs_error=dose_error,
        nonzero_pathways_arrived=int(np.count_nonzero(other.activity[:, 2])),
        no_positive_arrival=[r.name for r in paths if other.activity[r.index, 2] == 0],
        path_names=[r.name for r in paths],
    )


def full_network(circuit, params, folder, raw):
    rows = []
    for dt, changing in [(t, False) for t in DT] + [(DT[0], True)]:
        net = circuit(seed=SEED, dt_ms=dt, exchange_ms=.5)
        try:
            row = full_case(net, params, folder, raw, dt, changing)
            rows.append(row)
            print(f"C dt={dt} switching={changing} passed={row['passed']}", flush=True)
        finally:
            net.close()
    finest = rows[len(DT) - 1]
    for row in rows[:len(DT) - 1]:
        for name in ("counts_native", "dose_native"):
            row[name + "_minus_finest"] = {k: v - finest[name][k] for k, v in row[name].items()}
    return dict(passed=all(row["passed"] for row in rows), rows=rows)


def injection_contract(circuit, params):
    """Probe both exposed injection entry points against matched zero-weight controls."""
    cases = (
        ("wrong_slow", "PC_L", 0, 1, 2),
        ("wrong_latin", "Lat_E_L", 0, 1, 3),
        ("ia_ex", "Ia", 0, 1, 0),
        ("skin_in", "Skin", 0, 1, 1),
        ("fractional_tick", "Lat_E_L", 0, 1.5, 0),
        ("fractional_id", "PC_L", 0.5, 1, 0),
    )
    results = []
    for method in ("inject", "inject_conductance"):
        for name, pop, index, ahead, receptor in cases:
            net = isolated(circuit, params, 0.1)
            sham = isolated(circuit, params, 0.1)
            try:
                gid = int(net.population_gids(pop)[0])
                row = dict(case=name, method=method, population=pop, local_id=index,
                           ticks_ahead=ahead, receptor=receptor, weight_nS=1.)
                try:
                    getattr(net, method)(pop, index, ahead, receptor, 1.)
                except (TypeError, ValueError, IndexError) as error:
                    row.update(passed=True, rejected=str(error))
                else:
                    changes = []
                    for _ in range(4):
                        net.advance(*ZERO)
                        sham.advance(*ZERO)
                        reference = sham.state(gid)
                        changes.append({k: v - reference[k] for k, v in net.state(gid).items()})
                    row.update(passed=False, rejected=False, delta_from_sham_at_gid_0=changes,
                               affected_gid=int(gid), any_change=any(
                                   value != 0. for step in changes for value in step.values()
                               ))
                results.append(row)
            finally:
                net.close()
                sham.close()
    return results


def refractory_contract(circuit, params, folder):
    """Infer free integration time from the first step out of reset."""
    dt = .25
    try:
        net = isolated(circuit, params, dt)
    except ValueError as error:
        return dict(passed=True, dt_ms=dt, rejected=str(error))
    try:
        gid = int(net.population_gids("Lat_E_L")[0])
        p = static_cells(net, folder)[gid]
        reset, ref, el, gl, cap, bias = [float(p[key]) for key in (
            "reset_mV", "refractory_ms", "EL_mV", "gL_nS", "C_pF", "bias_pA"
        )]
        for _ in range(round(120 / dt)):
            net.advance(*ZERO)
            if net.state(gid)["V_mV"] == reset:
                break
        else:
            return dict(passed=False, dt_ms=dt, reason="no_reset")
        first = net.time_ms
        history = []
        for step in range(1, 9):
            net.advance(*ZERO)
            v = net.state(gid)["V_mV"]
            history.append(v)
            if v != reset:
                free_euler = (v - reset) * cap / (bias + gl * (el - reset))
                free_exact = -cap / gl * math.log1p(-(v - reset) / (el + bias / gl - reset))
                inferred = [step * dt - free_euler, step * dt - free_exact]
                return dict(passed=any(abs(t - ref) < 1e-9 for t in inferred), dt_ms=dt,
                            gid=gid, configured_ms=ref, inferred_euler_ms=inferred[0],
                            inferred_exponential_ms=inferred[1], reset_mV=reset,
                            first_spike_ms=first, voltages_after_spike_mV=history)
        return dict(passed=False, dt_ms=dt, reason="no_release")
    finally:
        net.close()


def contract(circuit, params, folder, raw):
    injections = injection_contract(circuit, params)
    refractory = refractory_contract(circuit, params, folder)
    return dict(passed=all(row["passed"] for row in injections) and refractory["passed"],
                injections=injections, refractory=refractory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=BASELINE, help="git revision or WORKTREE")
    parser.add_argument("--assays", default="ABCD")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    assays = {"A": tonic, "B": postsynaptic, "C": full_network, "D": contract}
    if not args.assays or any(k not in assays for k in args.assays) or len(set(args.assays)) != len(args.assays):
        parser.error("assays must be a unique subset of ABCD")
    output = args.output
    traces = output.with_suffix(".npz")
    if output.suffix != ".json" or output.exists() or traces.exists():
        parser.error("choose a fresh .json file to retain previous outcomes")
    output.parent.mkdir(exist_ok=True, parents=True)
    for line in (REGISTER / "preregistration.sha256").read_text().splitlines():
        checksum, name = line.split()
        if digest(REGISTER / name) != checksum:
            raise ValueError("preregistration changed")
    info = dict(schema="independent-network-solver/1", started_utc=datetime.now(timezone.utc).isoformat(),
                seed=SEED, evidence_label="engineering", biological_validation=False,
                animal_confirmatory=False, script_sha256=digest(Path(__file__)),
                preanalysis_sha256=digest(REGISTER / "preanalysis_zh.md"),
                environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                                 compiler=subprocess.check_output(["cc", "--version"], text=True).splitlines()[0]),
                assays={})
    raw = {}
    with tempfile.TemporaryDirectory(prefix="independent-network-") as tmp:
        folder = Path(tmp)
        circuit, params, revision, hashes = snapshot(args.source, folder)
        info.update(source=revision, backend_sha256=hashes)
        for key in args.assays:
            info["assays"][key] = assays[key](circuit, params, folder, raw)
            print(f"{key} passed={info['assays'][key]['passed']}", flush=True)
    info["all_requested_passed"] = all(a["passed"] for a in info["assays"].values())
    if raw:
        np.savez_compressed(traces, **raw)
        info["traces"] = dict(name=traces.name, sha256=digest(traces))
    info["finished_utc"] = datetime.now(timezone.utc).isoformat()
    with output.open("x", encoding="utf-8") as handle:
        json.dump(info, handle, allow_nan=False, ensure_ascii=False, indent=2)
        handle.write("\n")
    return int(not info["all_requested_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
