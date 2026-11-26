from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from .navigation import audit_navigation_shifted_fields


ACOUSTIC_TARGETING_BLOCKED = "blocked_acoustic_targeting"
ACOUSTIC_TARGETING_READY = "ready_for_formal_review"
MECHANISTIC_FIELD_SCHEMA_VERSION = 2
REQUIRED_CONDITIONS = (
    "dn_focus",
    "sham",
    "off_focus_lateral",
    "off_focus_axial",
)
SUPPORTED_FIELD_GRADES = {"research", "formal"}
FORMAL_TEMPERATURE_EVIDENCE_METHODS = {"measured_in_situ", "validated_bioheat_simulation"}
FORMAL_SIMULATION_BACKENDS = {"kwave_python_cpu", "kwave_cpp_cpu", "kwave_cuda"}
FORMAL_NAVIGATION_UNCERTAINTY_LIMIT_MM = 1.0
FORMAL_ANATOMY_EVIDENCE_KINDS = {"subject_specific_ct_mri_registered"}


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(character in "0123456789abcdef" for character in value.lower())


def _finite_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and np.isfinite(value)


def _has_explicit_license(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and value.lower() not in {"unknown", "unresolved", "none"}


def _world_coordinate(index: Sequence[float], affine_mm: np.ndarray) -> np.ndarray:
    return (np.asarray(affine_mm, dtype=float) @ np.append(index, 1.0))[:3]


def _centroid_world(mask: np.ndarray, affine_mm: np.ndarray) -> np.ndarray:
    indices = np.argwhere(mask)
    if not indices.size:
        raise ValueError("mask is empty")
    return _world_coordinate(indices.mean(axis=0), affine_mm)


def _focal_volume_mm3(pressure: np.ndarray, spacing_mm: np.ndarray) -> float:
    peak = float(np.max(pressure))
    if peak <= 0:
        return 0.0
    return float(np.count_nonzero(pressure >= peak * 0.5) * np.prod(spacing_mm))


@dataclass(frozen=True)
class AnatomicalEntityRecord:
    anatomical_entity_id: str
    population: str
    placement_id: int
    gid: int
    coordinate_mm: tuple[float, float, float]

    def as_dict(self) -> dict[str, Any]:
        return {
            "anatomical_entity_id": self.anatomical_entity_id,
            "population": self.population,
            "placement_id": self.placement_id,
            "gid": self.gid,
            "coordinate_mm": list(self.coordinate_mm),
        }


@dataclass(frozen=True)
class AnatomicalMappingContract:
    records: tuple[AnatomicalEntityRecord, ...]
    coordinate_frame: str
    anatomy_sha256: str
    schema_version: int = 1

    def validate(self) -> None:
        if self.schema_version != 1:
            raise ValueError("unsupported anatomical mapping schema_version")
        if not self.coordinate_frame.strip():
            raise ValueError("coordinate_frame is required")
        if len(self.anatomy_sha256) != 64:
            raise ValueError("anatomy_sha256 must be a SHA-256 digest")
        if not self.records:
            raise ValueError("anatomical mapping must contain records")

        entity_ids: set[str] = set()
        placement_keys: set[tuple[str, int]] = set()
        gids: set[int] = set()
        for record in self.records:
            if not record.anatomical_entity_id.strip() or not record.population.strip():
                raise ValueError("mapping identifiers must be non-empty")
            if record.placement_id < 0 or record.gid < 1:
                raise ValueError("placement_id must be non-negative and gid must be positive")
            coordinates = np.asarray(record.coordinate_mm, dtype=float)
            if coordinates.shape != (3,) or np.any(~np.isfinite(coordinates)):
                raise ValueError("coordinate_mm must contain three finite values")
            if record.anatomical_entity_id in entity_ids:
                raise ValueError("duplicate anatomical_entity_id")
            placement_key = (record.population, record.placement_id)
            if placement_key in placement_keys:
                raise ValueError("duplicate population/placement_id mapping")
            if record.gid in gids:
                raise ValueError("duplicate GID mapping")
            entity_ids.add(record.anatomical_entity_id)
            placement_keys.add(placement_key)
            gids.add(record.gid)

    @property
    def contract_sha256(self) -> str:
        self.validate()
        payload = {
            "schema_version": self.schema_version,
            "coordinate_frame": self.coordinate_frame,
            "anatomy_sha256": self.anatomy_sha256,
            "records": [
                record.as_dict()
                for record in sorted(
                    self.records,
                    key=lambda item: (item.population, item.placement_id, item.anatomical_entity_id),
                )
            ],
        }
        return _canonical_sha256(payload)

    def gid_for(self, population: str, placement_id: int) -> int:
        self.validate()
        matches = [
            record.gid
            for record in self.records
            if record.population == population and record.placement_id == placement_id
        ]
        if len(matches) != 1:
            raise KeyError(f"no unique mapping for {population}/{placement_id}")
        return matches[0]


@dataclass(frozen=True)
class MechanisticCondition:
    condition_id: str
    target_offset_mm: tuple[float, float, float]
    field_sha256: str
    transducer_sha256: str
    anatomy_sha256: str
    material_map_sha256: str

    def validate(self) -> None:
        if self.condition_id not in REQUIRED_CONDITIONS:
            raise ValueError(f"unsupported acoustic condition: {self.condition_id}")
        offset = np.asarray(self.target_offset_mm, dtype=float)
        if offset.shape != (3,) or np.any(~np.isfinite(offset)):
            raise ValueError("target_offset_mm must contain three finite values")
        for name in (
            "field_sha256",
            "transducer_sha256",
            "anatomy_sha256",
            "material_map_sha256",
        ):
            if len(getattr(self, name)) != 64:
                raise ValueError(f"{name} must be a SHA-256 digest")


@dataclass(frozen=True)
class MechanisticField3D:
    pressure_peak_kpa: np.ndarray
    dn_mask: np.ndarray
    pc_mask: np.ndarray
    affine_mm: np.ndarray
    spacing_mm: np.ndarray
    carrier_freq_hz: float
    duty_cycle: float
    temperature_rise_c: float
    registration_dice: float
    registration_centroid_error_mm: float
    response_pressure_hull_kpa: tuple[float, float]
    field_grade: str
    mask_evidence: str
    condition: MechanisticCondition
    metadata: Mapping[str, Any] = field(default_factory=dict)
    phase_rad: np.ndarray | None = None
    schema_version: int = MECHANISTIC_FIELD_SCHEMA_VERSION

    def validate(self) -> None:
        if self.schema_version != MECHANISTIC_FIELD_SCHEMA_VERSION:
            raise ValueError("unsupported mechanistic field schema_version")
        pressure = np.asarray(self.pressure_peak_kpa, dtype=float)
        if pressure.ndim != 3 or any(size < 2 for size in pressure.shape):
            raise ValueError("pressure_peak_kpa must be a three-dimensional volume")
        if np.any(~np.isfinite(pressure)) or np.any(pressure < 0):
            raise ValueError("pressure_peak_kpa must be finite and non-negative")
        for name in ("dn_mask", "pc_mask"):
            mask = np.asarray(getattr(self, name))
            if mask.shape != pressure.shape or mask.dtype != np.bool_ or not np.any(mask):
                raise ValueError(f"{name} must be a non-empty boolean volume matching pressure")
        if np.any(self.dn_mask & self.pc_mask):
            raise ValueError("DN and PC masks must not overlap")
        affine = np.asarray(self.affine_mm, dtype=float)
        if affine.shape != (4, 4) or np.any(~np.isfinite(affine)):
            raise ValueError("affine_mm must be a finite 4x4 matrix")
        if abs(float(np.linalg.det(affine[:3, :3]))) < 1e-12:
            raise ValueError("affine_mm must be invertible")
        spacing = np.asarray(self.spacing_mm, dtype=float)
        if spacing.shape != (3,) or np.any(~np.isfinite(spacing)) or np.any(spacing <= 0):
            raise ValueError("spacing_mm must contain three positive finite values")
        if self.phase_rad is not None:
            phase = np.asarray(self.phase_rad, dtype=float)
            if phase.shape != pressure.shape or np.any(~np.isfinite(phase)):
                raise ValueError("phase_rad must be finite and match pressure")
        if self.field_grade not in SUPPORTED_FIELD_GRADES:
            raise ValueError("field_grade must be research or formal")
        if self.mask_evidence not in {"proxy", "registered"}:
            raise ValueError("mask_evidence must be proxy or registered")
        if self.field_grade == "formal" and self.mask_evidence != "registered":
            raise ValueError("formal fields require registered DN and PC masks")
        if not np.isfinite(self.carrier_freq_hz) or self.carrier_freq_hz <= 0:
            raise ValueError("carrier_freq_hz must be positive")
        if not np.isfinite(self.duty_cycle) or not 0 <= self.duty_cycle <= 1:
            raise ValueError("duty_cycle must be between zero and one")
        if not np.isfinite(self.temperature_rise_c) or self.temperature_rise_c < 0:
            raise ValueError("temperature_rise_c must be finite and non-negative")
        if not np.isfinite(self.registration_dice) or not 0 <= self.registration_dice <= 1:
            raise ValueError("registration_dice must be between zero and one")
        if not np.isfinite(self.registration_centroid_error_mm) or self.registration_centroid_error_mm < 0:
            raise ValueError("registration_centroid_error_mm must be non-negative")
        hull = np.asarray(self.response_pressure_hull_kpa, dtype=float)
        if hull.shape != (2,) or np.any(~np.isfinite(hull)) or hull[0] < 0 or hull[1] <= hull[0]:
            raise ValueError("response_pressure_hull_kpa must be an increasing non-negative interval")
        self.condition.validate()


@dataclass(frozen=True)
class MechanisticAudit:
    status: str
    eligible_for_formal_use: bool
    failures: tuple[str, ...]
    warnings: tuple[str, ...]
    metrics: Mapping[str, Any]


@dataclass(frozen=True)
class ThreeLevelConvergenceAudit:
    passed: bool
    failures: tuple[str, ...]
    comparisons: tuple[Mapping[str, float], ...]


@dataclass(frozen=True)
class ConditionSetAudit:
    status: str
    eligible_for_formal_use: bool
    failures: tuple[str, ...]
    condition_metrics: Mapping[str, Mapping[str, float]]


def build_anatomical_mapping(
    rows: Iterable[Mapping[str, Any]],
    *,
    coordinate_frame: str,
    anatomy_sha256: str,
) -> AnatomicalMappingContract:
    records = tuple(
        AnatomicalEntityRecord(
            anatomical_entity_id=str(row["anatomical_entity_id"]),
            population=str(row["population"]),
            placement_id=int(row["placement_id"]),
            gid=int(row["gid"]),
            coordinate_mm=tuple(float(value) for value in row["coordinate_mm"]),
        )
        for row in rows
    )
    contract = AnatomicalMappingContract(records, coordinate_frame, anatomy_sha256)
    contract.validate()
    return contract


def sample_mapping_pressure(
    field: MechanisticField3D,
    mapping: AnatomicalMappingContract,
) -> dict[str, float]:
    field.validate()
    mapping.validate()
    if mapping.anatomy_sha256 != field.condition.anatomy_sha256:
        raise ValueError("mapping anatomy hash does not match field anatomy hash")
    inverse = np.linalg.inv(np.asarray(field.affine_mm, dtype=float))
    sampled: dict[str, float] = {}
    for record in mapping.records:
        index_float = (inverse @ np.append(record.coordinate_mm, 1.0))[:3]
        index = np.rint(index_float).astype(int)
        if np.any(index < 0) or np.any(index >= np.asarray(field.pressure_peak_kpa.shape)):
            raise ValueError(f"anatomical entity is outside acoustic grid: {record.anatomical_entity_id}")
        sampled[record.anatomical_entity_id] = float(field.pressure_peak_kpa[tuple(index)])
    return sampled


def audit_mechanistic_field(
    field: MechanisticField3D,
    mapping: AnatomicalMappingContract | None = None,
    *,
    pc_to_dn_limit: float = 0.25,
    registration_dice_minimum: float = 0.80,
    registration_centroid_error_limit_mm: float = 0.25,
    temperature_limit_c: float = 1.0,
    mi_limit: float = 1.9,
    response_hull_fraction_minimum: float = 0.90,
) -> MechanisticAudit:
    field.validate()
    pressure = np.asarray(field.pressure_peak_kpa, dtype=float)
    dn_values = pressure[field.dn_mask]
    pc_values = pressure[field.pc_mask]
    dn_p50 = float(np.percentile(dn_values, 50))
    dn_p95 = float(np.percentile(dn_values, 95))
    pc_p95 = float(np.percentile(pc_values, 95))
    pc_ratio = pc_p95 / dn_p50 if dn_p50 > 0 else float("inf")
    peak_index = np.unravel_index(int(np.argmax(pressure)), pressure.shape)
    peak_in_dn = bool(field.dn_mask[peak_index])
    peak_world = _world_coordinate(peak_index, field.affine_mm)
    dn_centroid = _centroid_world(field.dn_mask, field.affine_mm)
    focus_error = float(np.linalg.norm(peak_world - dn_centroid))
    peak_mpa = float(np.max(pressure)) / 1000.0
    mi = peak_mpa / np.sqrt(field.carrier_freq_hz / 1e6)
    hull_low, hull_high = field.response_pressure_hull_kpa

    failures: list[str] = []
    warnings: list[str] = []
    if field.condition.condition_id == "dn_focus" and not peak_in_dn:
        failures.append("focus_peak_outside_dn")
    if field.condition.condition_id == "dn_focus" and pc_ratio > pc_to_dn_limit:
        failures.append("pc_off_target_ratio_exceeded")
    if field.registration_dice < registration_dice_minimum:
        failures.append("dn_registration_dice_below_limit")
    if field.registration_centroid_error_mm > registration_centroid_error_limit_mm:
        failures.append("dn_registration_centroid_error_exceeded")
    if field.temperature_rise_c > temperature_limit_c:
        failures.append("temperature_rise_limit_exceeded")
    if mi >= mi_limit:
        failures.append("mechanical_index_limit_exceeded")
    if field.mask_evidence != "registered":
        failures.append("registered_dn_pc_masks_required")
    if field.field_grade != "formal":
        failures.append("formal_field_grade_required")
    temperature_method = field.metadata.get("temperature_evidence_method")
    temperature_sha256 = field.metadata.get("temperature_evidence_sha256")
    temperature_protocol_matched = field.metadata.get("temperature_protocol_matched")
    temperature_license = field.metadata.get("temperature_evidence_license")
    if field.field_grade == "formal":
        if temperature_method not in FORMAL_TEMPERATURE_EVIDENCE_METHODS:
            failures.append("formal_temperature_evidence_method_required")
        if not _is_sha256(temperature_sha256):
            failures.append("formal_temperature_evidence_sha256_required")
        if temperature_protocol_matched is not True:
            failures.append("formal_temperature_protocol_match_required")
        if not isinstance(temperature_license, str) or not temperature_license.strip() or temperature_license.lower() in {"unknown", "unresolved"}:
            failures.append("formal_temperature_evidence_license_required")
        for prefix in ("anatomy", "material_map", "transducer"):
            if not _has_explicit_license(field.metadata.get(f"{prefix}_license_id")):
                failures.append(f"formal_{prefix}_license_required")
            if field.metadata.get(f"{prefix}_license_reuse_verified") is not True:
                failures.append(f"formal_{prefix}_license_reuse_verification_required")
        if field.metadata.get("anatomy_evidence_kind") not in FORMAL_ANATOMY_EVIDENCE_KINDS:
            failures.append("formal_anatomy_evidence_kind_required")
        if field.metadata.get("anatomy_subject_specific") is not True:
            failures.append("formal_anatomy_subject_specific_required")
        if not _is_sha256(field.metadata.get("dn_mask_source_sha256")):
            failures.append("formal_dn_mask_provenance_sha256_required")
        if not _is_sha256(field.metadata.get("pc_mask_source_sha256")):
            failures.append("formal_pc_mask_provenance_sha256_required")
        if not _is_sha256(field.metadata.get("anatomy_registration_transform_sha256")):
            failures.append("formal_anatomy_registration_transform_sha256_required")
        if not _is_sha256(field.metadata.get("anatomy_registration_audit_sha256")):
            failures.append("formal_anatomy_registration_audit_sha256_required")
        if field.metadata.get("anatomy_registration_protocol_matched") is not True:
            failures.append("formal_anatomy_registration_protocol_match_required")
        calibration_sha256 = field.metadata.get("calibration_evidence_sha256")
        calibration_error = field.metadata.get("calibration_pressure_error_fraction")
        if not _is_sha256(calibration_sha256):
            failures.append("formal_calibration_evidence_sha256_required")
        if not _has_explicit_license(field.metadata.get("calibration_evidence_license_id")):
            failures.append("formal_calibration_evidence_license_required")
        if field.metadata.get("calibration_license_reuse_verified") is not True:
            failures.append("formal_calibration_license_reuse_verification_required")
        if field.metadata.get("calibration_protocol_matched") is not True:
            failures.append("formal_calibration_protocol_match_required")
        if not isinstance(calibration_error, (int, float)) or not np.isfinite(calibration_error) or not 0 <= calibration_error <= 0.10:
            failures.append("formal_calibration_pressure_error_limit_required")
        if field.metadata.get("simulation_backend") not in FORMAL_SIMULATION_BACKENDS:
            failures.append("formal_kwave_backend_required")
        if not isinstance(field.metadata.get("simulation_backend_version"), str) or not field.metadata.get("simulation_backend_version", "").strip():
            failures.append("formal_simulation_backend_version_required")
        if not _is_sha256(field.metadata.get("field_generation_manifest_sha256")):
            failures.append("formal_field_generation_manifest_sha256_required")
        if not _is_sha256(field.metadata.get("grid_convergence_audit_sha256")):
            failures.append("formal_grid_convergence_audit_sha256_required")
        if field.metadata.get("raw_field_file_sha256") != field.condition.field_sha256:
            failures.append("formal_raw_field_sha256_mismatch")
        navigation_uncertainty_mm = field.metadata.get("navigation_uncertainty_mm")
        navigation_coverage = field.metadata.get("navigation_worst_case_1mm_dn_coverage_fraction")
        navigation_pc_ratio = field.metadata.get("navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio")
        if not _is_sha256(field.metadata.get("navigation_evidence_sha256")):
            failures.append("formal_navigation_evidence_sha256_required")
        if not _has_explicit_license(field.metadata.get("navigation_evidence_license_id")):
            failures.append("formal_navigation_evidence_license_required")
        if field.metadata.get("navigation_license_reuse_verified") is not True:
            failures.append("formal_navigation_license_reuse_verification_required")
        if field.metadata.get("navigation_protocol_matched") is not True:
            failures.append("formal_navigation_protocol_match_required")
        if (
            isinstance(navigation_uncertainty_mm, bool)
            or not isinstance(navigation_uncertainty_mm, (int, float))
            or not np.isfinite(navigation_uncertainty_mm)
            or not 0 <= navigation_uncertainty_mm <= FORMAL_NAVIGATION_UNCERTAINTY_LIMIT_MM
        ):
            failures.append("formal_navigation_uncertainty_limit_required")
        if not _is_sha256(field.metadata.get("navigation_shifted_field_manifest_sha256")):
            failures.append("formal_navigation_shifted_field_manifest_sha256_required")
        navigation_manifest_path = field.metadata.get("navigation_shifted_field_manifest_path")
        if not isinstance(navigation_manifest_path, str) or not navigation_manifest_path.strip():
            failures.append("formal_navigation_shifted_field_manifest_file_required")
        navigation_protocol_id = field.metadata.get("ultrasound_protocol_id")
        if not isinstance(navigation_protocol_id, str) or not navigation_protocol_id.strip():
            failures.append("formal_navigation_protocol_id_required")
        if not _is_sha256(field.metadata.get("navigation_sensitivity_1mm_audit_sha256")):
            failures.append("formal_navigation_1mm_audit_sha256_required")
        if not _is_sha256(field.metadata.get("navigation_sensitivity_3mm_audit_sha256")):
            failures.append("formal_navigation_3mm_audit_sha256_required")
        if (
            isinstance(navigation_coverage, bool)
            or not isinstance(navigation_coverage, (int, float))
            or not np.isfinite(navigation_coverage)
            or navigation_coverage < response_hull_fraction_minimum
        ):
            failures.append("formal_navigation_1mm_dn_coverage_required")
        if (
            isinstance(navigation_pc_ratio, bool)
            or not isinstance(navigation_pc_ratio, (int, float))
            or not np.isfinite(navigation_pc_ratio)
            or not 0 <= navigation_pc_ratio <= pc_to_dn_limit
        ):
            failures.append("formal_navigation_1mm_pc_selectivity_required")
        if field.metadata.get("navigation_3mm_failure_mode_characterized") is not True:
            failures.append("formal_navigation_3mm_failure_characterization_required")
        navigation_file_audit = None
        if (
            isinstance(navigation_manifest_path, str)
            and navigation_manifest_path.strip()
            and isinstance(navigation_protocol_id, str)
            and navigation_protocol_id.strip()
            and mapping is not None
        ):
            navigation_file_audit = audit_navigation_shifted_fields(
                navigation_manifest_path,
                expected_manifest_sha256=str(field.metadata.get("navigation_shifted_field_manifest_sha256", "")),
                nominal_field_sha256=field.condition.field_sha256,
                navigation_evidence_sha256=str(field.metadata.get("navigation_evidence_sha256", "")),
                protocol_id=navigation_protocol_id,
                coordinate_frame=mapping.coordinate_frame,
                anatomy_sha256=field.condition.anatomy_sha256,
                material_map_sha256=field.condition.material_map_sha256,
                transducer_sha256=field.condition.transducer_sha256,
                response_pressure_hull_kpa=field.response_pressure_hull_kpa,
                dn_coverage_minimum=response_hull_fraction_minimum,
                pc_to_dn_limit=pc_to_dn_limit,
                temperature_limit_c=temperature_limit_c,
                mi_limit=mi_limit,
            )
            failures.extend(navigation_file_audit.failures)
            actual_coverage = navigation_file_audit.metrics.get("worst_case_1mm_dn_coverage_fraction")
            actual_ratio = navigation_file_audit.metrics.get("worst_case_1mm_pc_p95_to_dn_p50_ratio")
            if actual_coverage is not None and (
                not _finite_number(navigation_coverage)
                or not np.isclose(float(navigation_coverage), float(actual_coverage), rtol=1e-8, atol=1e-10)
            ):
                failures.append("formal_navigation_1mm_dn_coverage_summary_mismatch")
            if actual_ratio is not None and (
                not _finite_number(navigation_pc_ratio)
                or not np.isclose(float(navigation_pc_ratio), float(actual_ratio), rtol=1e-8, atol=1e-10)
            ):
                failures.append("formal_navigation_1mm_pc_selectivity_summary_mismatch")
    elif temperature_method not in FORMAL_TEMPERATURE_EVIDENCE_METHODS:
        warnings.append("temperature value has no formal measured or validated-simulation provenance")

    mapping_fraction = 0.0
    mapping_count = 0
    if mapping is None:
        failures.append("anatomical_mapping_required")
    else:
        sampled = sample_mapping_pressure(field, mapping)
        dn_samples = [
            sampled[record.anatomical_entity_id]
            for record in mapping.records
            if record.population.startswith("dn_")
        ]
        if not dn_samples:
            failures.append("dn_mapping_records_required")
        else:
            mapping_count = len(dn_samples)
            mapping_fraction = float(
                np.mean((np.asarray(dn_samples) >= hull_low) & (np.asarray(dn_samples) <= hull_high))
            )
            if (
                field.condition.condition_id == "dn_focus"
                and mapping_fraction < response_hull_fraction_minimum
            ):
                failures.append("dn_response_hull_coverage_below_limit")

    if field.field_grade == "research":
        warnings.append("research-grade fields are never eligible for formal use")
    metrics = {
        "dn_pressure_p50_kpa": dn_p50,
        "dn_pressure_p95_kpa": dn_p95,
        "pc_pressure_p95_kpa": pc_p95,
        "pc_p95_to_dn_p50_ratio": pc_ratio,
        "peak_pressure_kpa": float(np.max(pressure)),
        "focus_centroid_error_mm": focus_error,
        "minus_6db_volume_mm3": _focal_volume_mm3(pressure, field.spacing_mm),
        "mechanical_index": mi,
        "temperature_rise_c": float(field.temperature_rise_c),
        "temperature_evidence_method": temperature_method,
        "temperature_protocol_matched": temperature_protocol_matched is True,
        "temperature_evidence_sha256_valid": _is_sha256(temperature_sha256),
        "temperature_evidence_license_present": isinstance(temperature_license, str) and bool(temperature_license.strip()),
        "formal_acoustic_source_licenses_complete": all(
            _has_explicit_license(field.metadata.get(f"{prefix}_license_id"))
            and field.metadata.get(f"{prefix}_license_reuse_verified") is True
            for prefix in ("anatomy", "material_map", "transducer")
        ),
        "anatomy_evidence_kind": field.metadata.get("anatomy_evidence_kind"),
        "anatomy_subject_specific": field.metadata.get("anatomy_subject_specific") is True,
        "dn_mask_source_sha256_valid": _is_sha256(field.metadata.get("dn_mask_source_sha256")),
        "pc_mask_source_sha256_valid": _is_sha256(field.metadata.get("pc_mask_source_sha256")),
        "anatomy_registration_protocol_matched": field.metadata.get("anatomy_registration_protocol_matched") is True,
        "calibration_pressure_error_fraction": field.metadata.get("calibration_pressure_error_fraction"),
        "calibration_protocol_matched": field.metadata.get("calibration_protocol_matched") is True,
        "simulation_backend": field.metadata.get("simulation_backend"),
        "grid_convergence_audit_sha256_valid": _is_sha256(field.metadata.get("grid_convergence_audit_sha256")),
        "raw_field_sha256_matches_condition": field.metadata.get("raw_field_file_sha256") == field.condition.field_sha256,
        "navigation_evidence_sha256_valid": _is_sha256(field.metadata.get("navigation_evidence_sha256")),
        "navigation_evidence_license_present": _has_explicit_license(field.metadata.get("navigation_evidence_license_id")),
        "navigation_protocol_matched": field.metadata.get("navigation_protocol_matched") is True,
        "navigation_uncertainty_mm": field.metadata.get("navigation_uncertainty_mm"),
        "navigation_shifted_field_manifest_sha256_valid": _is_sha256(field.metadata.get("navigation_shifted_field_manifest_sha256")),
        "navigation_sensitivity_1mm_audit_sha256_valid": _is_sha256(field.metadata.get("navigation_sensitivity_1mm_audit_sha256")),
        "navigation_sensitivity_3mm_audit_sha256_valid": _is_sha256(field.metadata.get("navigation_sensitivity_3mm_audit_sha256")),
        "navigation_worst_case_1mm_dn_coverage_fraction": field.metadata.get("navigation_worst_case_1mm_dn_coverage_fraction"),
        "navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio": field.metadata.get("navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio"),
        "navigation_3mm_failure_mode_characterized": field.metadata.get("navigation_3mm_failure_mode_characterized") is True,
        "dn_response_hull_fraction": mapping_fraction,
        "dn_mapping_count": mapping_count,
    }
    if field.field_grade == "formal" and "navigation_file_audit" in locals() and navigation_file_audit is not None:
        metrics["navigation_shifted_field_file_audit_passed"] = navigation_file_audit.passed
        metrics["navigation_shifted_field_recalculated_metrics"] = navigation_file_audit.metrics
    eligible = not failures
    return MechanisticAudit(
        status=ACOUSTIC_TARGETING_READY if eligible else ACOUSTIC_TARGETING_BLOCKED,
        eligible_for_formal_use=eligible,
        failures=tuple(sorted(set(failures))),
        warnings=tuple(warnings),
        metrics=metrics,
    )


def audit_three_level_convergence(
    fields: Sequence[MechanisticField3D],
    *,
    dn_p50_relative_limit: float = 0.05,
    centroid_shift_limit_mm: float = 0.1,
    focal_volume_relative_limit: float = 0.10,
) -> ThreeLevelConvergenceAudit:
    if len(fields) != 3:
        raise ValueError("three convergence levels are required")
    for field in fields:
        field.validate()
        if field.condition.condition_id != "dn_focus":
            raise ValueError("convergence audit only accepts dn_focus fields")
    mean_spacing = [float(np.mean(field.spacing_mm)) for field in fields]
    if not (mean_spacing[0] > mean_spacing[1] > mean_spacing[2]):
        raise ValueError("convergence fields must be ordered coarse to fine")

    failures: list[str] = []
    comparisons: list[Mapping[str, float]] = []
    for coarse, fine in zip(fields[:-1], fields[1:]):
        coarse_dn = float(np.percentile(coarse.pressure_peak_kpa[coarse.dn_mask], 50))
        fine_dn = float(np.percentile(fine.pressure_peak_kpa[fine.dn_mask], 50))
        dn_change = abs(fine_dn - coarse_dn) / max(abs(fine_dn), 1e-12)
        coarse_peak = np.unravel_index(int(np.argmax(coarse.pressure_peak_kpa)), coarse.pressure_peak_kpa.shape)
        fine_peak = np.unravel_index(int(np.argmax(fine.pressure_peak_kpa)), fine.pressure_peak_kpa.shape)
        centroid_shift = float(
            np.linalg.norm(
                _world_coordinate(fine_peak, fine.affine_mm)
                - _world_coordinate(coarse_peak, coarse.affine_mm)
            )
        )
        coarse_volume = _focal_volume_mm3(coarse.pressure_peak_kpa, coarse.spacing_mm)
        fine_volume = _focal_volume_mm3(fine.pressure_peak_kpa, fine.spacing_mm)
        volume_change = abs(fine_volume - coarse_volume) / max(abs(fine_volume), 1e-12)
        comparisons.append(
            {
                "coarse_spacing_mm": float(np.mean(coarse.spacing_mm)),
                "fine_spacing_mm": float(np.mean(fine.spacing_mm)),
                "dn_p50_relative_change": dn_change,
                "focus_centroid_shift_mm": centroid_shift,
                "focal_volume_relative_change": volume_change,
            }
        )
        if dn_change >= dn_p50_relative_limit:
            failures.append("dn_p50_not_converged")
        if centroid_shift >= centroid_shift_limit_mm:
            failures.append("focus_centroid_not_converged")
        if volume_change >= focal_volume_relative_limit:
            failures.append("focal_volume_not_converged")
    return ThreeLevelConvergenceAudit(not failures, tuple(sorted(set(failures))), tuple(comparisons))


def audit_condition_set(
    fields: Mapping[str, MechanisticField3D],
    convergence: ThreeLevelConvergenceAudit,
    field_audits: Mapping[str, MechanisticAudit],
    *,
    sham_peak_fraction_limit: float = 0.01,
    off_focus_dn_p95_fraction_limit: float = 0.50,
) -> ConditionSetAudit:
    missing = sorted(set(REQUIRED_CONDITIONS) - set(fields))
    failures = [f"missing_condition:{name}" for name in missing]
    if missing:
        return ConditionSetAudit(ACOUSTIC_TARGETING_BLOCKED, False, tuple(failures), {})

    for field in fields.values():
        field.validate()
    reference = fields["dn_focus"]
    shared_attributes = ("transducer_sha256", "anatomy_sha256", "material_map_sha256")
    for name, field in fields.items():
        if field.pressure_peak_kpa.shape != reference.pressure_peak_kpa.shape:
            failures.append(f"grid_shape_mismatch:{name}")
        if not np.allclose(field.affine_mm, reference.affine_mm) or not np.allclose(
            field.spacing_mm, reference.spacing_mm
        ):
            failures.append(f"grid_geometry_mismatch:{name}")
        for attribute in shared_attributes:
            if getattr(field.condition, attribute) != getattr(reference.condition, attribute):
                failures.append(f"shared_provenance_mismatch:{name}:{attribute}")

    focus_peak = float(np.max(reference.pressure_peak_kpa))
    sham_peak = float(np.max(fields["sham"].pressure_peak_kpa))
    if sham_peak > focus_peak * sham_peak_fraction_limit:
        failures.append("sham_pressure_exceeded")
    focus_dn_p95 = float(np.percentile(reference.pressure_peak_kpa[reference.dn_mask], 95))
    condition_metrics: dict[str, Mapping[str, float]] = {}
    for name, field in fields.items():
        dn_p95 = float(np.percentile(field.pressure_peak_kpa[field.dn_mask], 95))
        condition_metrics[name] = {
            "peak_pressure_kpa": float(np.max(field.pressure_peak_kpa)),
            "dn_pressure_p95_kpa": dn_p95,
            "target_offset_mm": float(np.linalg.norm(field.condition.target_offset_mm)),
        }
        if name.startswith("off_focus"):
            focal_width = max(float(reference.metadata.get("lateral_fwhm_mm", 0.0)), 1e-12)
            if np.linalg.norm(field.condition.target_offset_mm) < focal_width:
                failures.append(f"off_focus_shift_below_fwhm:{name}")
            if dn_p95 >= focus_dn_p95 * off_focus_dn_p95_fraction_limit:
                failures.append(f"off_focus_dn_pressure_not_reduced:{name}")

    if not convergence.passed:
        failures.append("three_level_convergence_failed")
    for name in REQUIRED_CONDITIONS:
        audit = field_audits.get(name)
        if audit is None or not audit.eligible_for_formal_use:
            failures.append(f"field_not_formally_eligible:{name}")

    eligible = not failures
    return ConditionSetAudit(
        ACOUSTIC_TARGETING_READY if eligible else ACOUSTIC_TARGETING_BLOCKED,
        eligible,
        tuple(sorted(set(failures))),
        condition_metrics,
    )


def load_synthetic_mechanistic_fixture(path: str | Path) -> dict[str, Any]:
    fixture_path = Path(path)
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    if payload.get("fixture_kind") != "deterministic_synthetic_mechanistic_field":
        raise ValueError("unsupported mechanistic fixture kind")
    if payload.get("schema_version") != MECHANISTIC_FIELD_SCHEMA_VERSION:
        raise ValueError("unsupported mechanistic fixture schema_version")

    shape = tuple(int(value) for value in payload["grid"]["shape"])
    spacing = np.asarray(payload["grid"]["spacing_mm"], dtype=float)
    origin = np.asarray(payload["grid"]["origin_mm"], dtype=float)
    affine = np.eye(4, dtype=float)
    affine[:3, :3] = np.diag(spacing)
    affine[:3, 3] = origin
    indices = np.indices(shape, dtype=float)
    world = indices * spacing[:, None, None, None] + origin[:, None, None, None]

    def ellipsoid(specification: Mapping[str, Any]) -> np.ndarray:
        center = np.asarray(specification["center_mm"], dtype=float)
        radii = np.asarray(specification["radii_mm"], dtype=float)
        distance = sum(((world[axis] - center[axis]) / radii[axis]) ** 2 for axis in range(3))
        return np.asarray(distance <= 1.0, dtype=bool)

    dn_mask = ellipsoid(payload["masks"]["dn"])
    pc_mask = ellipsoid(payload["masks"]["pc"])
    if np.any(dn_mask & pc_mask):
        raise ValueError("synthetic fixture masks overlap")

    hashes = payload["shared_hashes"]
    fields: dict[str, MechanisticField3D] = {}
    for condition_id, specification in payload["conditions"].items():
        center = np.asarray(specification["center_mm"], dtype=float)
        sigma = np.asarray(specification["sigma_mm"], dtype=float)
        squared = sum(((world[axis] - center[axis]) / sigma[axis]) ** 2 for axis in range(3))
        pressure = float(specification["peak_kpa"]) * np.exp(-0.5 * squared)
        condition_payload = {
            "condition_id": condition_id,
            "center_mm": list(center),
            "peak_kpa": specification["peak_kpa"],
            "fixture_sha256": _canonical_sha256(payload),
        }
        condition = MechanisticCondition(
            condition_id=condition_id,
            target_offset_mm=tuple(float(value) for value in specification["target_offset_mm"]),
            field_sha256=_canonical_sha256(condition_payload),
            transducer_sha256=hashes["transducer_sha256"],
            anatomy_sha256=hashes["anatomy_sha256"],
            material_map_sha256=hashes["material_map_sha256"],
        )
        field = MechanisticField3D(
            pressure_peak_kpa=pressure,
            dn_mask=dn_mask,
            pc_mask=pc_mask,
            affine_mm=affine,
            spacing_mm=spacing,
            carrier_freq_hz=float(payload["acoustics"]["carrier_freq_hz"]),
            duty_cycle=float(payload["acoustics"]["duty_cycle"]),
            temperature_rise_c=float(specification["temperature_rise_c"]),
            registration_dice=float(payload["registration"]["dice"]),
            registration_centroid_error_mm=float(payload["registration"]["centroid_error_mm"]),
            response_pressure_hull_kpa=tuple(payload["acoustics"]["response_pressure_hull_kpa"]),
            field_grade=payload["field_grade"],
            mask_evidence=payload["mask_evidence"],
            condition=condition,
            metadata={
                "fixture_only": True,
                "lateral_fwhm_mm": float(payload["acoustics"]["lateral_fwhm_mm"]),
                "claim_boundary": payload["claim_boundary"],
            },
        )
        field.validate()
        fields[condition_id] = field

    mapping = build_anatomical_mapping(
        payload["mapping"],
        coordinate_frame=payload["coordinate_frame"],
        anatomy_sha256=hashes["anatomy_sha256"],
    )
    return {"fields": fields, "mapping": mapping, "payload": payload}
