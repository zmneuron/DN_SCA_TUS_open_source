from __future__ import annotations

import numpy as np

from .schema import AcousticField


def build_parameterized_phantom_field(
    shape_xyz: tuple[int, int, int] = (81, 81, 81),
    spacing_mm: tuple[float, float, float] = (0.1, 0.1, 0.1),
    origin_mm: tuple[float, float, float] = (-4.0, -4.0, -4.0),
    focus_mm: tuple[float, float, float] = (0.0, 0.0, 0.0),
    peak_pressure_kpa: float = 300.0,
    fwhm_lateral_mm: float = 1.0,
    fwhm_axial_mm: float = 4.0,
    carrier_freq_hz: float = 500_000.0,
    axis_order: str = "xyz",
) -> AcousticField:
    if any(size < 2 for size in shape_xyz):
        raise ValueError("shape_xyz must contain values >=2")
    origin = np.asarray(origin_mm, dtype=float)
    spacing = np.asarray(spacing_mm, dtype=float)
    focus = np.asarray(focus_mm, dtype=float)
    coordinates = [origin[index] + spacing[index] * np.arange(shape_xyz[index]) for index in range(3)]
    x, y, z = np.meshgrid(*coordinates, indexing="ij")
    sigma_lateral = fwhm_lateral_mm / 2.355
    sigma_axial = fwhm_axial_mm / 2.355
    pressure_xyz = peak_pressure_kpa * np.exp(
        -(
            ((x - focus[0]) ** 2 + (z - focus[2]) ** 2) / (2.0 * sigma_lateral**2)
            + (y - focus[1]) ** 2 / (2.0 * sigma_axial**2)
        )
    )
    permutation = tuple("xyz".index(axis) for axis in axis_order)
    pressure = np.transpose(pressure_xyz, permutation)
    field = AcousticField(
        pressure_peak_kpa=pressure,
        phase_rad=np.zeros_like(pressure),
        origin_xyz=origin,
        spacing_xyz=spacing,
        coordinate_unit="mm",
        coordinate_system="parameterized_phantom",
        axis_order=axis_order,
        carrier_freq_hz=carrier_freq_hz,
        scaffold_to_field_affine=np.eye(4),
        evidence_level="analytic_proxy",
        metadata={
            "source_tool": "dn_sca_tus.acoustics.phantom",
            "solver": "analytic_gaussian_not_kwave",
            "focus_xyz": focus.tolist(),
            "temperature_rise_c": None,
            "mechanical_index": None,
            "isppa_w_cm2": None,
            "ispta_w_cm2": None,
            "gate_status": "blocked_analytic_proxy",
        },
    )
    field.validate().require_valid()
    return field
