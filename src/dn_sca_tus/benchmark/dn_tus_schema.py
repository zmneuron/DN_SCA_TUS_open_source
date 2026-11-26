from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np
from scipy.optimize import linprog

from ..assets import sha256_file


CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)
STIMULATION_COLUMNS = (
    "pressure_peak_kpa",
    "carrier_freq_hz",
    "prf_hz",
    "duty_cycle",
    "pulse_width_ms",
    "train_duration_ms",
    "inter_train_interval_ms",
    "phase_rad",
)
OUTPUT_COLUMNS = (
    "pre_rate_hz",
    "during_rate_hz",
    "post_rate_hz",
    "locking_value",
    "isi_cv",
    "burst_fraction",
    "pause_fraction",
    "adaptation_index",
    "rebound_peak_hz",
    "rebound_latency_ms",
    "recovery_time_ms",
)
REQUIRED_COLUMNS = (
    *STIMULATION_COLUMNS,
    "baseline_state_id",
    "temperature_delta_c",
    "cell_type",
    "sample_id",
    "source_id",
    "evidence_level",
    "response_direction",
    *OUTPUT_COLUMNS,
)
EXPECTED_UNITS = {
    "pressure_peak_kpa": "kPa",
    "carrier_freq_hz": "Hz",
    "prf_hz": "Hz",
    "duty_cycle": "fraction",
    "pulse_width_ms": "ms",
    "train_duration_ms": "ms",
    "inter_train_interval_ms": "ms",
    "phase_rad": "rad",
    "temperature_delta_c": "degC",
    "pre_rate_hz": "Hz",
    "during_rate_hz": "Hz",
    "post_rate_hz": "Hz",
    "locking_value": "fraction",
    "isi_cv": "ratio",
    "burst_fraction": "fraction",
    "pause_fraction": "fraction",
    "adaptation_index": "ratio",
    "rebound_peak_hz": "Hz",
    "rebound_latency_ms": "ms",
    "recovery_time_ms": "ms",
}
EVIDENCE_LEVELS = {"direct_experimental", "hypothesis_only"}
MANIFEST_EVIDENCE_LEVELS = EVIDENCE_LEVELS | {"template_only"}
RESPONSE_DIRECTIONS = {"enhancement", "suppression", "biphasic", "none", "uncertain"}
FORMAL_STATUSES = {"candidate_ready", "validated"}
BLOCKED_STATUSES = {
    "blocked_missing_dn_cell_data",
    "blocked_hypothesis_only",
    "blocked_missing_bidirectional_protocol",
}


class ResponseSurfaceError(ValueError):
    pass


class ResponseSurfaceOutOfHullError(ResponseSurfaceError):
    pass


class FormalAdapterBlockedError(ResponseSurfaceError):
    pass


@dataclass(frozen=True)
class StimulationPoint:
    pressure_peak_kpa: float
    carrier_freq_hz: float
    prf_hz: float
    duty_cycle: float
    pulse_width_ms: float
    train_duration_ms: float
    inter_train_interval_ms: float
    phase_rad: float = 0.0

    @classmethod
    def from_mapping(cls, payload: Mapping[str, object]) -> "StimulationPoint":
        missing = [name for name in STIMULATION_COLUMNS if name not in payload]
        if missing:
            raise ResponseSurfaceError(f"Missing stimulation fields: {', '.join(missing)}")
        point = cls(**{name: float(payload[name]) for name in STIMULATION_COLUMNS})
        point.validate()
        return point

    def validate(self) -> None:
        values = np.asarray(self.as_vector(), dtype=float)
        if not np.all(np.isfinite(values)):
            raise ResponseSurfaceError("Stimulation point values must be finite")
        if self.pressure_peak_kpa < 0 or self.carrier_freq_hz <= 0 or self.prf_hz < 0:
            raise ResponseSurfaceError("Pressure and PRF must be non-negative; carrier frequency must be positive")
        if not 0 <= self.duty_cycle <= 1:
            raise ResponseSurfaceError("duty_cycle must be a fraction in [0, 1]")
        if min(self.pulse_width_ms, self.train_duration_ms, self.inter_train_interval_ms) < 0:
            raise ResponseSurfaceError("Stimulation durations must be non-negative")

    def as_vector(self) -> tuple[float, ...]:
        return tuple(float(getattr(self, name)) for name in STIMULATION_COLUMNS)


