"""Reference equations for mechanistic dentate-nucleus ultrasound inputs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable


@dataclass(frozen=True)
class MechanisticConductances:
    """Instantaneous conductances in nS supplied to the NESTML candidate."""

    fast_ns: float = 0.0
    potassium_ns: float = 0.0
    gaba_tonic_ns: float = 0.0

    def __post_init__(self) -> None:
        for name, value in (
            ("fast_ns", self.fast_ns),
            ("potassium_ns", self.potassium_ns),
            ("gaba_tonic_ns", self.gaba_tonic_ns),
        ):
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class MechanisticReversals:
    """Reversal potentials in mV matching the NESTML defaults."""

    fast_mv: float = 0.0
    potassium_mv: float = -80.0
    gaba_tonic_mv: float = -80.0

    def __post_init__(self) -> None:
        for name, value in (
            ("fast_mv", self.fast_mv),
            ("potassium_mv", self.potassium_mv),
            ("gaba_tonic_mv", self.gaba_tonic_mv),
        ):
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")


@dataclass(frozen=True)
class MechanisticCurrents:
    """Mechanistic currents in pA using the NESTML ``E_rev - V_m`` sign."""

    fast_pa: float
    potassium_pa: float
    gaba_tonic_pa: float

    @property
    def total_pa(self) -> float:
        return self.fast_pa + self.potassium_pa + self.gaba_tonic_pa


def conductance_current_pa(conductance_ns: float, reversal_mv: float, membrane_mv: float) -> float:
    """Return current in pA; numerically ``nS * mV == pA``."""

    values = (conductance_ns, reversal_mv, membrane_mv)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Conductance-current inputs must be finite")
    if conductance_ns < 0.0:
        raise ValueError("Conductance must be non-negative")
    return conductance_ns * (reversal_mv - membrane_mv)


def mechanistic_currents(
    membrane_mv: float,
    conductances: MechanisticConductances = MechanisticConductances(),
    reversals: MechanisticReversals = MechanisticReversals(),
) -> MechanisticCurrents:
    """Evaluate the three DN-TUS currents exactly as in the NESTML model."""

    return MechanisticCurrents(
        fast_pa=conductance_current_pa(conductances.fast_ns, reversals.fast_mv, membrane_mv),
        potassium_pa=conductance_current_pa(
            conductances.potassium_ns, reversals.potassium_mv, membrane_mv
        ),
        gaba_tonic_pa=conductance_current_pa(
            conductances.gaba_tonic_ns, reversals.gaba_tonic_mv, membrane_mv
        ),
    )


def legacy_membrane_derivative_mv_per_ms(
    *,
    membrane_mv: float,
    leak_mv: float,
    tau_m_ms: float,
    capacitance_pf: float,
    current_terms_pa: Iterable[float],
) -> float:
    """Reference form of the historical enhanced-EGLIF-Ca voltage equation."""

    currents = tuple(float(value) for value in current_terms_pa)
    values = (membrane_mv, leak_mv, tau_m_ms, capacitance_pf, *currents)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Membrane-equation inputs must be finite")
    if tau_m_ms <= 0.0 or capacitance_pf <= 0.0:
        raise ValueError("tau_m_ms and capacitance_pf must be positive")
    return -(membrane_mv - leak_mv) / tau_m_ms + sum(currents) / capacitance_pf


def mechanistic_membrane_derivative_mv_per_ms(
    *,
    membrane_mv: float,
    leak_mv: float,
    tau_m_ms: float,
    capacitance_pf: float,
    current_terms_pa: Iterable[float],
    conductances: MechanisticConductances = MechanisticConductances(),
    reversals: MechanisticReversals = MechanisticReversals(),
) -> float:
    """Extend the legacy derivative by the three mechanistic conductances."""

    currents = mechanistic_currents(membrane_mv, conductances, reversals)
    return legacy_membrane_derivative_mv_per_ms(
        membrane_mv=membrane_mv,
        leak_mv=leak_mv,
        tau_m_ms=tau_m_ms,
        capacitance_pf=capacitance_pf,
        current_terms_pa=(*tuple(current_terms_pa), currents.total_pa),
    )


def validate_zero_input_equivalence(
    membrane_samples_mv: Iterable[float] = (-100.0, -80.0, -70.0, -60.0, -40.0, 0.0),
) -> None:
    """Fail unless zero conductance gives exact legacy-equation equivalence."""

    baseline_terms = (120.0, 0.0, -15.0, 8.0, 4.0, -2.0, 1.0, -3.0)
    for membrane_mv in membrane_samples_mv:
        currents = mechanistic_currents(membrane_mv)
        if currents != MechanisticCurrents(0.0, 0.0, 0.0):
            raise AssertionError("Zero conductance produced a non-zero mechanistic current")
        legacy = legacy_membrane_derivative_mv_per_ms(
            membrane_mv=membrane_mv,
            leak_mv=-70.6,
            tau_m_ms=30.0,
            capacitance_pf=281.0,
            current_terms_pa=baseline_terms,
        )
        candidate = mechanistic_membrane_derivative_mv_per_ms(
            membrane_mv=membrane_mv,
            leak_mv=-70.6,
            tau_m_ms=30.0,
            capacitance_pf=281.0,
            current_terms_pa=baseline_terms,
        )
        if candidate != legacy:
            raise AssertionError("Zero-input mechanistic derivative differs from the legacy equation")
