"""Sparse topology loading and runtime edge identity for the v0.2 reference path."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np

from ..cells import POPULATION_COUNTS, POPULATION_ORDER

try:
    import h5py
except ImportError:  # pragma: no cover - reported as a blocked topology gate at runtime
    h5py = None


H5_PROJECTIONS = {
    "pc_dn_e": ("purkinje_to_dn_excitatory_glutamatergic", "PC", "DN_E"),
    "pc_dn_i_local": ("purkinje_to_dn_inhibitory_local", "PC", "DN_I_local"),
    "pc_dn_i_no": ("purkinje_to_dn_inhibitory_nucleo_olivary", "PC", "DN_I_NO"),
    "mf_dn_e": ("mossy_fibers_to_dn_excitatory_glutamatergic", "MF", "DN_E"),
    "dn_i_no_io": ("dn_inhibitory_nucleo_olivary_to_io", "DN_I_NO", "IO"),
    "dn_e_io": ("dn_rim_excitatory_to_excitatory", "DN_E", "IO"),
    "io_dn_e": ("io_to_dn_excitatory_glutamatergic", "IO", "DN_E"),
    "io_pc": ("io_to_purkinje", "IO", "PC"),
}
PLACEMENT_NAMES = {
    "MF": "mossy_fibers",
    "PC": "purkinje_cell",
    "DN_E": "dn_excitatory_glutamatergic",
    "DN_I_local": "dn_inhibitory_local",
    "DN_I_NO": "dn_inhibitory_nucleo_olivary",
    "IO": "io",
}


@dataclass(frozen=True)
class Edge:
    edge_id: str
    projection_id: str
    source_population: str
    target_population: str
    source_gid: int
    target_gid: int
    weight_ns: float
    delay_ms: float
    receptor: str
    tau_ms: float
    reversal_mv: float
    enabled: bool = True


@dataclass
class Topology:
    populations: Mapping[str, int]
    edges: tuple[Edge, ...]
    positions_um: Mapping[int, tuple[float, float, float]]
    source_path: str
    source_sha256: str
    mode: str = "hdf5_sparse"

    def __post_init__(self) -> None:
        self._outgoing: dict[int, list[Edge]] = {}
        self._by_projection: dict[str, list[Edge]] = {}
        for edge in self.edges:
            if not edge.enabled:
                continue
            self._outgoing.setdefault(edge.source_gid, []).append(edge)
            self._by_projection.setdefault(edge.projection_id, []).append(edge)
        for edges in self._outgoing.values():
            edges.sort(key=lambda item: item.edge_id)
        self._hash = self._compute_hash()

    @property
    def topology_hash(self) -> str:
        return self._hash

    @property
    def edge_count(self) -> int:
        return sum(len(edges) for edges in self._by_projection.values())

    def outgoing(self, source_gid: int) -> tuple[Edge, ...]:
        return tuple(self._outgoing.get(int(source_gid), ()))

    def projection_edges(self, projection_id: str) -> tuple[Edge, ...]:
        return tuple(self._by_projection.get(projection_id, ()))

    def population_offset(self, population: str) -> int:
        if population not in self.populations:
            raise KeyError(population)
        return sum(int(self.populations[name]) for name in POPULATION_ORDER[: POPULATION_ORDER.index(population)])

    def gids(self, population: str) -> np.ndarray:
        start = self.population_offset(population)
        return np.arange(start, start + int(self.populations[population]), dtype=int)

    def manifest(self) -> dict[str, object]:
        indegree: dict[str, dict[str, float]] = {}
        for projection_id, edges in sorted(self._by_projection.items()):
            counts: dict[int, int] = {}
            for edge in edges:
                counts[edge.target_gid] = counts.get(edge.target_gid, 0) + 1
            values = np.asarray(list(counts.values()), dtype=float)
            indegree[projection_id] = {
                "edge_count": len(edges),
                "target_count_with_edges": len(counts),
                "indegree_min": float(values.min()) if values.size else 0.0,
                "indegree_max": float(values.max()) if values.size else 0.0,
                "indegree_mean": float(values.mean()) if values.size else 0.0,
            }
        return {
            "mode": self.mode,
            "source_path": self.source_path,
            "source_sha256": self.source_sha256,
            "topology_hash": self.topology_hash,
            "population_counts": dict(self.populations),
            "edge_count": self.edge_count,
            "projections": indegree,
        }

    def _compute_hash(self) -> str:
        payload = [
            {
                "edge_id": edge.edge_id,
                "projection_id": edge.projection_id,
                "source_gid": edge.source_gid,
                "target_gid": edge.target_gid,
                "weight_ns": edge.weight_ns,
                "delay_ms": edge.delay_ms,
                "receptor": edge.receptor,
                "tau_ms": edge.tau_ms,
                "reversal_mv": edge.reversal_mv,
            }
            for edge in self.edges
            if edge.enabled
        ]
        return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    @classmethod
    def from_hdf5(
        cls,
        path: str | Path,
        projection_specs: Iterable[Mapping[str, object]],
        populations: Mapping[str, int] | None = None,
    ) -> "Topology":
        if h5py is None:
            raise RuntimeError("h5py is required to load the v0.2 sparse topology")
        source = Path(path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        counts = dict(populations or POPULATION_COUNTS)
        if counts != POPULATION_COUNTS:
            raise ValueError("v0.2 reference topology requires the six declared population counts")
        source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
        positions: dict[int, tuple[float, float, float]] = {}
        edges: list[Edge] = []
        with h5py.File(source, "r") as handle:
            partition_offsets = cls._partition_offsets(handle)
            positions = cls._positions(handle, counts)
            for spec in projection_specs:
                projection_id = str(spec["projection_id"])
                if not bool(spec.get("enabled", False)):
                    continue
                if projection_id not in H5_PROJECTIONS:
                    raise ValueError(f"Unknown HDF5 projection mapping: {projection_id}")
                h5_name, source_pop, target_pop = H5_PROJECTIONS[projection_id]
                weight_ns = float(spec["weight_ns"])
                delay_ms = float(spec["delay_ms"])
                receptor = str(spec["receptor"])
                tau_ms = float(spec["tau_ms"])
                reversal_mv = float(spec["reversal_mv"])
                if weight_ns < 0 or delay_ms < 0 or tau_ms <= 0:
                    raise ValueError(f"Invalid edge parameters for {projection_id}")
                out_root = handle[f"connectivity/{h5_name}/out"]
                for partition_name in sorted(out_root.keys(), key=cls._partition_sort_key):
                    partition = out_root[partition_name]
                    global_locs = np.asarray(partition["global_locs"][:, 0], dtype=int)
                    local_locs = np.asarray(partition["local_locs"][:, 0], dtype=int)
                    source_offset = partition_offsets[source_pop].get(str(partition_name), 0)
                    if len(global_locs) != len(local_locs):
                        raise ValueError(f"Mismatched source/target arrays in {projection_id}/{partition_name}")
                    for index, (target_local, source_local) in enumerate(zip(global_locs.tolist(), local_locs.tolist())):
                        if target_local < 0 or source_local < 0:
                            continue
                        if target_local >= counts[target_pop] or source_offset + source_local >= counts[source_pop]:
                            raise ValueError(f"Out-of-range topology edge in {projection_id}")
                        source_gid = cls._offset(counts, source_pop) + source_offset + source_local
                        target_gid = cls._offset(counts, target_pop) + target_local
                        edges.append(Edge(
                            edge_id=f"{projection_id}:{partition_name}:{index}",
                            projection_id=projection_id,
                            source_population=source_pop,
                            target_population=target_pop,
                            source_gid=source_gid,
                            target_gid=target_gid,
                            weight_ns=weight_ns,
                            delay_ms=delay_ms,
                            receptor=receptor,
                            tau_ms=tau_ms,
                            reversal_mv=reversal_mv,
                        ))
        return cls(counts, tuple(edges), positions, str(source), source_sha256)

    @staticmethod
    def _offset(counts: Mapping[str, int], population: str) -> int:
        return sum(int(counts[name]) for name in POPULATION_ORDER[: POPULATION_ORDER.index(population)])

    @staticmethod
    def _partition_sort_key(value: str) -> tuple[int, str]:
        try:
            return (0, f"{int(value):020d}")
        except ValueError:
            return (1, value)

    @classmethod
    def _partition_offsets(cls, handle) -> dict[str, dict[str, int]]:
        offsets: dict[str, dict[str, int]] = {}
        for population, h5_name in PLACEMENT_NAMES.items():
            group = handle[f"placement/{h5_name}"]
            cursor = 0
            offsets[population] = {}
            for partition_name in sorted(group.keys(), key=cls._partition_sort_key):
                count = int(group[partition_name]["position"].shape[0])
                offsets[population][str(partition_name)] = cursor
                cursor += count
        return offsets

    @classmethod
    def _positions(cls, handle, counts: Mapping[str, int]) -> dict[int, tuple[float, float, float]]:
        output: dict[int, tuple[float, float, float]] = {}
        for population, h5_name in PLACEMENT_NAMES.items():
            group = handle[f"placement/{h5_name}"]
            offset = 0
            for partition_name in sorted(group.keys(), key=cls._partition_sort_key):
                values = np.asarray(group[partition_name]["position"], dtype=float)
                for local, position in enumerate(values):
                    output[cls._offset(counts, population) + offset + local] = tuple(float(value) for value in position)
                offset += len(values)
        return output
