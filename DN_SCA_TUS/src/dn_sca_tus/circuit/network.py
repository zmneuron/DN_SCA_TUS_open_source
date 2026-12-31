from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np

from ..acoustics import AcousticField
from ..cells import CellParameters, POPULATION_COUNTS, POPULATION_ORDER, PopulationState
from ..config import resolve_relative
from ..disease import validate_alpha
from ..synapses import SparseSynapseRuntime
from ..tus import ConductanceBackend, GateParameters
from .input_replay import InputReplay
from .topology import Topology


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
    mean_per_cell_tus_cat_charge_pa_ms: Mapping[str, float]
    mean_per_cell_tus_k_charge_pa_ms: Mapping[str, float]
    trace_times_ms: np.ndarray
    trace_population_spikes: Mapping[str, np.ndarray]
    trace_population_voltage: Mapping[str, np.ndarray]
    trace_population_tus_current: Mapping[str, np.ndarray]
    common_input_hash: str
    topology_manifest: Mapping[str, object]
    projection_event_counts: Mapping[str, int]
    projection_event_charge_ns_ms: Mapping[str, float]

    @property
    def total_tus_cat_charge_pa_ms(self) -> Mapping[str, float]:
        """Compatibility alias. Values are mean per-cell charge, not population total."""
        return self.mean_per_cell_tus_cat_charge_pa_ms

    @property
    def total_tus_k_charge_pa_ms(self) -> Mapping[str, float]:
        return self.mean_per_cell_tus_k_charge_pa_ms


