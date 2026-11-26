from __future__ import annotations

import numpy as np

from .schema import PressureSamples


def sample_analytic_ellipsoid(
    positions: np.ndarray,
    center: np.ndarray,
    max_pressure_kpa: float,
    fwhm_lateral: float,
    fwhm_axial: float,
    coordinate_unit: str = "um",
    axial_axis: str = "y",
) -> PressureSamples:
    positions = np.asarray(positions, dtype=float)
    center = np.asarray(center, dtype=float)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError("positions must have shape (n, 3)")
    if center.shape != (3,) or not np.all(np.isfinite(center)):
        raise ValueError("center must contain three finite values")
    if axial_axis not in "xyz":
        raise ValueError("axial_axis must be x, y, or z")
    if not np.isfinite(max_pressure_kpa) or max_pressure_kpa < 0:
        raise ValueError("max_pressure_kpa must be finite and non-negative")
    if fwhm_lateral <= 0 or fwhm_axial <= 0:
        raise ValueError("FWHM values must be positive")
    deltas = positions - center
    axial_index = "xyz".index(axial_axis)
    lateral_indices = [index for index in range(3) if index != axial_index]
    lateral_squared = np.sum(deltas[:, lateral_indices] ** 2, axis=1)
    axial_squared = deltas[:, axial_index] ** 2
    sigma_lateral = float(fwhm_lateral) / 2.355
    sigma_axial = float(fwhm_axial) / 2.355
    exponent = -(lateral_squared / (2.0 * sigma_lateral**2) + axial_squared / (2.0 * sigma_axial**2))
    pressure = float(max_pressure_kpa) * np.exp(exponent)
    return PressureSamples(
        pressure_peak_kpa=pressure,
        phase_rad=None,
        in_bounds=np.ones(len(positions), dtype=bool),
        transformed_coordinates_xyz=positions.copy(),
        interpolation_distance=np.zeros(len(positions), dtype=float),
        coordinate_unit=coordinate_unit,
        field_sha256=None,
        provider="analytic_ellipsoid",
        metadata={
            "evidence_level": "analytic_proxy",
            "center": center.tolist(),
            "max_pressure_kpa": float(max_pressure_kpa),
            "fwhm_lateral": float(fwhm_lateral),
            "fwhm_axial": float(fwhm_axial),
            "axial_axis": axial_axis,
        },
    )
