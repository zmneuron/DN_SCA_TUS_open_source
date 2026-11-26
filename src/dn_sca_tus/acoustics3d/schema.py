from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


RESEARCH_EVIDENCE_LEVELS = {"hypothesis_only", "research_only"}


@dataclass(frozen=True)
class Anatomy3D:
    head: np.ndarray
    brain_mask: np.ndarray
    skull_mask: np.ndarray
    soft_tissue_mask: np.ndarray
    air_mask: np.ndarray
    dn_proxy_mask: np.ndarray
    pc_proxy_mask: np.ndarray
    affine_mm: np.ndarray
    spacing_mm: np.ndarray
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        shape = self.head.shape
        if len(shape) != 3 or any(size < 2 for size in shape):
            raise ValueError("head must be a three-dimensional volume")
        for name in (
            "brain_mask",
            "skull_mask",
            "soft_tissue_mask",
            "air_mask",
            "dn_proxy_mask",
            "pc_proxy_mask",
        ):
            mask = np.asarray(getattr(self, name))
            if mask.shape != shape or mask.dtype != np.bool_:
                raise ValueError(f"{name} must be a boolean array matching head")
        if np.asarray(self.affine_mm).shape != (4, 4):
            raise ValueError("affine_mm must be 4x4")
        spacing = np.asarray(self.spacing_mm, dtype=float)
        if spacing.shape != (3,) or np.any(~np.isfinite(spacing)) or np.any(spacing <= 0):
            raise ValueError("spacing_mm must contain three positive finite values")
        if not np.any(self.dn_proxy_mask):
            raise ValueError("dn_proxy_mask is empty")
        if not np.any(self.pc_proxy_mask):
            raise ValueError("pc_proxy_mask is empty")
        if np.any(self.dn_proxy_mask & self.pc_proxy_mask):
            raise ValueError("DN and PC proxy masks must not overlap")


@dataclass(frozen=True)
class ResearchField3D:
    pressure_peak_kpa: np.ndarray
    phase_rad: np.ndarray | None
    anatomy: Anatomy3D
    carrier_freq_hz: float
    source_pressure_kpa: float
    duty_cycle: float
    evidence_level: str
    simulation_kind: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        self.anatomy.validate()
        pressure = np.asarray(self.pressure_peak_kpa, dtype=float)
        if pressure.shape != self.anatomy.head.shape:
            raise ValueError("pressure_peak_kpa must match anatomy shape")
        if np.any(~np.isfinite(pressure)) or np.any(pressure < 0):
            raise ValueError("pressure_peak_kpa must be finite and non-negative")
        if self.phase_rad is not None:
            phase = np.asarray(self.phase_rad, dtype=float)
            if phase.shape != pressure.shape or np.any(~np.isfinite(phase)):
                raise ValueError("phase_rad must be finite and match pressure shape")
        if not np.isfinite(self.carrier_freq_hz) or self.carrier_freq_hz <= 0:
            raise ValueError("carrier_freq_hz must be positive")
        if not np.isfinite(self.source_pressure_kpa) or self.source_pressure_kpa <= 0:
            raise ValueError("source_pressure_kpa must be positive")
        if not np.isfinite(self.duty_cycle) or not 0 <= self.duty_cycle <= 1:
            raise ValueError("duty_cycle must be between zero and one")
        if self.evidence_level not in RESEARCH_EVIDENCE_LEVELS:
            raise ValueError("3D proxy assets cannot be marked formal")
        if self.simulation_kind not in {"deterministic_fixture", "kwave_python_cpu"}:
            raise ValueError("unsupported simulation_kind")


@dataclass(frozen=True)
class FieldAudit3D:
    passed_research_gates: bool
    eligible_for_formal_use: bool
    failures: tuple[str, ...]
    warnings: tuple[str, ...]
    metrics: dict[str, Any]


@dataclass(frozen=True)
class ConvergenceAudit3D:
    passed: bool
    comparisons: tuple[dict[str, Any], ...]
    failures: tuple[str, ...]

