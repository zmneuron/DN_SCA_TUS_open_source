"""Evidence-graded schemas for DN subtype-specific ultrasound mechanisms."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from scipy.optimize import linprog

from .equations import validate_zero_input_equivalence


CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)
EVIDENCE_LEVELS = (
    "direct_experimental",
    "direct_experimental_zero_response",
    "hypothesis_only",
)
ASSET_STATUSES = (
    "validated",
    "blocked_hypothesis_only",
    "blocked_missing_dn_cell_data",
)
HULL_DIMENSIONS = (
    "pressure_kpa",
    "carrier_frequency_hz",
    "prf_hz",
    "duty_cycle_fraction",
    "pulse_width_ms",
    "train_duration_ms",
)
MECHANISM_NAMES = ("fast_excitatory", "potassium_us", "gaba_tonic")
FORBIDDEN_FORMAL_PROTOCOL_KEYS = frozenset(
    {"i_stim", "istim", "phenomenological_i_stim", "current_override", "cell_type_gain"}
)


class MechanismSchemaError(ValueError):
    """Raised when a mechanistic asset or protocol violates the evidence contract."""


class MechanismOutOfHullError(MechanismSchemaError):
    """Raised when a requested acoustic point lies outside the evidence hull."""


@dataclass(frozen=True)
class AcousticPoint:
    pressure_kpa: float
    carrier_frequency_hz: float
    prf_hz: float
    duty_cycle_fraction: float
    pulse_width_ms: float
    train_duration_ms: float

    def as_array(self) -> np.ndarray:
        values = np.asarray(
            [
                self.pressure_kpa,
                self.carrier_frequency_hz,
                self.prf_hz,
                self.duty_cycle_fraction,
                self.pulse_width_ms,
                self.train_duration_ms,
            ],
            dtype=float,
        )
        if not np.all(np.isfinite(values)):
            raise MechanismSchemaError("Acoustic point values must be finite")
        if np.any(values < 0.0) or self.duty_cycle_fraction > 1.0:
            raise MechanismSchemaError("Acoustic point is outside physical schema bounds")
        return values


@dataclass(frozen=True)
class EvidenceHull:
    points: tuple[AcousticPoint, ...]

    def __post_init__(self) -> None:
        if not self.points:
            raise MechanismSchemaError("Evidence hull requires at least one point")
        coordinates = np.vstack([point.as_array() for point in self.points])
        if np.unique(coordinates, axis=0).shape[0] != coordinates.shape[0]:
            raise MechanismSchemaError("Evidence hull contains duplicate points")

    def contains(self, point: AcousticPoint, *, tolerance: float = 1e-8) -> bool:
        coordinates = np.vstack([item.as_array() for item in self.points])
        target = point.as_array()
        lower = coordinates.min(axis=0)
        upper = coordinates.max(axis=0)
        if np.any(target < lower - tolerance) or np.any(target > upper + tolerance):
            return False
        varying = upper - lower > tolerance
        if not np.any(varying):
            return bool(np.allclose(target, coordinates[0], atol=tolerance, rtol=0.0))
        if np.any(np.abs(target[~varying] - lower[~varying]) > tolerance):
            return False
        scaled_coordinates = (coordinates[:, varying] - lower[varying]) / (
            upper[varying] - lower[varying]
        )
        scaled_target = (target[varying] - lower[varying]) / (upper[varying] - lower[varying])
        equality = np.vstack([scaled_coordinates.T, np.ones(coordinates.shape[0])])
        result = linprog(
            np.zeros(coordinates.shape[0]),
            A_eq=equality,
            b_eq=np.concatenate([scaled_target, [1.0]]),
            bounds=[(0.0, None)] * coordinates.shape[0],
            method="highs",
        )
        return bool(result.success and result.x is not None)

    def require_contains(self, point: AcousticPoint) -> None:
        if not self.contains(point):
            raise MechanismOutOfHullError("Acoustic point is outside the evidence convex hull")


@dataclass(frozen=True)
class ConductanceMechanismParameters:
    enabled: bool
    max_conductance_ns: float
    reversal_mv: float
    onset_tau_ms: float
    decay_tau_ms: float
    lower_confidence_ns: float
    upper_confidence_ns: float

    def __post_init__(self) -> None:
        numeric = (
            self.max_conductance_ns,
            self.reversal_mv,
            self.onset_tau_ms,
            self.decay_tau_ms,
            self.lower_confidence_ns,
            self.upper_confidence_ns,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise MechanismSchemaError("Mechanism parameters must be finite")
        if self.max_conductance_ns < 0.0 or self.lower_confidence_ns < 0.0:
            raise MechanismSchemaError("Conductances must be non-negative")
        if self.upper_confidence_ns < self.lower_confidence_ns:
            raise MechanismSchemaError("Conductance confidence interval is inverted")
        if not self.lower_confidence_ns <= self.max_conductance_ns <= self.upper_confidence_ns:
            raise MechanismSchemaError("max_conductance_ns must lie inside its confidence interval")
        if self.onset_tau_ms <= 0.0 or self.decay_tau_ms <= 0.0:
            raise MechanismSchemaError("Mechanism time constants must be positive")
        if not self.enabled and self.max_conductance_ns != 0.0:
            raise MechanismSchemaError("Disabled mechanisms must have zero max conductance")


@dataclass(frozen=True)
class DNMechanismParameterAsset:
    asset_id: str
    parameter_family_id: str
    cell_type: str
    evidence_level: str
    status: str
    source_ids: tuple[str, ...]
    evidence_hull: EvidenceHull
    mechanisms: Mapping[str, ConductanceMechanismParameters]

    @property
    def formal_ready(self) -> bool:
        if self.status != "validated":
            return False
        if self.evidence_level == "direct_experimental":
            return len(set(self.source_ids)) >= 2
        if self.evidence_level == "direct_experimental_zero_response":
            return len(set(self.source_ids)) >= 1 and all(
                item.max_conductance_ns == 0.0 for item in self.mechanisms.values()
            )
        return False

    def require_formal_ready(self) -> None:
        if not self.formal_ready:
            raise MechanismSchemaError(
                f"Mechanism asset is not formal-ready: {self.cell_type}/{self.evidence_level}/{self.status}"
            )


def _required_string(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise MechanismSchemaError(f"{key} must be a non-empty string")
    return value


def _parse_hull(payload: object) -> EvidenceHull:
    if not isinstance(payload, Mapping):
        raise MechanismSchemaError("evidence_hull must be a mapping")
    if tuple(payload.get("dimensions", ())) != HULL_DIMENSIONS:
        raise MechanismSchemaError("evidence_hull dimensions are invalid or out of order")
    raw_points = payload.get("points")
    if not isinstance(raw_points, Sequence) or isinstance(raw_points, (str, bytes)):
        raise MechanismSchemaError("evidence_hull points must be a sequence")
    points = []
    for raw_point in raw_points:
        if not isinstance(raw_point, Mapping):
            raise MechanismSchemaError("Each evidence-hull point must be a mapping")
        try:
            points.append(AcousticPoint(**{name: float(raw_point[name]) for name in HULL_DIMENSIONS}))
        except (KeyError, TypeError, ValueError) as exc:
            raise MechanismSchemaError("Invalid evidence-hull point") from exc
    return EvidenceHull(tuple(points))


def _parse_mechanisms(payload: object) -> Mapping[str, ConductanceMechanismParameters]:
    if not isinstance(payload, Mapping) or set(payload) != set(MECHANISM_NAMES):
        raise MechanismSchemaError("mechanisms must define exactly the three DN-TUS mechanisms")
    parsed = {}
    for name in MECHANISM_NAMES:
        raw = payload[name]
        if not isinstance(raw, Mapping):
            raise MechanismSchemaError(f"mechanisms.{name} must be a mapping")
        if not isinstance(raw.get("enabled"), bool):
            raise MechanismSchemaError(f"mechanisms.{name}.enabled must be boolean")
        try:
            parsed[name] = ConductanceMechanismParameters(
                enabled=raw["enabled"],
                max_conductance_ns=float(raw["max_conductance_ns"]),
                reversal_mv=float(raw["reversal_mv"]),
                onset_tau_ms=float(raw["onset_tau_ms"]),
                decay_tau_ms=float(raw["decay_tau_ms"]),
                lower_confidence_ns=float(raw["lower_confidence_ns"]),
                upper_confidence_ns=float(raw["upper_confidence_ns"]),
            )
        except MechanismSchemaError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise MechanismSchemaError(f"Invalid mechanisms.{name} parameters") from exc
    return parsed


def load_mechanism_parameter_asset(source: str | Path | Mapping[str, object]) -> DNMechanismParameterAsset:
    """Load and validate one DN subtype parameter asset."""

    if isinstance(source, Mapping):
        payload = source
    else:
        path = Path(source)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MechanismSchemaError(f"Cannot read mechanism asset: {path}") from exc
    if int(payload.get("schema_version", 0)) != 1:
        raise MechanismSchemaError("Mechanism asset schema_version must be 1")
    if payload.get("asset_type") != "dn_tus_mechanism_parameters":
        raise MechanismSchemaError("Invalid mechanism asset_type")
    cell_type = _required_string(payload, "cell_type")
    if cell_type not in CELL_TYPES:
        raise MechanismSchemaError("Unknown DN cell_type")
    evidence_level = _required_string(payload, "evidence_level")
    if evidence_level not in EVIDENCE_LEVELS:
        raise MechanismSchemaError("Invalid evidence_level")
    status = _required_string(payload, "status")
    if status not in ASSET_STATUSES:
        raise MechanismSchemaError("Invalid mechanism asset status")
    source_ids = tuple(str(value) for value in payload.get("source_ids", ()))
    if not source_ids or any(not value for value in source_ids):
        raise MechanismSchemaError("Mechanism assets require source_ids")
    asset = DNMechanismParameterAsset(
        asset_id=_required_string(payload, "asset_id"),
        parameter_family_id=_required_string(payload, "parameter_family_id"),
        cell_type=cell_type,
        evidence_level=evidence_level,
        status=status,
        source_ids=source_ids,
        evidence_hull=_parse_hull(payload.get("evidence_hull")),
        mechanisms=_parse_mechanisms(payload.get("mechanisms")),
    )
    if evidence_level == "direct_experimental_zero_response" and any(
        item.enabled or item.max_conductance_ns != 0.0 for item in asset.mechanisms.values()
    ):
        raise MechanismSchemaError("Experimental zero-response assets must disable all mechanisms")
    validate_zero_input_equivalence()
    return asset


def validate_independent_cell_assets(
    assets: Sequence[DNMechanismParameterAsset], *, require_formal: bool = False
) -> Mapping[str, DNMechanismParameterAsset]:
    """Require one independently identified parameter family per DN subtype."""

    by_cell_type = {asset.cell_type: asset for asset in assets}
    if len(assets) != len(CELL_TYPES) or set(by_cell_type) != set(CELL_TYPES):
        raise MechanismSchemaError("Exactly one mechanism asset is required for each DN cell type")
    if len({asset.asset_id for asset in assets}) != len(assets):
        raise MechanismSchemaError("DN cell types must not share mechanism asset IDs")
    if len({asset.parameter_family_id for asset in assets}) != len(assets):
        raise MechanismSchemaError("DN cell types must not share a parameter family")
    if require_formal:
        for asset in assets:
            asset.require_formal_ready()
    return by_cell_type


def _walk_protocol_keys(value: object, path: str = "protocol") -> None:
    if isinstance(value, Mapping):
        for raw_key, child in value.items():
            key = str(raw_key)
            normalized = key.lower().replace("-", "_")
            if normalized in FORBIDDEN_FORMAL_PROTOCOL_KEYS:
                raise MechanismSchemaError(f"Formal mechanistic protocol forbids {path}.{key}")
            _walk_protocol_keys(child, f"{path}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            _walk_protocol_keys(child, f"{path}[{index}]")


def validate_mechanistic_protocol_payload(payload: Mapping[str, object], *, formal: bool) -> None:
    """Reject legacy current controls from formal mechanistic protocols."""

    if formal:
        _walk_protocol_keys(payload)
        if int(payload.get("schema_version", 0)) < 2:
            raise MechanismSchemaError("Formal mechanistic protocols require schema_version >= 2")
        if payload.get("executor") == "phenomenological_equivalent_current":
            raise MechanismSchemaError("Formal mechanistic protocols cannot use the legacy current executor")
