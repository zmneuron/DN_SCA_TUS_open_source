"""Reference conductance-based point-cell equations used by the isolated model.

The implementation intentionally exposes a small interface. Values in the first
release are configuration assumptions unless the evidence table says otherwise.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CellParameters:
    population: str
    cm_pf: float
    rin_mohm: float
    e_leak_mv: float = -65.0
    threshold_mv: float = -50.0
    reset_mv: float = -60.0
    refractory_ms: float = 2.0

    def __post_init__(self) -> None:
        for name in ("cm_pf", "rin_mohm", "refractory_ms"):
            value = float(getattr(self, name))
            if value <= 0:
                raise ValueError(f"{name} must be positive")
        if self.threshold_mv <= self.reset_mv:
            raise ValueError("threshold_mv must exceed reset_mv")

    @property
    def g_leak_ns(self) -> float:
        # nS = 1000 / MOhm. This keeps the pF, mV, nS, ms, pA convention.
        return 1000.0 / self.rin_mohm

    @property
    def tau_m_ms(self) -> float:
        # pF / nS = ms.
        return self.cm_pf / self.g_leak_ns

    def validate_passive_identity(self, tolerance: float = 1e-12) -> None:
        expected = self.rin_mohm * self.cm_pf / 1000.0
        if abs(self.tau_m_ms - expected) > tolerance:
            raise ValueError("passive RC identity tau=Cm/gL is inconsistent")


@dataclass
class CellState:
    v_mv: float = -65.0
    refractory_remaining_ms: float = 0.0


class ConductancePointCell:
    """A deterministic current-balance LIF reference cell.

    ``i_outward_pa`` follows the project convention. Positive outward current
    is subtracted from the membrane drive. Synaptic and TUS currents are passed
    separately so their signs can be audited in tests.
    """

    def __init__(self, parameters: CellParameters, initial_v_mv: float | None = None) -> None:
        parameters.validate_passive_identity()
        self.parameters = parameters
        self.state = CellState(
            v_mv=parameters.e_leak_mv if initial_v_mv is None else float(initial_v_mv)
        )

    def step(
        self,
        dt_ms: float,
        *,
        i_ext_pa: float = 0.0,
        i_syn_outward_pa: float = 0.0,
        i_tus_outward_pa: float = 0.0,
    ) -> bool:
        if dt_ms <= 0:
            raise ValueError("dt_ms must be positive")
        p = self.parameters
        if self.state.refractory_remaining_ms > 0.0:
            self.state.refractory_remaining_ms = max(
                0.0, self.state.refractory_remaining_ms - dt_ms
            )
            self.state.v_mv = p.reset_mv
            return False
        i_leak_pa = p.g_leak_ns * (self.state.v_mv - p.e_leak_mv)
        net_inward_pa = float(i_ext_pa) - float(i_leak_pa) - float(i_syn_outward_pa) - float(i_tus_outward_pa)
        self.state.v_mv += dt_ms * net_inward_pa / p.cm_pf
        if self.state.v_mv >= p.threshold_mv:
            self.state.v_mv = p.reset_mv
            self.state.refractory_remaining_ms = p.refractory_ms
            return True
        return False