@dataclass(frozen=True)
class ResponseTarget:
    cell_type: str
    baseline_state_id: str
    stimulation: StimulationPoint
    metrics: Mapping[str, float]
    response_direction: str
    evidence_level: str
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class ResponseSurface:
    path: Path
    manifest_path: Path
    cell_type: str
    status: str
    evidence_level: str
    rows: tuple[Mapping[str, object], ...]
    source_ids: tuple[str, ...]
    sha256: str

    @property
    def formal_adapter_allowed(self) -> bool:
        return (
            self.status in FORMAL_STATUSES
            and self.evidence_level == "direct_experimental"
            and all(row["evidence_level"] == "direct_experimental" for row in self.rows)
            and len(self.source_ids) >= 2
        )

    def require_formal_adapter_ready(self, expected_direction: str | None = None) -> None:
        if not self.formal_adapter_allowed:
            raise FormalAdapterBlockedError(
                f"Formal adapter blocked for {self.cell_type}: status={self.status}, "
                f"evidence_level={self.evidence_level}, independent_sources={len(self.source_ids)}"
            )
        if expected_direction is not None:
            matching_sources = {
                str(row["source_id"])
                for row in self.rows
                if row["response_direction"] == expected_direction
                and row["evidence_level"] == "direct_experimental"
            }
            if len(matching_sources) < 2:
                raise FormalAdapterBlockedError(
                    f"Formal {expected_direction} adapter requires at least two independent sources for {self.cell_type}"
                )

    def lookup(self, point: StimulationPoint, baseline_state_id: str) -> ResponseTarget:
        point.validate()
        rows = tuple(row for row in self.rows if row["baseline_state_id"] == baseline_state_id)
        if not rows:
            raise ResponseSurfaceError(
                f"Unknown baseline_state_id for {self.cell_type}: {baseline_state_id}"
            )
        coordinates = np.asarray(
            [[float(row[name]) for name in STIMULATION_COLUMNS] for row in rows], dtype=float
        )
        weights = _convex_weights(coordinates, np.asarray(point.as_vector(), dtype=float))
        metrics = {
            name: float(np.dot(weights, np.asarray([float(row[name]) for row in rows], dtype=float)))
            for name in OUTPUT_COLUMNS
        }
        during_delta = metrics["during_rate_hz"] - metrics["pre_rate_hz"]
        post_delta = metrics["post_rate_hz"] - metrics["pre_rate_hz"]
        if during_delta > 0 and post_delta < 0 or during_delta < 0 and post_delta > 0:
            direction = "biphasic"
        elif during_delta > 0:
            direction = "enhancement"
        elif during_delta < 0:
            direction = "suppression"
        else:
            direction = "none"
        evidence = (
            "direct_experimental"
            if all(row["evidence_level"] == "direct_experimental" for row, weight in zip(rows, weights) if weight > 1e-9)
            else "hypothesis_only"
        )
        sources = tuple(
            sorted({str(row["source_id"]) for row, weight in zip(rows, weights) if weight > 1e-9})
        )
        return ResponseTarget(
            cell_type=self.cell_type,
            baseline_state_id=baseline_state_id,
            stimulation=point,
            metrics=metrics,
            response_direction=direction,
            evidence_level=evidence,
            source_ids=sources,
        )


