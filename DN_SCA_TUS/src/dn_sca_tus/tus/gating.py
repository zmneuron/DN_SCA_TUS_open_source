from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GateParameters:
    gbar_ns: float
    e_rev_mv: float
    k_q: float
    hill_n: float
    tau_on_ms: float
    tau_off_ms: float

    def __post_init__(self) -> None:
        if self.gbar_ns < 0 or self.k_q <= 0 or self.hill_n <= 0 or self.tau_on_ms <= 0 or self.tau_off_ms <= 0:
            raise ValueError("invalid mechanosensitive gate parameters")


class HillGate:
    def __init__(self, parameters: GateParameters) -> None:
        self.parameters = parameters
        self.open_fraction = 0.0

    def reset(self) -> None:
        self.open_fraction = 0.0

    def steady_state(self, q: float) -> float:
        value = max(0.0, float(q))
        p = self.parameters
        numerator = value ** p.hill_n
        denominator = p.k_q ** p.hill_n + numerator
        return 0.0 if denominator == 0.0 else numerator / denominator

    def update(self, q: float, dt_ms: float) -> float:
        if dt_ms <= 0:
            raise ValueError("dt_ms must be positive")
        target = self.steady_state(q)
        tau = self.parameters.tau_on_ms if target >= self.open_fraction else self.parameters.tau_off_ms
        self.open_fraction += (target - self.open_fraction) * (1.0 - math.exp(-dt_ms / tau))
        self.open_fraction = min(1.0, max(0.0, self.open_fraction))
        return self.open_fraction


@dataclass(frozen=True)
class TUSCurrents:
    cat_pa: float
    potassium_pa: float

    @property
    def total_pa(self) -> float:
        return self.cat_pa + self.potassium_pa


class ConductanceBackend:
    """Convert gate state and Vm into signed outward membrane currents."""

    def __init__(self, cat: GateParameters, potassium: GateParameters) -> None:
        self.cat = HillGate(cat)
        self.potassium = HillGate(potassium)

    def reset(self) -> None:
        self.cat.reset()
        self.potassium.reset()

    def step(self, q: float, voltage_mv: float, dt_ms: float) -> TUSCurrents:
        x_cat = self.cat.update(q, dt_ms)
        x_k = self.potassium.update(q, dt_ms)
        cat_pa = self.cat.parameters.gbar_ns * x_cat * (float(voltage_mv) - self.cat.parameters.e_rev_mv)
        potassium_pa = self.potassium.parameters.gbar_ns * x_k * (float(voltage_mv) - self.potassium.parameters.e_rev_mv)
        return TUSCurrents(cat_pa=cat_pa, potassium_pa=potassium_pa)
