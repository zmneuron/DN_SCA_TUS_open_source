from __future__ import annotations

"""Fail-closed acoustic-field input contract.

Coordinates and pressure are canonicalized at the boundary.  A field can be
used for visualization or synthetic testing without being eligible for a
targeting claim.  The decision is a format and declaration gate. It requires
mouse-specific geometry, calibration metadata and an animal-confirmatory
evidence label, but it cannot verify an external hydrophone file or receipt.
"""

from dataclasses import dataclass
from typing import Mapping, Optional, Tuple

import numpy as np

from .data import EVIDENCE_LABELS


@dataclass(frozen=True)
class TargetingDecision:
    ready: bool
    reasons: Tuple[str, ...]


@dataclass(frozen=True)
class AcousticField:
    coordinates_mm: np.ndarray
    pressure_pa: np.ndarray
    target_mask: np.ndarray
    registration_matrix: np.ndarray
    metadata: Mapping[str, object]
    evidence_label: str = "engineering"

    def validate(self) -> None:
        coordinates = np.asarray(self.coordinates_mm, dtype=float)
        pressure = np.asarray(self.pressure_pa, dtype=float)
        raw_mask = np.asarray(self.target_mask)
        if np.issubdtype(raw_mask.dtype, np.number) and not np.all(np.isfinite(raw_mask)):
            raise ValueError("target_mask must not contain non-finite values")
        mask = raw_mask.astype(bool)
        matrix = np.asarray(self.registration_matrix, dtype=float)
        if coordinates.ndim != 2 or coordinates.shape[1] != 3:
            raise ValueError("coordinates_mm must have shape (N, 3)")
        if pressure.ndim != 1 or pressure.shape[0] != coordinates.shape[0]:
            raise ValueError("pressure_pa must have shape (N,)")
        if mask.ndim != 1 or mask.shape[0] != coordinates.shape[0]:
            raise ValueError("target_mask must have shape (N,)")
        if matrix.shape != (4, 4) or not np.all(np.isfinite(matrix)):
            raise ValueError("registration_matrix must be a finite 4x4 matrix")
        if abs(float(np.linalg.det(matrix))) < 1e-12:
            raise ValueError("registration_matrix must be invertible")
        if not np.all(np.isfinite(coordinates)) or not np.all(np.isfinite(pressure)):
            raise ValueError("coordinates and pressure must be finite")
        if np.any(pressure < 0):
            raise ValueError("pressure_pa cannot be negative")
        if self.evidence_label not in EVIDENCE_LABELS:
            raise ValueError(f"unknown evidence_label: {self.evidence_label}")
        required = {"coordinate_unit", "pressure_unit", "calibration_id", "calibration_sha256", "mouse_geometry_id", "calibrated", "mouse_specific"}
        missing = sorted(required - set(self.metadata))
        if missing:
            raise ValueError("acoustic metadata missing: " + ", ".join(missing))
        if self.metadata["coordinate_unit"] != "mm":
            raise ValueError("coordinates must be declared in millimetres")
        if self.metadata["pressure_unit"] != "Pa":
            raise ValueError("pressure must be declared in pascals")
        digest = self.metadata["calibration_sha256"]
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdefABCDEF" for character in digest)
        ):
            raise ValueError("calibration_sha256 must be a 64-character digest")

    def targeting_decision(self) -> TargetingDecision:
        reasons = []
        try:
            self.validate()
        except ValueError as exc:
            return TargetingDecision(False, (str(exc),))
        if not bool(self.metadata["calibrated"]):
            reasons.append("field is not acoustically calibrated")
        if not bool(self.metadata["mouse_specific"]):
            reasons.append("field is not based on mouse-specific geometry")
        if not np.any(np.asarray(self.target_mask, dtype=bool)):
            reasons.append("target mask is empty")
        if self.evidence_label != "animal-confirmatory":
            reasons.append("evidence label is not animal-confirmatory")
        return TargetingDecision(not reasons, tuple(reasons))

    def require_targeting_ready(self) -> None:
        decision = self.targeting_decision()
        if not decision.ready:
            raise RuntimeError("targeting conclusion blocked: " + "; ".join(decision.reasons))