def _convex_weights(coordinates: np.ndarray, point: np.ndarray) -> np.ndarray:
    if coordinates.ndim != 2 or point.shape != (coordinates.shape[1],):
        raise ResponseSurfaceError("Invalid response-surface coordinate shape")
    lower = np.min(coordinates, axis=0)
    upper = np.max(coordinates, axis=0)
    varying = upper - lower > 1e-12
    if np.any(point < lower - 1e-9) or np.any(point > upper + 1e-9):
        raise ResponseSurfaceOutOfHullError("Stimulation point is outside the response-surface convex hull")
    if not np.any(varying):
        if not np.allclose(point, coordinates[0], rtol=0.0, atol=1e-9):
            raise ResponseSurfaceOutOfHullError("Stimulation point does not match the sole supported point")
        weights = np.zeros(coordinates.shape[0], dtype=float)
        weights[0] = 1.0
        return weights
    scaled_coordinates = (coordinates[:, varying] - lower[varying]) / (upper[varying] - lower[varying])
    scaled_point = (point[varying] - lower[varying]) / (upper[varying] - lower[varying])
    equality = np.vstack([scaled_coordinates.T, np.ones(coordinates.shape[0])])
    target = np.concatenate([scaled_point, [1.0]])
    result = linprog(
        np.zeros(coordinates.shape[0]),
        A_eq=equality,
        b_eq=target,
        bounds=[(0.0, None)] * coordinates.shape[0],
        method="highs",
    )
    if not result.success or result.x is None or np.max(np.abs(equality @ result.x - target)) > 1e-7:
        raise ResponseSurfaceOutOfHullError("Stimulation point is outside the response-surface convex hull")
    weights = np.clip(result.x, 0.0, None)
    return weights / np.sum(weights)