class ReferenceNetwork:
    """Six-population sparse reference network behind one formal run interface."""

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
        record_traces: bool = True,
    ) -> None:
        if condition not in {"Healthy_sham", "Healthy_TUS", "SCA_sham", "SCA_TUS"}:
            raise ValueError(f"unknown condition {condition}")
        if dt_ms <= 0 or duration_ms <= 0:
            raise ValueError("dt_ms and duration_ms must be positive")
        if channel_mode not in {"both", "cat-only", "K-only", "off"}:
            raise ValueError("channel_mode must be both, cat-only, K-only, or off")
        self.healthy = healthy
        self.sca = sca
        self.tus_config = tus
        self.condition = condition
        self.seed = int(seed)
        self.dt_ms = float(dt_ms)
        self.duration_ms = float(duration_ms)
        self.steps = int(np.ceil(duration_ms / dt_ms - 1e-12))
        self.tus_enabled = bool(tus_enabled)
        self.tus_targets = tuple(tus_targets)
        self.channel_mode = channel_mode
        self.record_traces = bool(record_traces)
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
        topology_config = healthy["topology"]
        topology_path = resolve_relative(healthy["_path"], topology_config["source"])
        projection_defaults = healthy["synapses"]["projection_defaults"]
        projection_specs = []
        for spec in topology_config["projections"]:
            projection_id = str(spec["projection_id"])
            defaults_for_projection = dict(projection_defaults.get(projection_id, {}))
            defaults_for_projection.update({"projection_id": projection_id, "enabled": bool(spec.get("enabled", False))})
            projection_specs.append(defaults_for_projection)
        self.topology = Topology.from_hdf5(topology_path, projection_specs, populations=healthy["populations"])
        self.synapse_runtime = SparseSynapseRuntime(self.topology, stp_config=healthy["synapses"].get("stp", {}))
        self.replay = InputReplay(healthy, duration_ms=self.duration_ms, seed=self.seed)
        self.replay_currents = self.replay.currents_for_dt(self.dt_ms)
        acoustic = dict(tus["acoustic"])
        acoustic["spatial_mode"] = str(tus.get("spatial_mode", "homogeneous_pressure_proxy"))
        self.field = AcousticField(**{key: value for key, value in acoustic.items()})
        channels = tus["channels"]
        cat = self._gate_parameters(channels["MS-cat"])
        potassium = self._gate_parameters(channels["MS-K"])
        self.tus_backends = {name: ConductanceBackend(cat, potassium, count=self.populations[name].count) for name in self.tus_targets}

    @staticmethod
    def _gate_parameters(spec: Mapping[str, object]) -> GateParameters:
        return GateParameters(
            gbar_ns=float(spec["gbar_nS"]),
            e_rev_mv=float(spec["e_rev_mv"]),
            k_q=float(spec["k_q"]),
            hill_n=float(spec["hill_n"]),
            tau_on_ms=float(spec["tau_on_ms"]),
            tau_off_ms=float(spec["tau_off_ms"]),
            sigma_half_mN_m=None if spec.get("sigma_half_mN_m") is None else float(spec["sigma_half_mN_m"]),
            evidence_grade=str(spec.get("evidence_grade", "D")),
        )

    def _tus_currents(self, name: str, time_ms: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        population = self.populations[name]
        zeros = np.zeros(population.count, dtype=float)
        if not self.tus_enabled or name not in self.tus_targets or self.channel_mode == "off":
            return zeros, zeros, zeros, zeros, zeros
        gids = self.topology.gids(name)
        q = np.asarray([self.field.q_for_gid(int(gid), time_ms) for gid in gids], dtype=float)
        currents, x_cat, x_k = self.tus_backends[name].step_vector(q, population.voltage_mv, self.dt_ms, channel_mode=self.channel_mode)
        cat = np.asarray(currents.cat_pa, dtype=float)
        potassium = np.asarray(currents.potassium_pa, dtype=float)
        return cat + potassium, cat, potassium, x_cat, x_k

    def run(self) -> NetworkResult:
        spike_history = {name: np.zeros((self.steps, self.populations[name].count), dtype=bool) for name in POPULATION_ORDER}
        voltage_history = {name: np.zeros((self.steps, self.populations[name].count), dtype=float) for name in POPULATION_ORDER}
        tus_history = {name: np.zeros((self.steps, self.populations[name].count), dtype=float) for name in POPULATION_ORDER}
        voltage_sums = {name: 0.0 for name in POPULATION_ORDER}
        tus_current_sums = {name: 0.0 for name in POPULATION_ORDER}
        cat_charge = {name: 0.0 for name in POPULATION_ORDER}
        k_charge = {name: 0.0 for name in POPULATION_ORDER}
        previous_spikes = {name: np.zeros(self.populations[name].count, dtype=bool) for name in POPULATION_ORDER}
        zero_current = {name: np.zeros(self.populations[name].count, dtype=float) for name in POPULATION_ORDER}
        for step in range(self.steps):
            time_ms = step * self.dt_ms
            syn_currents, _ = self.synapse_runtime.step(
                time_ms=time_ms,
                dt_ms=self.dt_ms,
                spikes_by_population=previous_spikes,
                voltages_mv={name: self.populations[name].voltage_mv for name in POPULATION_ORDER},
                alpha=self.alpha,
            )
            new_spikes: dict[str, np.ndarray] = {}
            for name in POPULATION_ORDER:
                i_tus, i_cat, i_k, _, _ = self._tus_currents(name, time_ms)
                new_spikes[name] = self.populations[name].step(
                    self.dt_ms,
                    self.replay_currents.currents_pa[name][step],
                    syn_currents[name],
                    i_tus,
                )
                spike_history[name][step] = new_spikes[name]
                voltage_history[name][step] = self.populations[name].voltage_mv
                tus_history[name][step] = i_tus
                voltage_sums[name] += float(self.populations[name].voltage_mv.mean())
                tus_current_sums[name] += float(i_tus.mean())
                cat_charge[name] += float(i_cat.mean()) * self.dt_ms
                k_charge[name] += float(i_k.mean()) * self.dt_ms
            previous_spikes = new_spikes
        duration_s = self.duration_ms / 1000.0
        rates = {name: int(spike_history[name].sum()) / self.populations[name].count / duration_s for name in POPULATION_ORDER}
        means = {name: voltage_sums[name] / self.steps for name in POPULATION_ORDER}
        tus_means = {name: tus_current_sums[name] / self.steps for name in POPULATION_ORDER}
        return NetworkResult(
            condition=self.condition,
            seed=self.seed,
            dt_ms=self.dt_ms,
            duration_ms=self.duration_ms,
            spike_counts={name: int(spike_history[name].sum()) for name in POPULATION_ORDER},
            mean_rate_hz=rates,
            mean_voltage_mv=means,
            mean_tus_current_pa=tus_means,
            mean_per_cell_tus_cat_charge_pa_ms=cat_charge,
            mean_per_cell_tus_k_charge_pa_ms=k_charge,
            trace_times_ms=np.arange(self.steps, dtype=float) * self.dt_ms,
            trace_population_spikes=spike_history,
            trace_population_voltage=voltage_history,
            trace_population_tus_current=tus_history,
            common_input_hash=self.replay.common_input_hash,
            topology_manifest=self.topology.manifest(),
            projection_event_counts=self.synapse_runtime.projection_event_counts,
            projection_event_charge_ns_ms=self.synapse_runtime.projection_event_charge_ns_ms,
        )
