from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import h5py
import numpy as np


NAVIGATION_SHIFTED_FIELD_SCHEMA_VERSION = 1
REQUIRED_DIRECTIONS = {
    "x_plus": (1.0, 0.0, 0.0),
    "x_minus": (-1.0, 0.0, 0.0),
    "y_plus": (0.0, 1.0, 0.0),
    "y_minus": (0.0, -1.0, 0.0),
    "z_plus": (0.0, 0.0, 1.0),
    "z_minus": (0.0, 0.0, -1.0),
}
REQUIRED_OFFSETS_MM = (1.0, 3.0)
FULL_PHYSICS_EXECUTION_MODE = "full_physics_resimulation"


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value.lower())
    )


def _finite_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and np.isfinite(value)


def _decode_attribute(value: Any) -> Any:
    return value.decode("utf-8") if isinstance(value, bytes) else value


def _world_coordinate(index: Sequence[float], affine_mm: np.ndarray) -> np.ndarray:
    return (affine_mm @ np.append(np.asarray(index, dtype=float), 1.0))[:3]


@dataclass(frozen=True)
class NavigationShiftedFieldAudit:
    passed: bool
    failures: tuple[str, ...]
    metrics: Mapping[str, Any]


def _field_metrics(path: Path, response_pressure_hull_kpa: tuple[float, float]) -> tuple[dict[str, Any], list[str]]:
    failures: list[str] = []
    with h5py.File(path, "r") as handle:
        if "pressure_peak_kpa" not in handle:
            return {}, ["navigation_shifted_field_pressure_missing"]
        if "masks/dn" not in handle or "masks/pc" not in handle:
            return {}, ["navigation_shifted_field_registered_masks_missing"]
        pressure = np.asarray(handle["pressure_peak_kpa"], dtype=float)
        dn_mask = np.asarray(handle["masks/dn"], dtype=bool)
        pc_mask = np.asarray(handle["masks/pc"], dtype=bool)
        if pressure.ndim != 3 or pressure.shape != dn_mask.shape or pressure.shape != pc_mask.shape:
            return {}, ["navigation_shifted_field_shape_mismatch"]
        if np.any(~np.isfinite(pressure)) or np.any(pressure < 0) or not np.any(dn_mask) or not np.any(pc_mask):
            return {}, ["navigation_shifted_field_invalid_volume"]
        if np.any(dn_mask & pc_mask):
            failures.append("navigation_shifted_field_mask_overlap")
        try:
            affine = np.asarray(json.loads(str(_decode_attribute(handle.attrs["affine_mm_json"]))), dtype=float)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return {}, ["navigation_shifted_field_affine_missing"]
        if affine.shape != (4, 4) or np.any(~np.isfinite(affine)):
            return {}, ["navigation_shifted_field_affine_invalid"]
        carrier_freq_hz = _decode_attribute(handle.attrs.get("carrier_freq_hz"))
        temperature_rise_c = _decode_attribute(handle.attrs.get("temperature_rise_c"))
        if not _finite_number(carrier_freq_hz) or carrier_freq_hz <= 0:
            failures.append("navigation_shifted_field_frequency_invalid")
        if not _finite_number(temperature_rise_c) or temperature_rise_c < 0:
            failures.append("navigation_shifted_field_temperature_invalid")
        dn_values = pressure[dn_mask]
        pc_values = pressure[pc_mask]
        dn_p50 = float(np.percentile(dn_values, 50))
        pc_p95 = float(np.percentile(pc_values, 95))
        ratio = pc_p95 / dn_p50 if dn_p50 > 0 else float("inf")
        hull_low, hull_high = response_pressure_hull_kpa
        coverage = float(np.mean((dn_values >= hull_low) & (dn_values <= hull_high)))
        peak_index = np.unravel_index(int(np.argmax(pressure)), pressure.shape)
        focus_centroid = _world_coordinate(peak_index, affine)
        mi = (
            float(np.max(pressure)) / 1000.0 / np.sqrt(float(carrier_freq_hz) / 1e6)
            if _finite_number(carrier_freq_hz) and carrier_freq_hz > 0
            else float("nan")
        )
        return {
            "dn_coverage_fraction": coverage,
            "dn_p50_kpa": dn_p50,
            "pc_p95_kpa": pc_p95,
            "pc_p95_to_dn_p50_ratio": ratio,
            "focus_centroid_mm": focus_centroid.tolist(),
            "temperature_rise_c": float(temperature_rise_c) if _finite_number(temperature_rise_c) else None,
            "mechanical_index": mi,
            "attrs": {key: _decode_attribute(value) for key, value in handle.attrs.items()},
        }, failures


