"""Reference conductance-LIF integrator for the blocked canonical backend path.

This module is a mathematical reference implementation.  It is independent
of the C network runner and does not claim that the current production ABI can
consume these conductances.  All values use pF, nS, mV, pA and ms, with
``nS * mV == pA``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np


class ReferenceIntegratorError(ValueError):
    """Raised for invalid reference-integrator units or traces."""


@dataclass(frozen=True)
class LIFConductanceParameters:
    capacitance_pf: float
    leak_conductance_ns: float
    leak_reversal_mv: float
    fast_reversal_mv: float = 0.0
    potassium_reversal_mv: float = -80.0
    gaba_tonic_reversal_mv: float = -80.0

    def validate(self) -> None:
        for name in ("capacitance_pf", "leak_conductance_ns"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ReferenceIntegratorError(f"{name} must be numeric")
            if not math.isfinite(float(value)) or float(value) <= 0.0:
                raise ReferenceIntegratorError(f"{name} must be finite and positive")
        for name in (
            "leak_reversal_mv", "fast_reversal_mv", "potassium_reversal_mv",
            "gaba_tonic_reversal_mv",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ReferenceIntegratorError(f"{name} must be finite numeric")


@dataclass(frozen=True)
class LIFConductances:
    fast_ns: float = 0.0
    potassium_ns: float = 0.0
    gaba_tonic_ns: float = 0.0

    def validate(self) -> None:
        for name in ("fast_ns", "potassium_ns", "gaba_tonic_ns"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ReferenceIntegratorError(f"{name} must be numeric")
            if not math.isfinite(float(value)) or float(value) < 0.0:
                raise ReferenceIntegratorError(f"{name} must be finite and non-negative")


def _check_voltage_and_dt(voltage_mv: float, dt_ms: float) -> None:
    if isinstance(voltage_mv, bool) or not isinstance(voltage_mv, (int, float)) or not math.isfinite(float(voltage_mv)):
        raise ReferenceIntegratorError("voltage_mv must be finite numeric")
    if isinstance(dt_ms, bool) or not isinstance(dt_ms, (int, float)) or not math.isfinite(float(dt_ms)) or float(dt_ms) <= 0.0:
        raise ReferenceIntegratorError("dt_ms must be finite and positive")


def _total_conductance_and_reversal_current(
    parameters: LIFConductanceParameters,
    conductances: LIFConductances,
    external_current_pa: float,
) -> tuple[float, float]:
    if isinstance(external_current_pa, bool) or not isinstance(external_current_pa, (int, float)) or not math.isfinite(float(external_current_pa)):
        raise ReferenceIntegratorError("external_current_pa must be finite numeric")
    g_total = (
        parameters.leak_conductance_ns
        + conductances.fast_ns
        + conductances.potassium_ns
        + conductances.gaba_tonic_ns
    )
    reversal_current = (
        parameters.leak_conductance_ns * parameters.leak_reversal_mv
        + conductances.fast_ns * parameters.fast_reversal_mv
        + conductances.potassium_ns * parameters.potassium_reversal_mv
        + conductances.gaba_tonic_ns * parameters.gaba_tonic_reversal_mv
        + float(external_current_pa)
    )
    return g_total, reversal_current


def exact_lif_step(
    voltage_mv: float,
    parameters: LIFConductanceParameters,
    conductances: LIFConductances,
    *,
    dt_ms: float,
    external_current_pa: float = 0.0,
) -> float:
    """Advance one constant-conductance interval with the exact LIF solution."""

    parameters.validate()
    conductances.validate()
    _check_voltage_and_dt(voltage_mv, dt_ms)
    total_g, reversal_current = _total_conductance_and_reversal_current(
        parameters, conductances, external_current_pa
    )
    tau_ms = parameters.capacitance_pf / total_g
    equilibrium_mv = reversal_current / total_g
    return float(equilibrium_mv + (float(voltage_mv) - equilibrium_mv) * math.exp(-float(dt_ms) / tau_ms))


def euler_lif_step(
    voltage_mv: float,
    parameters: LIFConductanceParameters,
    conductances: LIFConductances,
    *,
    dt_ms: float,
    external_current_pa: float = 0.0,
) -> float:
    """Advance one interval with explicit Euler for solver comparison."""

    parameters.validate()
    conductances.validate()
    _check_voltage_and_dt(voltage_mv, dt_ms)
    total_g, reversal_current = _total_conductance_and_reversal_current(
        parameters, conductances, external_current_pa
    )
    derivative_mv_per_ms = (reversal_current - total_g * float(voltage_mv)) / parameters.capacitance_pf
    return float(voltage_mv) + float(dt_ms) * derivative_mv_per_ms


def integrate_conductance_trace(
    initial_voltage_mv: float,
    parameters: LIFConductanceParameters,
    fast_ns: Iterable[float],
    potassium_ns: Iterable[float],
    gaba_tonic_ns: Iterable[float],
    *,
    dt_ms: float,
    external_current_pa: Iterable[float] | None = None,
    solver: str = "exponential",
) -> np.ndarray:
    """Integrate independent conductance traces without any network side effects."""

    parameters.validate()
    _check_voltage_and_dt(initial_voltage_mv, dt_ms)
    arrays = [np.asarray(tuple(trace), dtype=float) for trace in (fast_ns, potassium_ns, gaba_tonic_ns)]
    if any(array.ndim != 1 for array in arrays) or len({array.size for array in arrays}) != 1:
        raise ReferenceIntegratorError("conductance traces must be one-dimensional and equal length")
    if any(not np.all(np.isfinite(array)) or np.any(array < 0.0) for array in arrays):
        raise ReferenceIntegratorError("conductance traces must be finite and non-negative")
    if external_current_pa is None:
        currents = np.zeros(arrays[0].size, dtype=float)
    else:
        currents = np.asarray(tuple(external_current_pa), dtype=float)
        if currents.ndim != 1 or currents.size != arrays[0].size or not np.all(np.isfinite(currents)):
            raise ReferenceIntegratorError("external_current_pa must match trace length and be finite")
    if solver not in {"exponential", "euler"}:
        raise ReferenceIntegratorError("solver must be exponential or euler")
    voltage = np.empty(arrays[0].size + 1, dtype=float)
    voltage[0] = float(initial_voltage_mv)
    for index in range(arrays[0].size):
        conductance = LIFConductances(
            fast_ns=float(arrays[0][index]),
            potassium_ns=float(arrays[1][index]),
            gaba_tonic_ns=float(arrays[2][index]),
        )
        step = exact_lif_step if solver == "exponential" else euler_lif_step
        voltage[index + 1] = step(
            voltage[index], parameters, conductance, dt_ms=dt_ms,
            external_current_pa=float(currents[index]),
        )
    return voltage


__all__ = [
    "LIFConductanceParameters",
    "LIFConductances",
    "ReferenceIntegratorError",
    "euler_lif_step",
    "exact_lif_step",
    "integrate_conductance_trace",
]
