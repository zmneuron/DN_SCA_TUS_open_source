"""Executable manifest. Only the engineering scaffold is frozen at this stage."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from hashlib import sha256
import json
import math
from numbers import Real
from pathlib import Path
from typing import Mapping, Tuple


EVIDENCE_TIERS = {"direct", "literature", "public-neighbor", "engineering", "hypothesis", "pending"}
CONDITIONS = {"H_sham", "H_TUS", "D_sham", "D_TUS"}
TUS_ROUTES = {"sham", "direct_lcn", "sensory_auditory", "off_focus"}
SIGNS = {"excitatory", "inhibitory", "inactive"}
MANIFEST_FILE = Path(__file__).with_name("manifest_v2.json")


def finite(value) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def digest(data) -> str:
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def read_contract() -> dict:
    return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class PopulationSpec:
    name: str
    region: str
    cell_class: str
    count: int
    equation: str
    evidence_tier: str = "engineering"
    source_status: str = "engineering_reduced_count"

    def validate(self) -> None:
        if not self.name or not self.region or not self.cell_class:
            raise ValueError("population identity fields are required")
        if type(self.count) is not int or self.count <= 0:
            raise ValueError(f"population {self.name} must have a positive integer count")
        if self.equation not in {"phase_encoder", "conductance_escape_IO", "conductance_LIF"}:
            raise ValueError(f"unknown cell equation for {self.name}")
        if self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError(f"unknown population evidence tier: {self.evidence_tier}")


@dataclass(frozen=True)
class PathwaySpec:
    name: str
    source: str
    target: str
    sign: str
    rule: str
    edge_count: int | None = None
    delay_ms: float | None = None
    evidence_tier: str = "engineering"
    source_status: str = "engineering_reduced_network"
    backend_name: str = ""
    port: str = ""
    mask: str | None = None
    indegree: int | None = None
    peak_nS: float | None = None
    pair_key: str | None = None
    pair_sha256: str | None = None

    def validate(self, populations: Mapping[str, PopulationSpec]) -> None:
        if self.source not in populations or self.target not in populations:
            raise ValueError(f"pathway {self.name} references an unknown population")
        if not self.name or not self.backend_name or self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError("invalid pathway identity")
        if type(self.edge_count) is not int or self.edge_count <= 0:
            raise ValueError(f"invalid edge count for {self.name}")
        if not finite(self.delay_ms) or self.delay_ms <= 0 or not finite(self.peak_nS) or self.peak_nS < 0:
            raise ValueError(f"invalid weight or delay for {self.name}")
        expected = "inactive" if self.peak_nS == 0 else "inhibitory" if self.port == "IN" else "excitatory"
        if self.port not in ("EX", "IN", "SLOW", "LATIN") or self.sign != expected:
            raise ValueError(f"sign/port conflict in {self.name}")
        if self.source_status == "registered_BSB_scaffold":
            if (self.rule != "bsb_address_pairs" or self.indegree is not None or self.mask is not None
                    or not self.pair_key or len(self.pair_sha256 or "") != 64):
                raise ValueError(f"incomplete frozen address contract for {self.name}")
        elif (self.source_status != "engineering_closed_loop" or self.rule != "fixed_indegree"
              or type(self.indegree) is not int or self.indegree <= 0
              or self.mask not in {"all", "candidate_projection", "LF", "left_flex", "limb", "homonymous"}):
            raise ValueError(f"incomplete engineered address contract for {self.name}")


@dataclass(frozen=True)
class TUSSpec:
    route: str
    carrier_frequency_khz: float | None
    pressure_pa: float | None
    pulse_repetition_hz: float | None
    duty_cycle: float | None
    target_populations: Tuple[str, ...] = ()
    mechanism: str = "none"
    evidence_tier: str = "pending"

    def validate(self, populations: Mapping[str, PopulationSpec]) -> None:
        if self.route not in TUS_ROUTES or self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError(f"unknown TUS route or evidence: {self.route}")
        if len(set(self.target_populations)) != len(self.target_populations):
            raise ValueError("duplicate TUS targets")
        for target in self.target_populations:
            if target not in populations:
                raise ValueError(f"TUS route {self.route} references unknown target {target}")
        values = (self.carrier_frequency_khz, self.pressure_pa, self.pulse_repetition_hz, self.duty_cycle)
        if self.route == "sham":
            if self.target_populations or any(v is not None for v in values) or self.mechanism != "none":
                raise ValueError("sham cannot declare exposure parameters or targets")
            return
        if not self.target_populations:
            raise ValueError("non-sham route requires explicit targets")
        if (any(v is not None and (not finite(v) or v <= 0) for v in values)
                or (self.duty_cycle is not None and self.duty_cycle > 1)):
            raise ValueError(f"invalid TUS protocol for route {self.route}")
        if any(v is None for v in values) and self.evidence_tier not in {"pending", "hypothesis"}:
            raise ValueError(f"non-sham TUS route {self.route} requires protocol values")


@dataclass(frozen=True)
class ConditionSpec:
    name: str
    disease_profile: str
    tus_route: str
    parameter_overrides: Mapping[str, float] = field(default_factory=dict)
    evidence_status: str = "engineering_only"

    def validate(self) -> None:
        if self.name not in CONDITIONS or self.tus_route not in TUS_ROUTES:
            raise ValueError(f"unknown condition or route: {self.name}")
        if self.name.startswith("H_") and (self.disease_profile != "healthy" or self.parameter_overrides):
            raise ValueError("healthy controls cannot carry disease overrides")
        if self.name.startswith("D_") and self.disease_profile != "SCA_unspecified":
            raise ValueError("the current scaffold only permits SCA_unspecified")
        if (self.tus_route == "sham") != self.name.endswith("_sham"):
            raise ValueError("sham/TUS mismatch")
        if self.evidence_status != "engineering_only":
            raise ValueError("this runner cannot upgrade the evidence tier")
        for key, value in self.parameter_overrides.items():
            if not key or not finite(value):
                raise ValueError("condition overrides must be named finite scalar values")


@dataclass(frozen=True)
class FullNetworkManifest:
    model_id: str
    version: str
    populations: Tuple[PopulationSpec, ...]
    pathways: Tuple[PathwaySpec, ...]
    tus_routes: Tuple[TUSSpec, ...]
    conditions: Tuple[ConditionSpec, ...]
    dt_ms: float = 0.1
    seed: int = 20261219
    scale_factor: float = 1.0

    def validate(self) -> None:
        if not self.model_id or not self.version:
            raise ValueError("model_id and version are required")
        if (not finite(self.dt_ms) or not 0 < self.dt_ms <= .25 or not finite(self.scale_factor)
                or self.scale_factor != 1 or type(self.seed) is not int or not 0 <= self.seed < 2**64):
            raise ValueError("invalid time step, unsupported scale or invalid seed")
        populations = {p.name: p for p in self.populations}
        if not populations or len(populations) != len(self.populations):
            raise ValueError("population names must be unique and non-empty")
        for population in self.populations:
            population.validate()
        if not self.pathways or any(len({getattr(p, k) for p in self.pathways}) != len(self.pathways)
                                    for k in ("name","backend_name")):
            raise ValueError("pathway names must be unique and non-empty")
        for pathway in self.pathways:
            pathway.validate(populations)
        if len(self.tus_routes) != len(TUS_ROUTES) or {r.route for r in self.tus_routes} != TUS_ROUTES:
            raise ValueError("manifest must define each of the four routes exactly once")
        for route in self.tus_routes:
            route.validate(populations)
        if len(self.conditions) != len(CONDITIONS) or {c.name for c in self.conditions} != CONDITIONS:
            raise ValueError("manifest must define each of the four conditions exactly once")
        for condition in self.conditions:
            condition.validate()
        disease = [c.parameter_overrides for c in self.conditions if c.name.startswith("D_")]
        if disease[0] != disease[1]:
            raise ValueError("D_sham and D_TUS must share the same disease overrides")

    @property
    def population_counts(self) -> Mapping[str, int]:
        return {p.name: p.count for p in self.populations}

    @property
    def total_cells(self) -> int:
        return sum(self.population_counts.values())

    @property
    def registered_core_edges(self) -> int:
        return sum(p.edge_count or 0 for p in self.pathways if p.source_status == "registered_BSB_scaffold")

    @property
    def scaffold_sha256(self) -> str:
        return digest([asdict(p) for p in self.populations + self.pathways])


def build_default_manifest() -> FullNetworkManifest:
    """Read one versioned, packaged JSON contract, also linked under models/full_network."""
    cfg = read_contract()
    routes = tuple(TUSSpec(**{**row, "target_populations": tuple(row["target_populations"])})
                   for row in cfg["tus_routes"])
    manifest = FullNetworkManifest(
        cfg["model_id"], cfg["version"], tuple(PopulationSpec(**row) for row in cfg["populations"]),
        tuple(PathwaySpec(**row) for row in cfg["pathways"]), routes,
        tuple(ConditionSpec(**row) for row in cfg["conditions"]),
        cfg["dt_ms"], cfg["seed"], cfg["scale_factor"],
    )
    manifest.validate()
    core = sum(p.source_status == "registered_BSB_scaffold" for p in manifest.pathways)
    if (cfg["schema"] != "full-network-scaffold/2" or cfg["biological_validation"] is not False
            or cfg["counts_are_biological_cell_numbers"] is not False
            or cfg["disease_profile"] != "SCA_unspecified"
            or (manifest.total_cells, len(manifest.pathways), sum(p.edge_count for p in manifest.pathways),
                core, manifest.registered_core_edges) != (cfg["canonical_reduced_total_cells"],
                cfg["dynamic_backend_pathways"],cfg["dynamic_backend_edges"],cfg["registered_core_pathways"],
                cfg["registered_core_edges"])):
        raise ValueError("inconsistent frozen scaffold totals or labels")
    return manifest
