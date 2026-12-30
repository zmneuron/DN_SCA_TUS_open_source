from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np

from ..acoustics import AcousticField
from ..cells import CellParameters, POPULATION_COUNTS, POPULATION_ORDER, PopulationState
from ..disease import validate_alpha
from ..synapses import ExponentialConductance, SynapseParameters, outward_current_pa
from ..tus import ConductanceBackend, GateParameters


@dataclass(frozen=True)
class NetworkResult:
    condition: str
    seed: int
    dt_ms: float
    duration_ms: float
    spike_counts: Mapping[str, int]
    mean_rate_hz: Mapping[str, float]
    mean_voltage_mv: Mapping[str, float]
    mean_tus_current_pa: Mapping[str, float]
    total_tus_cat_charge_pa_ms: Mapping[str, float]
    total_tus_k_charge_pa_ms: Mapping[str, float]
    trace_times_ms: np.ndarray
    trace_population_spikes: Mapping[str, np.ndarray]


class InputReplay:
    """Generate one matched external current replay for all four conditions."""

    def __init__(self, healthy: Mapping[str, object], *, steps: int, dt_ms: float, seed: int) -> None:
        inputs = healthy["inputs"]
        rates = inputs["rates_hz"]
        means = inputs["current_mean_pa"]
        noise_sd = float(inputs.get("current_noise_sd_pa", 0.0))
        rng = np.random.default_rng(seed)
        self.currents: dict[str, np.ndarray] = {}
        event_amplitude = 80.0
        for name in POPULATION_ORDER:
            count = int(healthy["populations"][name])
            base = np.full((steps, count), float(means[name]), dtype=float)
            base += rng.normal(0.0, noise_sd, size=(steps, count))
            p_event = min(1.0, max(0.0, float(rates[name]) * dt_ms / 1000.0))
            events = rng.random((steps, count)) < p_event
            base += events * event_amplitude
            self.currents[name] = base


