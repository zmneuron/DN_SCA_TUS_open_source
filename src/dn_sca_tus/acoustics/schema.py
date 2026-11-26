from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


SUPPORTED_COORDINATE_UNITS = {"m": 1.0, "mm": 1e-3, "um": 1e-6, "µm": 1e-6}
SUPPORTED_AXIS_ORDERS = {"xyz", "xzy", "yxz", "yzx", "zxy", "zyx"}
SUPPORTED_EVIDENCE_LEVELS = {
    "real_imaging_kwave",
    "research_only",
    "hypothesis_only",
    "analytic_proxy",
    "synthetic_test",
}


def unit_scale(unit: str) -> float:
    try:
        return SUPPORTED_COORDINATE_UNITS[str(unit)]
    except KeyError as exc:
        raise ValueError(f"Unsupported coordinate unit: {unit!r}") from exc


def convert_coordinates(values: np.ndarray, source_unit: str, target_unit: str) -> np.ndarray:
    return np.asarray(values, dtype=float) * (unit_scale(source_unit) / unit_scale(target_unit))


@dataclass(frozen=True)
class AcousticValidationReport:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    summary: dict[str, Any] = field(default_factory=dict)

    def require_valid(self) -> None:
        if not self.valid:
            raise ValueError("Invalid acoustic field: " + "; ".join(self.errors))


@dataclass(frozen=True)
class AcousticField:
    pressure_peak_kpa: np.ndarray
    origin_xyz: np.ndarray
    spacing_xyz: np.ndarray
    coordinate_unit: str
    coordinate_system: str
    axis_order: str
    carrier_freq_hz: float
    scaffold_to_field_affine: np.ndarray
    phase_rad: np.ndarray | None = None
    evidence_level: str = "synthetic_test"
    source_path: Path | None = None
    source_sha256: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> AcousticValidationReport:
        errors: list[str] = []
        warnings: list[str] = []
        pressure = np.asarray(self.pressure_peak_kpa)
        origin = np.asarray(self.origin_xyz)
        spacing = np.asarray(self.spacing_xyz)
        affine = np.asarray(self.scaffold_to_field_affine)
        if pressure.ndim != 3 or any(size < 2 for size in pressure.shape):
            errors.append("pressure_peak_kpa must be a 3-D grid with at least two samples per axis")
        elif not np.all(np.isfinite(pressure)):
            errors.append("pressure_peak_kpa contains NaN or Inf")
        elif np.any(pressure < 0):
            errors.append("pressure_peak_kpa contains negative values")
        if self.phase_rad is not None:
            phase = np.asarray(self.phase_rad)
            if phase.shape != pressure.shape:
                errors.append("phase_rad shape must match pressure_peak_kpa")
            elif not np.all(np.isfinite(phase)):
                errors.append("phase_rad contains NaN or Inf")
        else:
            warnings.append("phase_rad is unavailable and will not be sampled")
        try:
            unit_scale(self.coordinate_unit)
        except ValueError as exc:
            errors.append(str(exc))
        if not self.coordinate_system or not str(self.coordinate_system).strip():
            errors.append("coordinate_system is required")
        if self.axis_order not in SUPPORTED_AXIS_ORDERS:
            errors.append(f"axis_order must be one of {sorted(SUPPORTED_AXIS_ORDERS)}")
        if origin.shape != (3,) or not np.all(np.isfinite(origin)):
            errors.append("origin_xyz must contain three finite values")
        if spacing.shape != (3,) or not np.all(np.isfinite(spacing)) or np.any(spacing <= 0):
            errors.append("spacing_xyz must contain three finite positive values")
        if not np.isfinite(self.carrier_freq_hz) or self.carrier_freq_hz <= 0:
            errors.append("carrier_freq_hz must be finite and positive")
        if affine.shape != (4, 4) or not np.all(np.isfinite(affine)):
            errors.append("scaffold_to_field_affine must be a finite 4x4 matrix")
        else:
            determinant = float(np.linalg.det(affine))
            if not np.isfinite(determinant) or abs(determinant) < 1e-12:
                errors.append("scaffold_to_field_affine must be invertible")
        if self.evidence_level not in SUPPORTED_EVIDENCE_LEVELS:
            errors.append(f"Unsupported field evidence_level: {self.evidence_level!r}")
        if self.source_sha256 is not None:
            digest = str(self.source_sha256).lower()
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                errors.append("source_sha256 must be a lowercase 64-character SHA-256 digest")
        safety_keys = ("temperature_rise_c", "mechanical_index", "isppa_w_cm2", "ispta_w_cm2")
        missing_safety = [key for key in safety_keys if self.metadata.get(key) is None]
        if missing_safety:
            warnings.append("missing safety metadata: " + ", ".join(missing_safety))
        summary = {
            "shape": list(pressure.shape),
            "pressure_min_kpa": float(np.min(pressure)) if pressure.size else None,
            "pressure_max_kpa": float(np.max(pressure)) if pressure.size else None,
            "phase_available": self.phase_rad is not None,
            "evidence_level": self.evidence_level,
        }
        return AcousticValidationReport(not errors, tuple(errors), tuple(warnings), summary)

    @property
    def shape_xyz(self) -> tuple[int, int, int]:
        shape_by_axis = {axis: int(self.pressure_peak_kpa.shape[index]) for index, axis in enumerate(self.axis_order)}
        return shape_by_axis["x"], shape_by_axis["y"], shape_by_axis["z"]

    @property
    def maximum_xyz(self) -> np.ndarray:
        return np.asarray(self.origin_xyz, dtype=float) + np.asarray(self.spacing_xyz, dtype=float) * (
            np.asarray(self.shape_xyz, dtype=float) - 1.0
        )


@dataclass(frozen=True)
class PressureSamples:
    pressure_peak_kpa: np.ndarray
    phase_rad: np.ndarray | None
    in_bounds: np.ndarray
    transformed_coordinates_xyz: np.ndarray
    interpolation_distance: np.ndarray
    coordinate_unit: str
    field_sha256: str | None
    provider: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        pressure = np.asarray(self.pressure_peak_kpa, dtype=float)
        return {
            "count": int(pressure.size),
            "in_bounds_count": int(np.count_nonzero(self.in_bounds)),
            "pressure_min_kpa": float(np.min(pressure)) if pressure.size else None,
            "pressure_max_kpa": float(np.max(pressure)) if pressure.size else None,
            "pressure_mean_kpa": float(np.mean(pressure)) if pressure.size else None,
            "pressure_p50_kpa": float(np.percentile(pressure, 50)) if pressure.size else None,
            "pressure_p95_kpa": float(np.percentile(pressure, 95)) if pressure.size else None,
            "phase_available": self.phase_rad is not None,
            "provider": self.provider,
            "field_sha256": self.field_sha256,
        }
