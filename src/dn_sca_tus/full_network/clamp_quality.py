"""Fail-closed voltage-clamp quality metadata for future EPSC/IPSC imports.

Replay preserves signed pA samples and does not silently correct them. This
module records the measurements required before a real waveform can be used
for mechanism calibration. Synthetic fixtures may omit the record, while
non-synthetic common-axis construction requires a passing record per component.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Mapping


@dataclass(frozen=True)
class ClampQuality:
    holding_potential_mV: float
    liquid_junction_mV: float
    series_resistance_MOhm: float
    series_resistance_compensation_fraction: float
    temperature_C: float
    quality_label: str = "pass"
    correction_convention: str = "raw_minus_liquid_junction"
    seal_resistance_GOhm: float | None = None

    def validate(self) -> None:
        values = (
            self.holding_potential_mV,
            self.liquid_junction_mV,
            self.series_resistance_MOhm,
            self.series_resistance_compensation_fraction,
            self.temperature_C,
        )
        if any(isinstance(value, bool) or not math.isfinite(float(value)) for value in values):
            raise ValueError("clamp quality values must be finite")
        if self.series_resistance_MOhm <= 0:
            raise ValueError("series_resistance_MOhm must be positive")
        if not 0 <= self.series_resistance_compensation_fraction < 1:
            raise ValueError("series_resistance_compensation_fraction must be in [0,1)")
        if not -10 <= self.temperature_C <= 45:
            raise ValueError("temperature_C is outside the declared recording range")
        if self.quality_label not in {"pass", "review", "reject"}:
            raise ValueError("quality_label must be pass, review or reject")
        if self.correction_convention not in {"raw_minus_liquid_junction", "raw_plus_liquid_junction"}:
            raise ValueError("unknown liquid-junction correction convention")
        if self.seal_resistance_GOhm is not None and (
            isinstance(self.seal_resistance_GOhm, bool)
            or not math.isfinite(float(self.seal_resistance_GOhm))
            or self.seal_resistance_GOhm <= 0
        ):
            raise ValueError("seal_resistance_GOhm must be positive when supplied")

    @property
    def corrected_holding_potential_mV(self) -> float:
        self.validate()
        if self.correction_convention == "raw_minus_liquid_junction":
            return float(self.holding_potential_mV - self.liquid_junction_mV)
        return float(self.holding_potential_mV + self.liquid_junction_mV)

    def receipt(self) -> dict[str, object]:
        self.validate()
        return {
            "schema": "voltage-clamp-quality/1",
            **asdict(self),
            "corrected_holding_potential_mV": self.corrected_holding_potential_mV,
            "series_resistance_unit": "MOhm",
            "liquid_junction_unit": "mV",
            "temperature_unit": "C",
        }

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "ClampQuality":
        if not isinstance(value, Mapping):
            raise ValueError("clamp quality must be a mapping")
        allowed = {
            "holding_potential_mV", "liquid_junction_mV", "series_resistance_MOhm",
            "series_resistance_compensation_fraction", "temperature_C", "quality_label",
            "correction_convention", "seal_resistance_GOhm",
        }
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown clamp quality fields: {sorted(unknown)}")
        required = {
            "holding_potential_mV", "liquid_junction_mV", "series_resistance_MOhm",
            "series_resistance_compensation_fraction", "temperature_C",
        }
        missing = required - set(value)
        if missing:
            raise ValueError(f"missing clamp quality fields: {sorted(missing)}")
        result = cls(**{key: value[key] for key in value if key in allowed})
        result.validate()
        return result


def require_clamp_quality(
    value: ClampQuality | Mapping[str, object], *, expected_holding_mV: float | None = None
) -> dict[str, object]:
    """Require a passing record before non-synthetic calibration."""

    quality = value if isinstance(value, ClampQuality) else ClampQuality.from_mapping(value)
    quality.validate()
    if quality.quality_label != "pass":
        raise ValueError("clamp quality is not marked pass")
    if expected_holding_mV is not None and not math.isclose(
        float(expected_holding_mV), quality.holding_potential_mV, rel_tol=0.0, abs_tol=1e-9
    ):
        raise ValueError("waveform holding potential differs from clamp quality record")
    return quality.receipt()


def validate_clamp_quality_receipt(value: Mapping[str, object]) -> None:
    """Validate a stored quality receipt without trusting derived fields."""

    if value.get("schema") != "voltage-clamp-quality/1":
        raise ValueError("invalid clamp quality receipt schema")
    fields = {
        "holding_potential_mV", "liquid_junction_mV", "series_resistance_MOhm",
        "series_resistance_compensation_fraction", "temperature_C", "quality_label",
        "correction_convention", "seal_resistance_GOhm",
    }
    quality = ClampQuality.from_mapping({key: value[key] for key in fields if key in value})
    expected = quality.corrected_holding_potential_mV
    if not math.isclose(float(value.get("corrected_holding_potential_mV")), expected, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("corrected holding potential in receipt is stale")