class ReferenceNetwork:
    """Six-population reference network behind a narrow simulation interface."""

    def __init__(
        self,
        healthy: Mapping[str, object],
        sca: Mapping[str, object],
        tus: Mapping[str, object],
        *,
        condition: str,
        seed: int,
        dt_ms: float,
        duration_ms: float,
        tus_enabled: bool,
        tus_targets: tuple[str, ...] = ("DN_E", "DN_I_local", "DN_I_NO"),
        channel_mode: str = "both",
    ) -> None:
        if condition not in {"Healthy_sham", "Healthy_TUS", "SCA_sham", "SCA_TUS"}:
            raise ValueError(f"unknown condition {condition}")
        if dt_ms <= 0 or duration_ms <= 0:
            raise ValueError("dt_ms and duration_ms must be positive")
        self.healthy = healthy
        self.sca = sca
        self.tus_config = tus
        self.condition = condition
        self.seed = int(seed)
        self.dt_ms = float(dt_ms)
        self.duration_ms = float(duration_ms)
        self.steps = int(round(duration_ms / dt_ms))
        self.tus_enabled = bool(tus_enabled)
        self.tus_targets = tuple(tus_targets)
        if channel_mode not in {"both", "cat-only", "K-only", "off"}:
            raise ValueError("channel_mode must be both, cat-only, K-only, or off")
        self.channel_mode = channel_mode
        self.alpha = 1.0 if condition.startswith("Healthy") else validate_alpha(float(sca["pc_inhibition_retention_alpha"]))
        self.populations: dict[str, PopulationState] = {}
        defaults = healthy["cell_defaults"]
        for name in POPULATION_ORDER:
            spec = dict(defaults)
            spec.update(healthy["cells"][name])
            params = CellParameters(population=name, **{key: float(value) for key, value in spec.items()})
            count = int(healthy["populations"][name])
            if count != POPULATION_COUNTS[name]:
                raise ValueError(f"population count mismatch for {name}")
            self.populations[name] = PopulationState.create(name, count, params)
        syn = healthy["synapses"]
        self.synapses = SynapseParameters(**{key: float(value) for key, value in syn.items()})
        self._g_pc_e = ExponentialConductance(self.populations["DN_E"].count, self.synapses.tau_inh_ms)
        self._g_pc_local = ExponentialConductance(self.populations["DN_I_local"].count, self.synapses.tau_inh_ms)
        self._g_pc_no = ExponentialConductance(self.populations["DN_I_NO"].count, self.synapses.tau_inh_ms)
        self._g_mf_e = ExponentialConductance(self.populations["DN_E"].count, self.synapses.tau_exc_ms)
        self._g_local_e = ExponentialConductance(self.populations["DN_E"].count, self.synapses.tau_inh_ms)
        self._g_e_io = ExponentialConductance(self.populations["IO"].count, self.synapses.tau_exc_ms)
        self._g_no_io = ExponentialConductance(self.populations["IO"].count, self.synapses.tau_inh_ms)
        acoustic = tus["acoustic"]
        self.field = AcousticField(**{key: float(value) for key, value in acoustic.items()})
        channels = tus["channels"]
        def gate_parameters(spec: Mapping[str, object]) -> GateParameters:
            return GateParameters(
                gbar_ns=float(spec["gbar_nS"]),
                e_rev_mv=float(spec["e_rev_mv"]),
                k_q=float(spec["k_q"]),
                hill_n=float(spec["hill_n"]),
                tau_on_ms=float(spec["tau_on_ms"]),
                tau_off_ms=float(spec["tau_off_ms"]),
            )
        cat = gate_parameters(channels["MS-cat"])
        potassium = gate_parameters(channels["MS-K"])
        self.tus_backends = {name: ConductanceBackend(cat, potassium) for name in self.tus_targets}
        self.replay = InputReplay(healthy, steps=self.steps, dt_ms=self.dt_ms, seed=self.seed)

    def _tus_currents(self, name: str, time_ms: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        population = self.populations[name]
        zero = np.zeros(population.count, dtype=float)
        if not self.tus_enabled or name not in self.tus_targets or self.channel_mode == "off":
            return zero, zero, zero
        q = self.field.q(time_ms)
        backend = self.tus_backends[name]
        x_cat = backend.cat.update(q, self.dt_ms)
        x_k = backend.potassium.update(q, self.dt_ms)
        v = population.voltage_mv
        cat = backend.cat.parameters.gbar_ns * x_cat * (v - backend.cat.parameters.e_rev_mv)
        k = backend.potassium.parameters.gbar_ns * x_k * (v - backend.potassium.parameters.e_rev_mv)
        if self.channel_mode == "cat-only":
            k[:] = 0.0
        elif self.channel_mode == "K-only":
            cat[:] = 0.0
        return cat + k, cat, k

    @staticmethod
    def _distributed_increment(target_count: int, source_spikes: int, weight_ns: float) -> np.ndarray:
        return np.full(target_count, float(source_spikes) * weight_ns / max(1, target_count), dtype=float)

    def run(self) -> NetworkResult:
        spike_history = {name: np.zeros(self.steps, dtype=int) for name in POPULATION_ORDER}
        voltage_sums = {name: 0.0 for name in POPULATION_ORDER}
        tus_current_sums = {name: 0.0 for name in POPULATION_ORDER}
        cat_charge = {name: 0.0 for name in POPULATION_ORDER}
        k_charge = {name: 0.0 for name in POPULATION_ORDER}
        previous_spikes = {name: np.zeros(self.populations[name].count, dtype=bool) for name in POPULATION_ORDER}
        for step in range(self.steps):
            t = step * self.dt_ms
            pc_spikes = int(previous_spikes["PC"].sum())
            mf_spikes = int(previous_spikes["MF"].sum())
            dne_spikes = int(previous_spikes["DN_E"].sum())
            dni_no_spikes = int(previous_spikes["DN_I_NO"].sum())
            dni_local_spikes = int(previous_spikes["DN_I_local"].sum())
            g_pc_e = self._g_pc_e.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["DN_E"].count, pc_spikes, self.synapses.pc_to_dn_weight_ns * self.alpha))
            g_pc_local = self._g_pc_local.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["DN_I_local"].count, pc_spikes, self.synapses.pc_to_dn_weight_ns * self.alpha))
            g_pc_no = self._g_pc_no.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["DN_I_NO"].count, pc_spikes, self.synapses.pc_to_dn_weight_ns * self.alpha))
            g_mf_e = self._g_mf_e.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["DN_E"].count, mf_spikes, self.synapses.mf_to_dn_e_weight_ns))
            g_local_e = self._g_local_e.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["DN_E"].count, dni_local_spikes, self.synapses.local_inhibition_weight_ns))
            g_e_io = self._g_e_io.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["IO"].count, dne_spikes, self.synapses.dn_e_to_io_weight_ns))
            g_no_io = self._g_no_io.decay_and_add(self.dt_ms, self._distributed_increment(self.populations["IO"].count, dni_no_spikes, self.synapses.dn_i_no_to_io_weight_ns))

            currents: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
            for name in POPULATION_ORDER:
                currents[name] = self._tus_currents(name, t)
            syn_currents = {
                "MF": np.zeros(self.populations["MF"].count),
                "PC": np.zeros(self.populations["PC"].count),
                "DN_E": outward_current_pa(g_pc_e, self.populations["DN_E"].voltage_mv, -75.0) + outward_current_pa(g_mf_e, self.populations["DN_E"].voltage_mv, 0.0) + outward_current_pa(g_local_e, self.populations["DN_E"].voltage_mv, -75.0),
                "DN_I_local": outward_current_pa(g_pc_local, self.populations["DN_I_local"].voltage_mv, -75.0),
                "DN_I_NO": outward_current_pa(g_pc_no, self.populations["DN_I_NO"].voltage_mv, -75.0),
                "IO": outward_current_pa(g_e_io, self.populations["IO"].voltage_mv, 0.0) + outward_current_pa(g_no_io, self.populations["IO"].voltage_mv, -75.0),
            }
            new_spikes: dict[str, np.ndarray] = {}
            for name in POPULATION_ORDER:
                i_tus, i_cat, i_k = currents[name]
                new_spikes[name] = self.populations[name].step(
                    self.dt_ms,
                    self.replay.currents[name][step],
                    syn_currents[name],
                    i_tus,
                )
                spike_history[name][step] = int(new_spikes[name].sum())
                voltage_sums[name] += float(self.populations[name].voltage_mv.mean())
                tus_current_sums[name] += float(i_tus.mean())
                cat_charge[name] += float(i_cat.mean()) * self.dt_ms
                k_charge[name] += float(i_k.mean()) * self.dt_ms
            previous_spikes = new_spikes
        rates = {name: spike_history[name].sum() / self.populations[name].count / (self.duration_ms / 1000.0) for name in POPULATION_ORDER}
        means = {name: voltage_sums[name] / self.steps for name in POPULATION_ORDER}
        tus_means = {name: tus_current_sums[name] / self.steps for name in POPULATION_ORDER}
        return NetworkResult(
            condition=self.condition,
            seed=self.seed,
            dt_ms=self.dt_ms,
            duration_ms=self.duration_ms,
            spike_counts={name: int(values.sum()) for name, values in spike_history.items()},
            mean_rate_hz=means if False else rates,
            mean_voltage_mv=means,
            mean_tus_current_pa=tus_means,
            total_tus_cat_charge_pa_ms=cat_charge,
            total_tus_k_charge_pa_ms=k_charge,
            trace_times_ms=np.arange(self.steps, dtype=float) * self.dt_ms,
            trace_population_spikes=spike_history,
        )
