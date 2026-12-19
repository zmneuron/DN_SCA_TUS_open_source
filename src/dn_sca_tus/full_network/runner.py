from __future__ import annotations

"""Condition runner for the reconstructed network.

The backend and canonical manifest now share the same fixed 2,576-cell,
50-pathway scaffold.  Counts remain reduced-network engineering counts and do
not represent a measured number of cells in an individual mouse.  Strict mode
keeps the manifest/backend identity check enabled for future edits.
"""

from dataclasses import dataclass
from pathlib import Path
import json
from typing import Callable, Mapping, Sequence

import numpy as np

from .backend import NeuralCircuit, PORTS
from .behavior import summarize_behavior
from .conditions import assert_same_scaffold, make_condition_run
from .spec import FullNetworkManifest
from .tus import AcousticExposure, pulse_overlap_fraction


@dataclass(frozen=True)
class RunReceipt:
    model_id: str
    condition: str
    seed: int
    duration_ms: float
    manifest_total_cells: int
    dynamic_backend_cells: int
    dynamic_backend_edges: int
    dynamic_backend_pathways: int
    registered_backend_edges: int
    backend_status: str
    disease_profile: str
    disease_status: str
    tus_route: str
    tus_gain_nS_per_pa: float
    n_spikes: int
    terminal_dose: Mapping[str, float]
    behavior: Mapping[str, object]
    tus_active_blocks: int
    tus_active_time_fraction: float
    tus_active_fraction: float
    evidence_label: str


@dataclass(frozen=True)
class DiseaseProfile:
    name: str
    pathway_overrides: Mapping[str, float]
    evidence_label: str = "hypothesis"
    intrinsic_overrides: Mapping[str, Mapping[str, float]] | None = None


@dataclass(frozen=True)
class TusGainProfile:
    route: str
    target_gains_nS_per_pa: Mapping[str, float]
    evidence_label: str = "pending"


