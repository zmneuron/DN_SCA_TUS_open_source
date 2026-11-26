from __future__ import annotations

import numpy as np

from .schema import AcousticField, PressureSamples, convert_coordinates


def _transform_positions(
    positions: np.ndarray,
    position_unit: str,
    field: AcousticField,
) -> np.ndarray:
    positions_in_field_unit = convert_coordinates(positions, position_unit, field.coordinate_unit)
    homogeneous = np.column_stack([positions_in_field_unit, np.ones(len(positions_in_field_unit))])
    transformed = homogeneous @ np.asarray(field.scaffold_to_field_affine, dtype=float).T
    if np.any(np.abs(transformed[:, 3]) < 1e-12):
        raise ValueError("Affine produced invalid homogeneous coordinates")
    return transformed[:, :3] / transformed[:, 3, None]


def _array_values_at_xyz_indices(grid: np.ndarray, axis_order: str, xyz_indices: np.ndarray) -> np.ndarray:
    index_by_axis = {axis: xyz_indices[:, axis_index] for axis_index, axis in enumerate("xyz")}
    array_indices = tuple(index_by_axis[axis] for axis in axis_order)
    return grid[array_indices]


def _trilinear(grid: np.ndarray, axis_order: str, fractional_xyz: np.ndarray) -> np.ndarray:
    lower = np.floor(fractional_xyz).astype(int)
    upper = lower + 1
    shape_xyz = np.asarray([grid.shape[axis_order.index(axis)] for axis in "xyz"], dtype=int)
    upper = np.minimum(upper, shape_xyz - 1)
    fractions = fractional_xyz - lower
    result = np.zeros(len(fractional_xyz), dtype=float)
    for x_bit in (0, 1):
        for y_bit in (0, 1):
            for z_bit in (0, 1):
                bits = np.asarray([x_bit, y_bit, z_bit], dtype=int)
                indices = np.where(bits, upper, lower)
                weights = np.prod(np.where(bits, fractions, 1.0 - fractions), axis=1)
                result += weights * _array_values_at_xyz_indices(grid, axis_order, indices)
    return result


def sample_acoustic_field(
    field: AcousticField,
    positions: np.ndarray,
    position_unit: str = "um",
) -> PressureSamples:
    field.validate().require_valid()
    positions = np.asarray(positions, dtype=float)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError(f"positions must have shape (n, 3), got {positions.shape}")
    if not np.all(np.isfinite(positions)):
        raise ValueError("positions contain NaN or Inf")
    transformed = _transform_positions(positions, position_unit, field)
    origin = np.asarray(field.origin_xyz, dtype=float)
    spacing = np.asarray(field.spacing_xyz, dtype=float)
    fractional_xyz = (transformed - origin) / spacing
    maximum_indices = np.asarray(field.shape_xyz, dtype=float) - 1.0
    tolerance = 1e-10
    in_bounds = np.all((fractional_xyz >= -tolerance) & (fractional_xyz <= maximum_indices + tolerance), axis=1)
    if not np.all(in_bounds):
        failed = np.flatnonzero(~in_bounds)
        preview = ", ".join(map(str, failed[:10]))
        raise ValueError(f"{len(failed)} acoustic sample positions are outside the field grid: {preview}")
    fractional_xyz = np.clip(fractional_xyz, 0.0, maximum_indices)
    pressure = _trilinear(np.asarray(field.pressure_peak_kpa, dtype=float), field.axis_order, fractional_xyz)
    phase = None
    if field.phase_rad is not None:
        phase = _trilinear(np.asarray(field.phase_rad, dtype=float), field.axis_order, fractional_xyz)
    nearest = np.rint(fractional_xyz)
    interpolation_distance = np.linalg.norm((fractional_xyz - nearest) * spacing, axis=1)
    return PressureSamples(
        pressure_peak_kpa=pressure,
        phase_rad=phase,
        in_bounds=in_bounds,
        transformed_coordinates_xyz=transformed,
        interpolation_distance=interpolation_distance,
        coordinate_unit=field.coordinate_unit,
        field_sha256=field.source_sha256,
        provider="external_field",
        metadata={"axis_order": field.axis_order, "interpolation": "trilinear"},
    )
