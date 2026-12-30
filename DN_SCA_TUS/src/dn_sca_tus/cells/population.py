from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import CellParameters


POPULATION_ORDER = ("MF", "PC", "DN_E", "DN_I_local", "DN_I_NO", "IO")
POPULATION_COUNTS = {"MF": 100, "PC": 360, "DN_E": 225, "DN_I_local": 37, "DN_I_NO": 112, "IO": 112}


@dataclass
class PopulationState:
    name: str
    count: int
    parameters: CellParameters
    voltage_mv: np.ndarray
    refractory_ms: np.ndarray
    spikes: np.ndarray
    total_spikes: int = 0

    @classmethod
    def create(cls, name: str, count: int, parameters: CellParameters) -> "PopulationState":
        return cls(
            name=name,
            count=count,
            parameters=parameters,
            voltage_mv=np.full(count, parameters.e_leak_mv, dtype=float),
            refractory_ms=np.zeros(count, dtype=float),
            spikes=np.zeros(count, dtype=bool),
        )

    def step(
        self,
        dt_ms: float,
        i_ext_pa: np.ndarray,
        i_syn_outward_pa: np.ndarray,
        i_tus_outward_pa: np.ndarray,
    ) -> np.ndarray:
        if not (i_ext_pa.shape == i_syn_outward_pa.shape == i_tus_outward_pa.shape == (self.count,)):
            raise ValueError(f"current vector shape mismatch for {self.name}")
        p = self.parameters
        active = self.refractory_ms <= 0.0
        self.refractory_ms[~active] = np.maximum(0.0, self.refractory_ms[~active] - dt_ms)
        self.voltage_mv[~active] = p.reset_mv
        i_leak = p.g_leak_ns * (self.voltage_mv - p.e_leak_mv)
        net = i_ext_pa - i_leak - i_syn_outward_pa - i_tus_outward_pa
        self.voltage_mv[active] += dt_ms * net[active] / p.cm_pf
        self.spikes[:] = active & (self.voltage_mv >= p.threshold_mv)
        if np.any(self.spikes):
            self.voltage_mv[self.spikes] = p.reset_mv
            self.refractory_ms[self.spikes] = p.refractory_ms
        self.total_spikes += int(self.spikes.sum())
        return self.spikes.copy()
