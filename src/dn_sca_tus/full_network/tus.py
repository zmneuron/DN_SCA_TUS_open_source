from __future__ import annotations

"""Route-separated ultrasound transfer functions.

The transfer is intentionally a declaration-level engineering interface until
individual acoustic fields and cellular response data are available.  It never
changes synaptic weights or disease parameters.
"""

from dataclasses import dataclass
import json
from pathlib import Path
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


@dataclass(frozen=True)
class MeasuredFieldPrior:
    """Measured probe and cross-section prior without pressure conversion."""

    center_frequency_mhz: float
    nominal_frequency_mhz: float
    xy_output_range_mv: tuple[float, float]
    xz_output_range_mv: tuple[float, float]
    skull_attenuation_factor: float
    evidence_label: str = "engineering_measured_field_prior"

    def validate(self) -> None:
        if self.center_frequency_mhz <= 0 or self.nominal_frequency_mhz <= 0:
            raise ValueError("measured frequencies must be positive")
        if len(self.xy_output_range_mv) != 2 or len(self.xz_output_range_mv) != 2:
            raise ValueError("field ranges must have two endpoints")
        if min(self.xy_output_range_mv + self.xz_output_range_mv) < 0:
            raise ValueError("field output ranges cannot be negative")
        if not 0 < self.skull_attenuation_factor <= 1:
            raise ValueError("skull attenuation factor must be in (0, 1]")


def load_measured_field_prior(receipt_path: str | Path) -> MeasuredFieldPrior:
    """Load the user-provided ultrasound receipt without inventing pressure units."""

    data = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    transducer = data["transducer"]
    field = data["measured_field_tables"]
    prior = MeasuredFieldPrior(
        center_frequency_mhz=float(transducer["measured_center_frequency_mhz"]),
        nominal_frequency_mhz=float(transducer["nominal_frequency_mhz"]),
        xy_output_range_mv=(float(field["xy_numeric_min_mV"]), float(field["xy_numeric_max_mV"])),
        xz_output_range_mv=(float(field["xz_numeric_min_mV"]), float(field["xz_numeric_max_mV"])),
        skull_attenuation_factor=float(field["skull_sheet_reported_attenuation_factor"]),
        evidence_label=str(data["evidence_label"]),
    )
    prior.validate()
    return prior


def pulse_overlap_fraction(start_ms: float, block_ms: float, exposure: AcousticExposure) -> float:
    """Return the fraction of one integration block inside a PRF duty window.

    This is an envelope calculation. The 0.48 MHz carrier is not resolved by
    the millisecond neural integrator and remains metadata for the exposure.
    """

    values = (start_ms, block_ms, exposure.pressure_pa, exposure.carrier_frequency_khz,
              exposure.pulse_repetition_hz, exposure.duty_cycle)
    if not all(float(value) == float(value) and abs(float(value)) != float("inf") for value in values):
        raise ValueError("pulse timing values must be finite")
    if start_ms < 0 or block_ms <= 0 or exposure.pressure_pa < 0 or exposure.carrier_frequency_khz <= 0:
        raise ValueError("pulse timing values are invalid")
    if exposure.pulse_repetition_hz <= 0 or not 0 < exposure.duty_cycle <= 1:
        raise ValueError("pulse repetition and duty cycle are invalid")
    period_ms = 1000.0 / exposure.pulse_repetition_hz
    on_ms = exposure.duty_cycle * period_ms
    end_ms = start_ms + block_ms
    first_cycle = int(start_ms // period_ms) - 1
    last_cycle = int(end_ms // period_ms) + 1
    overlap = 0.0
    for cycle in range(first_cycle, last_cycle + 1):
        on_start = cycle * period_ms
        on_end = on_start + on_ms
        overlap += max(0.0, min(end_ms, on_end) - max(start_ms, on_start))
    return float(min(1.0, max(0.0, overlap / block_ms)))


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
