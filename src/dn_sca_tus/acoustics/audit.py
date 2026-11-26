from __future__ import annotations

from typing import Mapping

import numpy as np

from .schema import AcousticField, PressureSamples


DN_CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)
PC_CELL_TYPE = "purkinje_cell"


def _pressure(samples: PressureSamples) -> np.ndarray:
    values = np.asarray(samples.pressure_peak_kpa, dtype=float)
    if values.ndim != 1 or not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("Pressure samples must be a finite non-negative vector")
    if not np.all(samples.in_bounds):
        raise ValueError("Out-of-bounds samples cannot enter an acoustic audit")
    return values


def audit_acoustic_exposure(
    field: AcousticField,
    samples_by_type: Mapping[str, PressureSamples],
    response_pressure_ranges_kpa: Mapping[str, tuple[float, float]] | None = None,
    pc_ratio_limit: float = 0.25,
    minimum_dn_covered_fraction: float = 0.90,
    maximum_temperature_rise_c: float = 1.0,
    maximum_mechanical_index: float = 1.9,
) -> dict:
    field.validate().require_valid()
    missing = [cell_type for cell_type in (*DN_CELL_TYPES, PC_CELL_TYPE) if cell_type not in samples_by_type]
    if missing:
        raise ValueError("Acoustic audit missing populations: " + ", ".join(missing))
    pressures = {cell_type: _pressure(samples_by_type[cell_type]) for cell_type in (*DN_CELL_TYPES, PC_CELL_TYPE)}
    dn_all = np.concatenate([pressures[cell_type] for cell_type in DN_CELL_TYPES])
    dn_p50 = float(np.percentile(dn_all, 50))
    pc_p95 = float(np.percentile(pressures[PC_CELL_TYPE], 95))
    pc_ratio = float("inf") if dn_p50 <= 0 else pc_p95 / dn_p50
    checks: dict[str, bool] = {
        "dn_selective": bool(pc_ratio <= pc_ratio_limit),
        "temperature": False,
        "mechanical_index": False,
        "intensity": False,
        "response_range_coverage": response_pressure_ranges_kpa is not None,
        "real_imaging_kwave": field.evidence_level == "real_imaging_kwave",
    }
    temperature = field.metadata.get("temperature_rise_c")
    mechanical_index = field.metadata.get("mechanical_index")
    isppa = field.metadata.get("isppa_w_cm2")
    ispta = field.metadata.get("ispta_w_cm2")
    reference_isppa = field.metadata.get("reference_max_isppa_w_cm2")
    reference_ispta = field.metadata.get("reference_max_ispta_w_cm2")
    if temperature is not None:
        checks["temperature"] = float(temperature) <= maximum_temperature_rise_c
    if mechanical_index is not None:
        checks["mechanical_index"] = float(mechanical_index) < maximum_mechanical_index
    if None not in (isppa, ispta, reference_isppa, reference_ispta):
        checks["intensity"] = float(isppa) <= float(reference_isppa) and float(ispta) <= float(reference_ispta)
    coverage: dict[str, float] = {}
    if response_pressure_ranges_kpa is not None:
        coverage_checks = []
        for cell_type in DN_CELL_TYPES:
            if cell_type not in response_pressure_ranges_kpa:
                raise ValueError(f"Missing response pressure range for {cell_type}")
            lower, upper = map(float, response_pressure_ranges_kpa[cell_type])
            if lower < 0 or upper < lower:
                raise ValueError(f"Invalid response pressure range for {cell_type}")
            values = pressures[cell_type]
            fraction = float(np.mean((values >= lower) & (values <= upper)))
            coverage[cell_type] = fraction
            coverage_checks.append(fraction >= minimum_dn_covered_fraction)
        checks["response_range_coverage"] = all(coverage_checks)
    hard_gate_keys = (
        "dn_selective",
        "temperature",
        "mechanical_index",
        "intensity",
        "response_range_coverage",
        "real_imaging_kwave",
    )
    return {
        "passed": all(checks[key] for key in hard_gate_keys),
        "status": "passed" if all(checks[key] for key in hard_gate_keys) else "blocked",
        "checks": checks,
        "dn_pressure_p50_kpa": dn_p50,
        "pc_pressure_p95_kpa": pc_p95,
        "pc_p95_to_dn_p50_ratio": pc_ratio,
        "response_range_coverage": coverage,
        "limits": {
            "pc_ratio_limit": pc_ratio_limit,
            "minimum_dn_covered_fraction": minimum_dn_covered_fraction,
            "maximum_temperature_rise_c": maximum_temperature_rise_c,
            "maximum_mechanical_index": maximum_mechanical_index,
        },
    }
