from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping

import numpy as np


@dataclass(frozen=True)
class GateParameters:
    gbar_ns: float
    e_rev_mv: float
    k_q: float
    hill_n: float
    tau_on_ms: float
    tau_off_ms: float
    sigma_half_mN_m: float | None = None
    evidence_grade: str = "D"

    def __post_init__(self) -> None:
        values = (self.gbar_ns, self.e_rev_mv, self.k_q, self.hill_n, self.tau_on_ms, self.tau_off_ms)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("mechanosensitive gate parameters must be finite")
        if self.gbar_ns < 0 or self.k_q <= 0 or self.hill_n <= 0 or self.tau_on_ms <= 0 or self.tau_off_ms <= 0:
            raise ValueError("invalid mechanosensitive gate parameters")
        if self.sigma_half_mN_m is not None and (not math.isfinite(self.sigma_half_mN_m) or self.sigma_half_mN_m <= 0):
            raise ValueError("sigma_half_mN_m must be positive when supplied")
        if self.evidence_grade not in {"A", "B", "C", "D", "MISSING"}:
            raise ValueError("invalid evidence grade")


class HillGate:
    def __init__(self, parameters: GateParameters, count: int = 1) -> None:
        if count <= 0:
            raise ValueError("count must be positive")
        self.parameters = parameters
        self.open_fraction = np.zeros(count, dtype=float)

    def reset(self) -> None:
        self.open_fraction[:] = 0.0

    def steady_state(self, q: float | np.ndarray) -> np.ndarray:
        values = np.maximum(0.0, np.asarray(q, dtype=float))
        p = self.parameters
        numerator = values ** p.hill_n
        denominator = p.k_q ** p.hill_n + numerator
        return np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator != 0.0)

    def update(self, q: float | np.ndarray, dt_ms: float) -> np.ndarray:
        if dt_ms <= 0:
            raise ValueError("dt_ms must be positive")
        target = self.steady_state(q)
        if target.ndim == 0:
            target = np.full_like(self.open_fraction, float(target))
        if target.shape != self.open_fraction.shape:
            raise ValueError("gate q vector shape mismatch")
        tau = np.where(target >= self.open_fraction, self.parameters.tau_on_ms, self.parameters.tau_off_ms)
        self.open_fraction += (target - self.open_fraction) * (1.0 - np.exp(-dt_ms / tau))
        self.open_fraction[:] = np.clip(self.open_fraction, 0.0, 1.0)
        return self.open_fraction.copy()


@dataclass(frozen=True)
class TUSCurrents:
    cat_pa: np.ndarray | float
    potassium_pa: np.ndarray | float

    @property
    def total_pa(self) -> np.ndarray | float:
        return np.asarray(self.cat_pa) + np.asarray(self.potassium_pa)


class ConductanceBackend:
    """Single formal gate/current implementation used by every network path."""

    def __init__(self, cat: GateParameters, potassium: GateParameters, count: int = 1) -> None:
        self.cat = HillGate(cat, count=count)
        self.potassium = HillGate(potassium, count=count)

    def reset(self) -> None:
        self.cat.reset()
        self.potassium.reset()

    def step_vector(
        self,
        q: np.ndarray,
        voltage_mv: np.ndarray,
        dt_ms: float,
        *,
        channel_mode: str = "both",
    ) -> tuple[TUSCurrents, np.ndarray, np.ndarray]:
        if channel_mode not in {"both", "cat-only", "K-only", "off"}:
            raise ValueError("invalid channel_mode")
        if channel_mode == "off":
            zeros = np.zeros_like(voltage_mv, dtype=float)
            return TUSCurrents(zeros, zeros), self.cat.open_fraction.copy(), self.potassium.open_fraction.copy()
        x_cat = self.cat.update(q, dt_ms)
        x_k = self.potassium.update(q, dt_ms)
        cat_pa = self.cat.parameters.gbar_ns * x_cat * (voltage_mv - self.cat.parameters.e_rev_mv)
        potassium_pa = self.potassium.parameters.gbar_ns * x_k * (voltage_mv - self.potassium.parameters.e_rev_mv)
        if channel_mode == "cat-only":
            potassium_pa[:] = 0.0
        elif channel_mode == "K-only":
            cat_pa[:] = 0.0
        return TUSCurrents(cat_pa, potassium_pa), x_cat, x_k

    def step(self, q: float, voltage_mv: float, dt_ms: float) -> TUSCurrents:
        voltage = np.asarray([float(voltage_mv)], dtype=float)
        currents, _, _ = self.step_vector(np.asarray([float(q)], dtype=float), voltage, dt_ms)
        return TUSCurrents(float(np.asarray(currents.cat_pa)[0]), float(np.asarray(currents.potassium_pa)[0]))