def audit_navigation_shifted_fields(
    manifest_path: str | Path,
    *,
    expected_manifest_sha256: str,
    nominal_field_sha256: str,
    navigation_evidence_sha256: str,
    protocol_id: str,
    coordinate_frame: str,
    anatomy_sha256: str,
    material_map_sha256: str,
    transducer_sha256: str,
    response_pressure_hull_kpa: tuple[float, float],
    dn_coverage_minimum: float = 0.90,
    pc_to_dn_limit: float = 0.25,
    temperature_limit_c: float = 1.0,
    mi_limit: float = 1.9,
) -> NavigationShiftedFieldAudit:
    path = Path(manifest_path)
    failures: list[str] = []
    if not path.is_file():
        return NavigationShiftedFieldAudit(False, ("formal_navigation_shifted_field_manifest_file_required",), {})
    actual_manifest_sha256 = sha256_file(path)
    if not _is_sha256(expected_manifest_sha256) or actual_manifest_sha256 != expected_manifest_sha256:
        failures.append("formal_navigation_shifted_field_manifest_hash_mismatch")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return NavigationShiftedFieldAudit(False, tuple(sorted(set(failures + ["formal_navigation_shifted_field_manifest_invalid"]))), {})
    if payload.get("schema_version") != NAVIGATION_SHIFTED_FIELD_SCHEMA_VERSION:
        failures.append("formal_navigation_shifted_field_manifest_schema_invalid")
    expected_shared = {
        "nominal_field_sha256": nominal_field_sha256,
        "navigation_evidence_sha256": navigation_evidence_sha256,
        "protocol_id": protocol_id,
        "coordinate_frame": coordinate_frame,
        "anatomy_sha256": anatomy_sha256,
        "material_map_sha256": material_map_sha256,
        "transducer_sha256": transducer_sha256,
    }
    for key, expected in expected_shared.items():
        if payload.get(key) != expected:
            failures.append(f"formal_navigation_manifest_{key}_mismatch")
    if not isinstance(payload.get("registration_method"), str) or not payload["registration_method"].strip():
        failures.append("formal_navigation_registration_method_required")
    measured_error = payload.get("measured_navigation_error_mm")
    if not _finite_number(measured_error) or not 0 <= float(measured_error) <= 1.0:
        failures.append("formal_navigation_manifest_uncertainty_limit_required")
    entries = payload.get("shifted_fields")
    if not isinstance(entries, list):
        return NavigationShiftedFieldAudit(False, tuple(sorted(set(failures + ["formal_navigation_shifted_fields_required"]))), {})

    seen: set[tuple[float, str]] = set()
    solver_hashes: set[str] = set()
    field_hashes: set[str] = set()
    field_paths: set[Path] = set()
    recalculated: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            failures.append("formal_navigation_shifted_field_entry_invalid")
            continue
        offset_mm = entry.get("offset_mm")
        direction = entry.get("direction")
        if not _finite_number(offset_mm) or float(offset_mm) not in REQUIRED_OFFSETS_MM or direction not in REQUIRED_DIRECTIONS:
            failures.append("formal_navigation_shifted_field_direction_invalid")
            continue
        key = (float(offset_mm), str(direction))
        if key in seen:
            failures.append("formal_navigation_shifted_field_duplicate_direction")
        seen.add(key)
        expected_vector = np.asarray(REQUIRED_DIRECTIONS[str(direction)]) * float(offset_mm)
        vector = np.asarray(entry.get("offset_vector_mm", []), dtype=float)
        if vector.shape != (3,) or np.any(~np.isfinite(vector)) or not np.allclose(vector, expected_vector, atol=1e-9):
            failures.append("formal_navigation_shifted_field_offset_vector_mismatch")
        relative_path = entry.get("path")
        field_path = (path.parent / relative_path).resolve() if isinstance(relative_path, str) else Path("")
        try:
            field_path.relative_to(path.parent.resolve())
        except ValueError:
            failures.append("formal_navigation_shifted_field_path_escape_forbidden")
            continue
        if not isinstance(relative_path, str) or not field_path.is_file():
            failures.append("formal_navigation_shifted_field_file_required")
            continue
        actual_field_sha256 = sha256_file(field_path)
        if entry.get("sha256") != actual_field_sha256:
            failures.append("formal_navigation_shifted_field_hash_mismatch")
        if actual_field_sha256 in field_hashes or field_path in field_paths:
            failures.append("formal_navigation_shifted_field_file_must_be_unique")
        field_hashes.add(actual_field_sha256)
        field_paths.add(field_path)
        metrics, field_failures = _field_metrics(field_path, response_pressure_hull_kpa)
        failures.extend(field_failures)
        if not metrics:
            continue
        attrs = metrics.pop("attrs")
        for attribute, expected in expected_shared.items():
            attribute_name = "nominal_field_sha256" if attribute == "nominal_field_sha256" else attribute
            if attrs.get(attribute_name) != expected:
                failures.append(f"formal_navigation_shifted_field_{attribute}_mismatch")
        if attrs.get("navigation_direction") != direction or not _finite_number(attrs.get("navigation_offset_mm")) or not np.isclose(float(attrs["navigation_offset_mm"]), float(offset_mm)):
            failures.append("formal_navigation_shifted_field_embedded_offset_mismatch")
        try:
            embedded_vector = np.asarray(json.loads(str(attrs.get("navigation_offset_vector_mm_json"))), dtype=float)
        except (TypeError, ValueError, json.JSONDecodeError):
            embedded_vector = np.asarray([])
        if embedded_vector.shape != (3,) or not np.allclose(embedded_vector, expected_vector, atol=1e-9):
            failures.append("formal_navigation_shifted_field_embedded_offset_mismatch")
        if attrs.get("field_grade") != "formal" or attrs.get("formal_use_allowed") not in {True, np.bool_(True), 1}:
            failures.append("formal_navigation_shifted_field_formal_grade_required")
        if attrs.get("solver_execution_mode") != FULL_PHYSICS_EXECUTION_MODE:
            failures.append("formal_navigation_full_physics_resimulation_required")
        solver_hash = attrs.get("solver_run_manifest_sha256")
        if not _is_sha256(solver_hash):
            failures.append("formal_navigation_solver_run_manifest_sha256_required")
        elif solver_hash in solver_hashes:
            failures.append("formal_navigation_solver_run_manifest_must_be_unique")
        else:
            solver_hashes.add(solver_hash)
        solver_relative_path = entry.get("solver_run_manifest_path")
        solver_path = (path.parent / solver_relative_path).resolve() if isinstance(solver_relative_path, str) else Path("")
        try:
            solver_path.relative_to(path.parent.resolve())
        except ValueError:
            failures.append("formal_navigation_solver_run_manifest_path_escape_forbidden")
            solver_path = Path("")
        if not isinstance(solver_relative_path, str) or not solver_path.is_file():
            failures.append("formal_navigation_solver_run_manifest_file_required")
        elif solver_hash != sha256_file(solver_path):
            failures.append("formal_navigation_solver_run_manifest_hash_mismatch")
        claimed = entry.get("metrics")
        if not isinstance(claimed, dict):
            failures.append("formal_navigation_shifted_field_metrics_required")
        else:
            for metric_name in (
                "dn_coverage_fraction",
                "dn_p50_kpa",
                "pc_p95_kpa",
                "pc_p95_to_dn_p50_ratio",
                "temperature_rise_c",
                "mechanical_index",
            ):
                if not _finite_number(claimed.get(metric_name)) or not np.isclose(
                    float(claimed[metric_name]), float(metrics[metric_name]), rtol=1e-8, atol=1e-10
                ):
                    failures.append("formal_navigation_shifted_field_summary_metric_mismatch")
                    break
            claimed_centroid = np.asarray(claimed.get("focus_centroid_mm", []), dtype=float)
            if claimed_centroid.shape != (3,) or not np.allclose(claimed_centroid, metrics["focus_centroid_mm"], rtol=1e-8, atol=1e-10):
                failures.append("formal_navigation_shifted_field_summary_centroid_mismatch")
        record = {"offset_mm": float(offset_mm), "direction": direction, **metrics}
        recalculated.append(record)
        if float(offset_mm) == 1.0:
            if metrics["dn_coverage_fraction"] < dn_coverage_minimum:
                failures.append("formal_navigation_1mm_dn_coverage_required")
            if not 0 <= metrics["pc_p95_to_dn_p50_ratio"] <= pc_to_dn_limit:
                failures.append("formal_navigation_1mm_pc_selectivity_required")
            if metrics["temperature_rise_c"] is None or metrics["temperature_rise_c"] > temperature_limit_c:
                failures.append("formal_navigation_1mm_temperature_limit_required")
            if not np.isfinite(metrics["mechanical_index"]) or metrics["mechanical_index"] >= mi_limit:
                failures.append("formal_navigation_1mm_mechanical_index_limit_required")

    required = {(offset, direction) for offset in REQUIRED_OFFSETS_MM for direction in REQUIRED_DIRECTIONS}
    if not required.issubset(seen):
        failures.append("formal_navigation_shifted_field_direction_set_incomplete")
    three_mm_records = [record for record in recalculated if record["offset_mm"] == 3.0]
    failed_three_mm = [
        record
        for record in three_mm_records
        if record["dn_coverage_fraction"] < dn_coverage_minimum
        or record["pc_p95_to_dn_p50_ratio"] > pc_to_dn_limit
        or record["temperature_rise_c"] is None
        or record["temperature_rise_c"] > temperature_limit_c
        or record["mechanical_index"] >= mi_limit
    ]
    if payload.get("three_mm_failure_mode_characterized") is not True:
        failures.append("formal_navigation_3mm_failure_characterization_required")
    if not isinstance(payload.get("three_mm_stop_or_reposition_rule"), str) or not payload["three_mm_stop_or_reposition_rule"].strip():
        failures.append("formal_navigation_3mm_stop_or_reposition_rule_required")
    declared_failed = payload.get("three_mm_failed_directions")
    recalculated_failed = sorted(record["direction"] for record in failed_three_mm)
    if not isinstance(declared_failed, list) or sorted(declared_failed) != recalculated_failed:
        failures.append("formal_navigation_3mm_failure_direction_audit_mismatch")

    one_mm_records = [record for record in recalculated if record["offset_mm"] == 1.0]
    metrics = {
        "manifest_sha256": actual_manifest_sha256,
        "recalculated_fields": recalculated,
        "worst_case_1mm_dn_coverage_fraction": min((record["dn_coverage_fraction"] for record in one_mm_records), default=None),
        "worst_case_1mm_pc_p95_to_dn_p50_ratio": max((record["pc_p95_to_dn_p50_ratio"] for record in one_mm_records), default=None),
        "three_mm_failed_directions": recalculated_failed,
    }
    return NavigationShiftedFieldAudit(not failures, tuple(sorted(set(failures))), metrics)