def _load_manifest(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ResponseSurfaceError(f"Cannot load response-surface manifest: {path}") from exc
    if int(payload.get("schema_version", 0)) != 1:
        raise ResponseSurfaceError("Response-surface manifest schema_version must be 1")
    if payload.get("asset_type") not in {
        "dn_tus_response_surface",
        "dn_cell_ultrasound_response_surface",
    }:
        raise ResponseSurfaceError("Manifest asset_type must identify a DN-TUS response surface")
    return payload


def _validate_units(units: object) -> None:
    if not isinstance(units, dict):
        raise ResponseSurfaceError("Response-surface manifest requires a units mapping")
    mismatches = [name for name, expected in EXPECTED_UNITS.items() if units.get(name) != expected]
    if mismatches:
        raise ResponseSurfaceError(f"Missing or invalid response-surface units: {', '.join(mismatches)}")


def _parse_rows(
    path: Path,
    expected_cell_type: str,
    *,
    allow_empty_template: bool = False,
) -> tuple[Mapping[str, object], ...]:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = tuple(reader.fieldnames or ())
            forbidden = [name for name in fieldnames if "cell_type_gain" in name.lower()]
            if forbidden:
                raise ResponseSurfaceError("Shared cell_type_gain fields are forbidden")
            if allow_empty_template:
                first = next(reader, None)
                if first is None:
                    return ()
                raise ResponseSurfaceError(
                    "Template-format response surface contains rows but has not been normalized"
                )
            missing = [name for name in REQUIRED_COLUMNS if name not in fieldnames]
            if missing:
                raise ResponseSurfaceError(f"Missing response-surface columns: {', '.join(missing)}")
            rows = []
            for line_number, raw in enumerate(reader, start=2):
                row: dict[str, object] = dict(raw)
                if raw["cell_type"] != expected_cell_type:
                    raise ResponseSurfaceError(
                        f"Response-surface cell_type mismatch on line {line_number}: {raw['cell_type']}"
                    )
                if raw["evidence_level"] not in EVIDENCE_LEVELS:
                    raise ResponseSurfaceError(f"Invalid evidence_level on line {line_number}")
                if raw["response_direction"] not in RESPONSE_DIRECTIONS:
                    raise ResponseSurfaceError(f"Invalid response_direction on line {line_number}")
                if not raw["baseline_state_id"] or not raw["sample_id"] or not raw["source_id"]:
                    raise ResponseSurfaceError(f"Missing provenance field on line {line_number}")
                for name in (*STIMULATION_COLUMNS, "temperature_delta_c", *OUTPUT_COLUMNS):
                    try:
                        value = float(raw[name])
                    except (TypeError, ValueError) as exc:
                        raise ResponseSurfaceError(f"Non-numeric {name} on line {line_number}") from exc
                    if not math.isfinite(value):
                        raise ResponseSurfaceError(f"Non-finite {name} on line {line_number}")
                    row[name] = value
                StimulationPoint.from_mapping(row)
                if float(row["temperature_delta_c"]) < 0:
                    raise ResponseSurfaceError(f"temperature_delta_c must be non-negative on line {line_number}")
                for name in ("locking_value", "burst_fraction", "pause_fraction"):
                    if not 0 <= float(row[name]) <= 1:
                        raise ResponseSurfaceError(f"{name} must be in [0, 1] on line {line_number}")
                for name in ("pre_rate_hz", "during_rate_hz", "post_rate_hz", "isi_cv", "rebound_peak_hz", "rebound_latency_ms", "recovery_time_ms"):
                    if float(row[name]) < 0:
                        raise ResponseSurfaceError(f"{name} must be non-negative on line {line_number}")
                rows.append(row)
    except OSError as exc:
        raise ResponseSurfaceError(f"Cannot load response-surface CSV: {path}") from exc
    if not rows and not allow_empty_template:
        raise ResponseSurfaceError("Response-surface CSV must contain at least one row")
    return tuple(rows)


def load_dn_response_surface(
    cell_type: str,
    asset_path: Path | str,
    manifest_path: Path | str,
) -> ResponseSurface:
    if cell_type not in CELL_TYPES:
        raise ResponseSurfaceError(f"Unknown DN cell type: {cell_type}")
    asset = Path(asset_path).expanduser().resolve()
    manifest_file = Path(manifest_path).expanduser().resolve()
    manifest = _load_manifest(manifest_file)
    if manifest.get("cell_type") != cell_type:
        raise ResponseSurfaceError("Manifest cell_type does not match requested cell type")
    evidence_level = str(manifest.get("evidence_level", ""))
    status = str(manifest.get("status", ""))
    if evidence_level not in MANIFEST_EVIDENCE_LEVELS:
        raise ResponseSurfaceError("Manifest evidence_level is invalid")
    if status not in FORMAL_STATUSES | BLOCKED_STATUSES:
        raise ResponseSurfaceError("Manifest status is invalid")
    template_only = evidence_level == "template_only" and status in BLOCKED_STATUSES
    if not template_only:
        _validate_units(manifest.get("units"))
    observed_hash = sha256_file(asset) if asset.is_file() else None
    expected_hash = manifest.get("sha256", manifest.get("response_surface_sha256"))
    if observed_hash is None or expected_hash != observed_hash:
        raise ResponseSurfaceError("Response-surface data hash does not match manifest")
    rows = _parse_rows(asset, cell_type, allow_empty_template=template_only)
    row_evidence = {str(row["evidence_level"]) for row in rows}
    if evidence_level == "direct_experimental" and row_evidence != {"direct_experimental"}:
        raise ResponseSurfaceError("Direct-experimental manifest cannot contain hypothesis-only rows")
    source_ids = tuple(sorted({str(row["source_id"]) for row in rows}))
    declared_sources = tuple(sorted(str(value) for value in manifest.get("source_ids", [])))
    if declared_sources != source_ids:
        raise ResponseSurfaceError("Manifest source_ids do not match CSV provenance")
    return ResponseSurface(
        path=asset,
        manifest_path=manifest_file,
        cell_type=cell_type,
        status=status,
        evidence_level=evidence_level,
        rows=rows,
        source_ids=source_ids,
        sha256=observed_hash,
    )


def validate_independent_surfaces(surfaces: Iterable[ResponseSurface]) -> dict[str, ResponseSurface]:
    by_type: dict[str, ResponseSurface] = {}
    paths: set[Path] = set()
    for surface in surfaces:
        if surface.cell_type in by_type:
            raise ResponseSurfaceError(f"Duplicate response surface for {surface.cell_type}")
        if surface.path in paths:
            raise ResponseSurfaceError("DN cell types must not share the same response-surface asset")
        by_type[surface.cell_type] = surface
        paths.add(surface.path)
    missing = sorted(set(CELL_TYPES) - set(by_type))
    if missing:
        raise ResponseSurfaceError(f"Missing DN response surfaces: {', '.join(missing)}")
    return by_type
