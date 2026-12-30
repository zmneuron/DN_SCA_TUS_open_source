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
