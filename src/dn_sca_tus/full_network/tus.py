from __future__ import annotations

"""Route-separated ultrasound transfer functions.

The transfer is intentionally a declaration-level engineering interface until
individual acoustic fields and cellular response data are available.  It never
changes synaptic weights or disease parameters.
"""

from dataclasses import dataclass
from typing import Mapping

from .spec import TUS_ROUTES, TUSSpec


@dataclass(frozen=True)
class AcousticExposure:
    route: str
    pressure_pa: float
    carrier_frequency_khz: float
    pulse_repetition_hz: float
    duty_cycle: float
    target_population: str


@dataclass(frozen=True)
class TransferOutput:
    route: str
    population_currents_pa: Mapping[str, float]
    population_conductances_ns: Mapping[str, float]
    evidence_tier: str


def apply_transfer(spec: TUSSpec, exposure: AcousticExposure | None, populations: Mapping[str, int]) -> TransferOutput:
    if spec.route not in TUS_ROUTES:
        raise ValueError(f"unknown TUS route: {spec.route}")
    if spec.route == "sham":
        return TransferOutput(spec.route, {}, {}, spec.evidence_tier)
    if exposure is None:
        raise ValueError(f"route {spec.route} requires an acoustic exposure")
    if exposure.route != spec.route or exposure.target_population not in populations:
        raise ValueError("exposure route or target population does not match the TUS specification")
    if exposure.pressure_pa < 0 or exposure.carrier_frequency_khz <= 0 or exposure.pulse_repetition_hz <= 0:
        raise ValueError("invalid acoustic exposure")
    if not 0 < exposure.duty_cycle <= 1:
        raise ValueError("duty_cycle must be in (0, 1]")
    # No biological gain is assumed here.  The unit transfer is a placeholder
    # that carries the measured exposure into the model without changing graph
    # weights.  Calibration will replace this with a fitted cell-type response.
    return TransferOutput(
        spec.route,
        {exposure.target_population: 0.0},
        {exposure.target_population: 0.0},
        spec.evidence_tier,
    )
