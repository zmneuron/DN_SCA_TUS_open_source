from __future__ import annotations

from dataclasses import dataclass, replace
import heapq
from typing import Mapping

import numpy as np

from ..cells import POPULATION_ORDER
from ..circuit.topology import Edge, Topology
from .model import TsodyksShortTermPlasticity, outward_current_pa


@dataclass(frozen=True)
class PendingSynapticEvent:
    time_ms: float
    order: int
    edge: Edge


class SparseSynapseRuntime:
    """Event-driven sparse conductance runtime for the formal reference path."""

    def __init__(self, topology: Topology, *, stp_config: Mapping[str, Mapping[str, float]] | None = None) -> None:
        self.topology = topology
        self._pending: list[tuple[float, int, Edge]] = []
        self._order = 0
        self._stp: dict[str, TsodyksShortTermPlasticity] = {}
        self._conductance: dict[tuple[str, str], np.ndarray] = {}
        self._tau: dict[tuple[str, str], float] = {}
        self._reversal: dict[tuple[str, str], float] = {}
        self._projection_event_counts: dict[str, int] = {key: 0 for key in self._projection_ids()}
        self._projection_event_charge_ns_ms: dict[str, float] = {key: 0.0 for key in self._projection_ids()}
        stp_config = stp_config or {}
        for edge in topology.edges:
            if not edge.enabled:
                continue
            cfg = stp_config.get(edge.projection_id, {})
            self._stp[edge.edge_id] = TsodyksShortTermPlasticity(
                utilization=float(cfg.get("U", 0.2)),
                recovery_tau_ms=float(cfg.get("tau_rec_ms", 800.0)),
                facilitation_tau_ms=float(cfg.get("tau_facil_ms", 0.0)),
            )
            key = (edge.target_population, edge.receptor)
            if key not in self._conductance:
                self._conductance[key] = np.zeros(int(topology.populations[edge.target_population]), dtype=float)
                self._tau[key] = edge.tau_ms
                self._reversal[key] = edge.reversal_mv
            elif not np.isclose(self._tau[key], edge.tau_ms):
                raise ValueError(f"mixed tau for receptor bucket {key}; use a distinct receptor name")

    def _projection_ids(self) -> tuple[str, ...]:
        return tuple(sorted({edge.projection_id for edge in self.topology.edges if edge.enabled}))

    @property
    def conductances(self) -> Mapping[tuple[str, str], np.ndarray]:
        return {key: value.copy() for key, value in self._conductance.items()}

    @property
    def projection_event_counts(self) -> Mapping[str, int]:
        return dict(self._projection_event_counts)

    @property
    def projection_event_charge_ns_ms(self) -> Mapping[str, float]:
        return dict(self._projection_event_charge_ns_ms)

    def reset(self) -> None:
        self._pending.clear()
        self._order = 0
        for state in self._stp.values():
            state.reset()
        for values in self._conductance.values():
            values[:] = 0.0
        for key in self._projection_event_counts:
            self._projection_event_counts[key] = 0
            self._projection_event_charge_ns_ms[key] = 0.0

    def step(
        self,
        *,
        time_ms: float,
        dt_ms: float,
        spikes_by_population: Mapping[str, np.ndarray],
        voltages_mv: Mapping[str, np.ndarray],
        alpha: float = 1.0,
    ) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        if dt_ms <= 0.0:
            raise ValueError("dt_ms must be positive")
        for key, values in self._conductance.items():
            values *= np.exp(-dt_ms / self._tau[key])
        self._schedule_spikes(time_ms, spikes_by_population, alpha)
        self._deliver_events(time_ms)
        currents = {name: np.zeros(int(self.topology.populations[name]), dtype=float) for name in POPULATION_ORDER}
        conductance_total = {name: np.zeros(int(self.topology.populations[name]), dtype=float) for name in POPULATION_ORDER}
        for (population, receptor), conductance in self._conductance.items():
            conductance_total[population] += conductance
            currents[population] += outward_current_pa(conductance, voltages_mv[population], self._reversal[(population, receptor)])
        return currents, conductance_total

    def _schedule_spikes(self, time_ms: float, spikes_by_population: Mapping[str, np.ndarray], alpha: float) -> None:
        for population, spikes in spikes_by_population.items():
            if population not in POPULATION_ORDER:
                raise ValueError(f"unknown spike population {population}")
            if spikes.shape != (int(self.topology.populations[population]),):
                raise ValueError(f"spike vector shape mismatch for {population}")
            source_offset = self.topology.population_offset(population)
            for local_gid in np.flatnonzero(spikes):
                source_gid = source_offset + int(local_gid)
                for edge in self.topology.outgoing(source_gid):
                    scheduled_edge = replace(edge, weight_ns=edge.weight_ns * float(alpha)) if edge.projection_id.startswith("pc_") else edge
                    self._order += 1
                    heapq.heappush(self._pending, (float(time_ms) + scheduled_edge.delay_ms, self._order, scheduled_edge))

    def _deliver_events(self, time_ms: float) -> None:
        while self._pending and self._pending[0][0] <= float(time_ms) + 1e-12:
            event_time, _, edge = heapq.heappop(self._pending)
            state = self._stp[edge.edge_id]
            release_fraction = state.release(event_time)
            amplitude_ns = edge.weight_ns * release_fraction
            self._conductance[(edge.target_population, edge.receptor)][edge.target_gid - self.topology.population_offset(edge.target_population)] += amplitude_ns
            self._projection_event_counts[edge.projection_id] += 1
            self._projection_event_charge_ns_ms[edge.projection_id] += amplitude_ns * edge.tau_ms
