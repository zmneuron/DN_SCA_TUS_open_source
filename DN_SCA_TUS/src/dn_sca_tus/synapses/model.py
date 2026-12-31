from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SynapseParameters:
    pc_to_dn_weight_ns: float = 0.35
    mf_to_dn_e_weight_ns: float = 0.12
    dn_e_to_io_weight_ns: float = 0.08
    dn_i_no_to_io_weight_ns: float = 0.20
    local_inhibition_weight_ns: float = 0.10
    tau_exc_ms: float = 4.0
    tau_inh_ms: float = 8.0

    def __post_init__(self) -> None:
        for field in self.__dataclass_fields__:
            value = float(getattr(self, field))
            if value <= 0.0:
                raise ValueError(f"{field} must be positive")


class ExponentialConductance:
    def __init__(self, count: int, tau_ms: float) -> None:
        if count <= 0 or tau_ms <= 0:
            raise ValueError("count and tau_ms must be positive")
        self.values_ns = np.zeros(count, dtype=float)
        self.tau_ms = float(tau_ms)

    def decay_and_add(self, dt_ms: float, increments_ns: np.ndarray) -> np.ndarray:
        if increments_ns.shape != self.values_ns.shape:
            raise ValueError("conductance increment shape mismatch")
        self.values_ns *= np.exp(-dt_ms / self.tau_ms)
        self.values_ns += increments_ns
        return self.values_ns.copy()


def outward_current_pa(conductance_ns: np.ndarray, voltage_mv: np.ndarray, reversal_mv: float) -> np.ndarray:
    """Return outward current in pA because nS*mV equals pA."""
    if conductance_ns.shape != voltage_mv.shape:
        raise ValueError("conductance and voltage shape mismatch")
    return conductance_ns * (voltage_mv - float(reversal_mv))


@dataclass
class TsodyksShortTermPlasticity:
    """One-resource short-term plasticity state for a single synapse."""

    utilization: float = 0.2
    recovery_tau_ms: float = 800.0
    facilitation_tau_ms: float = 0.0
    available: float = 1.0
    effective_utilization: float | None = None
    last_time_ms: float | None = None

    def __post_init__(self) -> None:
        if not 0.0 < self.utilization <= 1.0:
            raise ValueError("utilization must be within (0, 1]")
        if self.recovery_tau_ms <= 0.0:
            raise ValueError("recovery_tau_ms must be positive")
        if self.facilitation_tau_ms < 0.0:
            raise ValueError("facilitation_tau_ms cannot be negative")
        self.available = min(1.0, max(0.0, float(self.available)))
        if self.effective_utilization is None:
            self.effective_utilization = float(self.utilization)

    def release(self, time_ms: float) -> float:
        now = float(time_ms)
        if self.last_time_ms is not None:
            elapsed = max(0.0, now - self.last_time_ms)
            self.available = 1.0 - (1.0 - self.available) * np.exp(-elapsed / self.recovery_tau_ms)
            if self.facilitation_tau_ms > 0.0:
                self.effective_utilization = self.utilization + (
                    float(self.effective_utilization) - self.utilization
                ) * np.exp(-elapsed / self.facilitation_tau_ms)
        utilization = min(1.0, max(0.0, float(self.effective_utilization)))
        released = utilization * self.available
        self.available -= released
        if self.facilitation_tau_ms > 0.0:
            self.effective_utilization = min(1.0, utilization + self.utilization * (1.0 - utilization))
        self.last_time_ms = now
        return float(released)

    def reset(self) -> None:
        self.available = 1.0
        self.effective_utilization = float(self.utilization)
        self.last_time_ms = None
