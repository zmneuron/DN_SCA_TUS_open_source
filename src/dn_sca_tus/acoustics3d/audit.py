from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy import ndimage

from .schema import ConvergenceAudit3D, FieldAudit3D, ResearchField3D


def _centroid_world(mask: np.ndarray, affine_mm: np.ndarray) -> np.ndarray:
    points = np.argwhere(mask)
    if not points.size:
        return np.full(3, np.nan)
    return (affine_mm @ np.append(points.mean(axis=0), 1.0))[:3]


def audit_field(
    field: ResearchField3D,
    temperature_rise_c: float,
    mi_limit: float = 1.9,
    temperature_limit_c: float = 1.0,
    pc_to_dn_limit: float = 0.25,
) -> FieldAudit3D:
    field.validate()
    pressure = np.asarray(field.pressure_peak_kpa, dtype=float)
    anatomy = field.anatomy
    dn_values = pressure[anatomy.dn_proxy_mask]
    pc_values = pressure[anatomy.pc_proxy_mask]
    dn_p50 = float(np.percentile(dn_values, 50))
    dn_p95 = float(np.percentile(dn_values, 95))
    pc_p95 = float(np.percentile(pc_values, 95))
    ratio = pc_p95 / dn_p50 if dn_p50 > 0 else float("inf")
    peak_index = np.unravel_index(int(np.argmax(pressure)), pressure.shape)
    peak_world = (anatomy.affine_mm @ np.append(peak_index, 1.0))[:3]
    dn_centroid = _centroid_world(anatomy.dn_proxy_mask, anatomy.affine_mm)
    focus_error_mm = float(np.linalg.norm(peak_world - dn_centroid))
    peak_mpa = float(np.max(pressure)) / 1000.0
    frequency_mhz = field.carrier_freq_hz / 1e6
    mechanical_index = peak_mpa / np.sqrt(frequency_mhz)
    rho = 1040.0
    sound_speed = 1540.0
    isppa_w_cm2 = ((float(np.max(pressure)) * 1000.0) ** 2 / (2.0 * rho * sound_speed)) / 1e4
    ispta_w_cm2 = isppa_w_cm2 * field.duty_cycle
    minus_6db = pressure >= float(np.max(pressure)) * 0.5
    voxel_volume_mm3 = float(np.prod(anatomy.spacing_mm))
    failures: list[str] = []
    warnings = [
        "DN and PC masks are anatomical proxies, not registered formal masks",
        "Safety estimates are screening calculations, not validated dosimetry",
    ]
    if not anatomy.dn_proxy_mask[peak_index]:
        failures.append("focus_peak_outside_dn_proxy")
    if ratio > pc_to_dn_limit:
        failures.append("pc_off_target_ratio_exceeded")
    if mechanical_index >= mi_limit:
        failures.append("mechanical_index_limit_exceeded")
    if temperature_rise_c > temperature_limit_c:
        failures.append("temperature_rise_limit_exceeded")
    metrics = {
        "dn_pressure_p50_kpa": dn_p50,
        "dn_pressure_p95_kpa": dn_p95,
        "pc_pressure_p95_kpa": pc_p95,
        "pc_p95_to_dn_p50_ratio": ratio,
        "peak_pressure_kpa": float(np.max(pressure)),
        "focus_centroid_error_mm": focus_error_mm,
        "minus_6db_volume_mm3": float(np.count_nonzero(minus_6db) * voxel_volume_mm3),
        "mechanical_index_screening": mechanical_index,
        "isppa_w_cm2_screening": isppa_w_cm2,
        "ispta_w_cm2_screening": ispta_w_cm2,
        "temperature_rise_c_screening": float(temperature_rise_c),
    }
    return FieldAudit3D(
        passed_research_gates=not failures,
        eligible_for_formal_use=False,
        failures=tuple(failures),
        warnings=tuple(warnings),
        metrics=metrics,
    )


def audit_convergence(
    fields: Sequence[ResearchField3D],
    dn_p50_relative_limit: float = 0.05,
    centroid_shift_limit_mm: float = 0.1,
    focal_volume_relative_limit: float = 0.10,
) -> ConvergenceAudit3D:
    if len(fields) < 2:
        raise ValueError("at least two fields are required")
    comparisons: list[dict[str, float]] = []
    failures: list[str] = []
    for coarse, fine in zip(fields[:-1], fields[1:]):
        coarse.validate()
        fine.validate()
        coarse_dn = float(np.percentile(coarse.pressure_peak_kpa[coarse.anatomy.dn_proxy_mask], 50))
        fine_dn = float(np.percentile(fine.pressure_peak_kpa[fine.anatomy.dn_proxy_mask], 50))
        dn_change = abs(fine_dn - coarse_dn) / max(abs(fine_dn), 1e-12)
        coarse_peak = np.asarray(np.unravel_index(np.argmax(coarse.pressure_peak_kpa), coarse.pressure_peak_kpa.shape))
        fine_peak = np.asarray(np.unravel_index(np.argmax(fine.pressure_peak_kpa), fine.pressure_peak_kpa.shape))
        coarse_world = (coarse.anatomy.affine_mm @ np.append(coarse_peak, 1.0))[:3]
        fine_world = (fine.anatomy.affine_mm @ np.append(fine_peak, 1.0))[:3]
        centroid_shift = float(np.linalg.norm(fine_world - coarse_world))
        coarse_volume = float(np.count_nonzero(coarse.pressure_peak_kpa >= np.max(coarse.pressure_peak_kpa) * 0.5) * np.prod(coarse.anatomy.spacing_mm))
        fine_volume = float(np.count_nonzero(fine.pressure_peak_kpa >= np.max(fine.pressure_peak_kpa) * 0.5) * np.prod(fine.anatomy.spacing_mm))
        volume_change = abs(fine_volume - coarse_volume) / max(abs(fine_volume), 1e-12)
        comparison = {
            "coarse_spacing_mm": float(np.mean(coarse.anatomy.spacing_mm)),
            "fine_spacing_mm": float(np.mean(fine.anatomy.spacing_mm)),
            "dn_p50_relative_change": dn_change,
            "focus_centroid_shift_mm": centroid_shift,
            "focal_volume_relative_change": volume_change,
        }
        comparisons.append(comparison)
        if dn_change >= dn_p50_relative_limit:
            failures.append("dn_p50_not_converged")
        if centroid_shift >= centroid_shift_limit_mm:
            failures.append("focus_centroid_not_converged")
        if volume_change >= focal_volume_relative_limit:
            failures.append("focal_volume_not_converged")
    return ConvergenceAudit3D(not failures, tuple(comparisons), tuple(sorted(set(failures))))