class FullNetworkRunner:
    """Run one condition on a fixed graph and emit a provenance receipt."""

    def __init__(
        self,
        manifest: FullNetworkManifest,
        *,
        seed: int = 20261219,
        mode: str = "MP",
        dt_ms: float = 0.1,
        exchange_ms: float = 0.5,
        strict: bool = False,
        disease_overrides: Mapping[str, float] | None = None,
        disease_profiles: Mapping[str, DiseaseProfile] | None = None,
    ) -> None:
        manifest.validate()
        assert_same_scaffold(manifest)
        self.manifest = manifest
        self.seed = int(seed)
        self.mode = mode
        self.dt_ms = float(dt_ms)
        self.exchange_ms = float(exchange_ms)
        self.strict = bool(strict)
        self.disease_overrides = dict(disease_overrides or {})
        self.disease_profiles = dict(disease_profiles or {})

    def _backend(
        self,
        overrides: Mapping[str, float],
        intrinsic_overrides: Mapping[str, Mapping[str, float]] | None = None,
    ) -> NeuralCircuit:
        backend = NeuralCircuit(
            seed=self.seed,
            mode=self.mode,
            dt_ms=self.dt_ms,
            exchange_ms=self.exchange_ms,
            overrides=overrides,
            intrinsic_overrides=intrinsic_overrides,
        )
        registered_edges = sum(
            pathway["n_edges"]
            for pathway in backend.pathways
            if pathway["source_type"] == "registered_BSB_scaffold"
        )
        manifest_core = [
            (pathway.source, pathway.target, pathway.edge_count)
            for pathway in self.manifest.pathways
            if pathway.source_status == "registered_BSB_scaffold"
        ]
        backend_core = [
            (pathway["source"], pathway["target"], pathway["n_edges"])
            for pathway in backend.pathways
            if pathway["source_type"] == "registered_BSB_scaffold"
        ]
        manifest_pairs = sorted((pathway.source, pathway.target) for pathway in self.manifest.pathways)
        backend_pairs = sorted((pathway["source"], pathway["target"]) for pathway in backend.pathways)
        if self.strict and (
            len(backend.cells) != self.manifest.total_cells
            or len(backend.pathways) != len(self.manifest.pathways)
            or registered_edges != self.manifest.registered_core_edges
            or backend_core != manifest_core
            or backend_pairs != manifest_pairs
        ):
            backend.close()
            raise RuntimeError(
                "dynamic backend does not match manifest "
                f"(cells {len(backend.cells)}/{self.manifest.total_cells}, "
                f"pathways {len(backend.pathways)}/{len(self.manifest.pathways)}, "
                f"registered edges {registered_edges}/{self.manifest.registered_core_edges})"
            )
        return backend

    def run(
        self,
        condition_name: str,
        *,
        duration_ms: float = 100.0,
        exposure: AcousticExposure | None = None,
        tus_gain_nS_per_pa: float = 0.0,
        input_provider: Callable[[float], tuple[np.ndarray, float, np.ndarray, np.ndarray]] | None = None,
        behavior_events: Sequence[Mapping[str, object]] = (),
        tus_route_override: str | None = None,
        output: str | Path | None = None,
    ) -> RunReceipt:
        condition = make_condition_run(self.manifest, condition_name)
        if duration_ms <= 0 or not np.isfinite(duration_ms):
            raise ValueError("duration_ms must be finite and positive")
        if tus_gain_nS_per_pa < 0 or not np.isfinite(tus_gain_nS_per_pa):
            raise ValueError("tus_gain_nS_per_pa must be finite and non-negative")
        tus_route = tus_route_override or condition.tus_route
        if tus_route not in {route.route for route in self.manifest.tus_routes}:
            raise ValueError("unknown TUS route override")
        if exposure is not None and exposure.route != tus_route:
            raise ValueError("acoustic exposure route does not match condition route")
        if tus_route == "sham" and exposure is not None:
            raise ValueError("sham condition cannot receive an acoustic exposure")
        if exposure is not None:
            if (
                not np.isfinite(exposure.pressure_pa)
                or exposure.pressure_pa < 0
                or not np.isfinite(exposure.carrier_frequency_khz)
                or exposure.carrier_frequency_khz <= 0
                or not np.isfinite(exposure.pulse_repetition_hz)
                or exposure.pulse_repetition_hz <= 0
                or not np.isfinite(exposure.duty_cycle)
                or not 0 < exposure.duty_cycle <= 1
            ):
                raise ValueError("invalid acoustic exposure")
        profile = self.disease_profiles.get(condition.disease_profile)
        overrides = dict(condition.parameter_overrides) if condition.name.startswith("D_") else {}
        overrides.update(self.disease_overrides if condition.name.startswith("D_") else {})
        intrinsic_overrides = {}
        if profile is not None and condition.name.startswith("D_"):
            overrides = dict(profile.pathway_overrides)
            overrides.update(self.disease_overrides)
            overrides.update(condition.parameter_overrides)
            intrinsic_overrides = dict(profile.intrinsic_overrides or {})
        backend = self._backend(overrides, intrinsic_overrides)
        try:
            n_blocks = int(round(duration_ms / self.exchange_ms))
            if not np.isclose(n_blocks * self.exchange_ms, duration_ms, rtol=0.0, atol=1e-9):
                raise ValueError("duration_ms must be an integer multiple of exchange_ms")
            route_targets = {
                route.route: route.target_populations
                for route in self.manifest.tus_routes
            }.get(tus_route, ())
            if exposure is not None and exposure.target_population not in route_targets:
                raise ValueError("acoustic exposure target is not in the selected TUS route")
            targets = (exposure.target_population,) if exposure is not None else route_targets
            tus_active_blocks = 0
            tus_active_fraction = 0.0
            for block in range(n_blocks):
                phase = np.zeros(4, dtype=float)
                engagement = 0.0
                spindle = np.zeros((4, 4), dtype=float)
                load = np.zeros(4, dtype=float)
                if input_provider is not None:
                    phase, engagement, spindle, load = input_provider(block * self.exchange_ms)
                overlap_fraction = (
                    pulse_overlap_fraction(block * self.exchange_ms, self.exchange_ms, exposure)
                    if exposure is not None
                    else 0.0
                )
                tus_active = overlap_fraction > 0
                if tus_active:
                    tus_active_blocks += 1
                tus_active_fraction += overlap_fraction
                if tus_active and tus_gain_nS_per_pa > 0:
                    weight = float(exposure.pressure_pa * tus_gain_nS_per_pa * overlap_fraction)
                    for target in targets:
                        if target not in backend._lookup:
                            continue
                        for local_id in range(len(backend._lookup[target])):
                            backend.inject(target, local_id, 1, PORTS.index("EX"), weight)
                backend.advance(phase, float(engagement), spindle, load)
            spike_times, spike_ids = backend.spikes()
            receipt = RunReceipt(
                model_id=self.manifest.model_id,
                condition=condition.name,
                seed=self.seed,
                duration_ms=float(duration_ms),
                manifest_total_cells=self.manifest.total_cells,
                dynamic_backend_cells=len(backend.cells),
                dynamic_backend_edges=len(backend.edges),
                dynamic_backend_pathways=len(backend.pathways),
                registered_backend_edges=sum(
                    pathway["n_edges"]
                    for pathway in backend.pathways
                    if pathway["source_type"] == "registered_BSB_scaffold"
                ),
                backend_status=("canonical" if len(backend.cells) == self.manifest.total_cells else "backend_manifest_mismatch"),
                disease_profile=condition.disease_profile,
                disease_status=(
                    "healthy_reference"
                    if condition.name.startswith("H_")
                    else "profiled_hypothesis_or_data"
                    if profile is not None or overrides or intrinsic_overrides
                    else "unparameterized_neutral"
                ),
                tus_route=tus_route,
                tus_gain_nS_per_pa=float(tus_gain_nS_per_pa),
                n_spikes=int(len(spike_times)),
                terminal_dose=backend.terminal_dose(),
                behavior=summarize_behavior(behavior_events).__dict__,
                tus_active_blocks=tus_active_blocks,
                tus_active_time_fraction=float(tus_active_fraction / n_blocks),
                tus_active_fraction=float(tus_active_fraction),
                evidence_label=(
                    profile.evidence_label
                    if profile is not None and condition.name.startswith("D_")
                    else "engineering_unparameterized_disease"
                    if condition.name.startswith("D_")
                    else "engineering"
                ),
            )
        finally:
            backend.close()
        if output is not None:
            Path(output).write_text(json.dumps(receipt.__dict__, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return receipt
