from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from navigation_shifted_field_fixtures import build_shifted_field_fixture

from dn_sca_tus.acoustics3d import (
    ACOUSTIC_TARGETING_BLOCKED,
    AnatomicalEntityRecord,
    AnatomicalMappingContract,
    audit_condition_set,
    audit_mechanistic_field,
    audit_three_level_convergence,
    load_synthetic_mechanistic_fixture,
    sample_mapping_pressure,
)


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "assets/acoustic/mechanistic/synthetic_mechanistic_field_fixture.json"


def loaded():
    return load_synthetic_mechanistic_fixture(FIXTURE)


def test_stable_mapping_contract_is_order_independent_and_resolves_gid() -> None:
    mapping = loaded()["mapping"]
    reversed_mapping = AnatomicalMappingContract(
        tuple(reversed(mapping.records)),
        mapping.coordinate_frame,
        mapping.anatomy_sha256,
    )
    assert mapping.contract_sha256 == reversed_mapping.contract_sha256
    assert mapping.gid_for("dn_inhibitory_local", 0) == 2001


def test_mapping_rejects_duplicate_entity_placement_and_gid() -> None:
    mapping = loaded()["mapping"]
    first = mapping.records[0]
    with pytest.raises(ValueError, match="duplicate anatomical_entity_id"):
        AnatomicalMappingContract(
            mapping.records + (replace(first, gid=9001, placement_id=9),),
            mapping.coordinate_frame,
            mapping.anatomy_sha256,
        ).validate()
    with pytest.raises(ValueError, match="duplicate population/placement_id"):
        AnatomicalMappingContract(
            mapping.records + (replace(first, anatomical_entity_id="new", gid=9001),),
            mapping.coordinate_frame,
            mapping.anatomy_sha256,
        ).validate()
    with pytest.raises(ValueError, match="duplicate GID"):
        AnatomicalMappingContract(
            mapping.records
            + (replace(first, anatomical_entity_id="new", placement_id=9),),
            mapping.coordinate_frame,
            mapping.anatomy_sha256,
        ).validate()


def test_pressure_sampling_fails_closed_for_hash_and_grid_mismatch() -> None:
    bundle = loaded()
    field = bundle["fields"]["dn_focus"]
    mapping = bundle["mapping"]
    samples = sample_mapping_pressure(field, mapping)
    assert samples["dn-e-000"] == pytest.approx(220.0)

    bad_hash = replace(mapping, anatomy_sha256="9" * 64)
    with pytest.raises(ValueError, match="anatomy hash"):
        sample_mapping_pressure(field, bad_hash)

    outside = AnatomicalEntityRecord("outside", "dn_excitatory_glutamatergic", 99, 9999, (99, 99, 99))
    bad_grid = replace(mapping, records=mapping.records + (outside,))
    with pytest.raises(ValueError, match="outside acoustic grid"):
        sample_mapping_pressure(field, bad_grid)


def test_research_fixture_remains_blocked_even_when_numeric_focus_is_plausible() -> None:
    bundle = loaded()
    report = audit_mechanistic_field(bundle["fields"]["dn_focus"], bundle["mapping"])
    assert report.status == ACOUSTIC_TARGETING_BLOCKED
    assert not report.eligible_for_formal_use
    assert "registered_dn_pc_masks_required" in report.failures
    assert "formal_field_grade_required" in report.failures
    assert report.metrics["pc_p95_to_dn_p50_ratio"] <= 0.25
    assert "temperature value has no formal measured or validated-simulation provenance" in report.warnings


def test_atlas_prior_cannot_impersonate_subject_specific_formal_anatomy() -> None:
    bundle = loaded()
    base = bundle["fields"]["dn_focus"]
    field = replace(
        base,
        field_grade="formal",
        mask_evidence="registered",
        metadata={
            "anatomy_license_id": "CC-BY-4.0",
            "anatomy_license_reuse_verified": True,
            "anatomy_evidence_kind": "atlas_prior",
            "anatomy_subject_specific": False,
        },
    )
    report = audit_mechanistic_field(field, bundle["mapping"])
    assert "formal_anatomy_evidence_kind_required" in report.failures
    assert "formal_anatomy_subject_specific_required" in report.failures
    assert "formal_dn_mask_provenance_sha256_required" in report.failures
    assert "formal_pc_mask_provenance_sha256_required" in report.failures
    assert "formal_anatomy_registration_transform_sha256_required" in report.failures
    assert "formal_anatomy_registration_audit_sha256_required" in report.failures
    assert "formal_anatomy_registration_protocol_match_required" in report.failures


def test_formal_field_requires_temperature_provenance_not_just_a_number() -> None:
    bundle = loaded()
    field = replace(
        bundle["fields"]["dn_focus"],
        field_grade="formal",
        mask_evidence="registered",
        metadata={},
    )
    report = audit_mechanistic_field(field, bundle["mapping"])
    assert "formal_temperature_evidence_method_required" in report.failures
    assert "formal_temperature_evidence_sha256_required" in report.failures
    assert "formal_temperature_protocol_match_required" in report.failures
    assert "formal_temperature_evidence_license_required" in report.failures


def test_formal_temperature_provenance_fields_remove_provenance_failures() -> None:
    bundle = loaded()
    field = replace(
        bundle["fields"]["dn_focus"],
        field_grade="formal",
        mask_evidence="registered",
        metadata={
            "temperature_evidence_method": "measured_in_situ",
            "temperature_evidence_sha256": "a" * 64,
            "temperature_protocol_matched": True,
            "temperature_evidence_license": "CC-BY-4.0",
        },
    )
    report = audit_mechanistic_field(field, bundle["mapping"])
    assert not any(failure.startswith("formal_temperature_") for failure in report.failures)
    assert report.metrics["temperature_evidence_method"] == "measured_in_situ"
    assert report.metrics["temperature_protocol_matched"] is True


def test_formal_field_requires_license_calibration_backend_and_convergence_provenance() -> None:
    bundle = loaded()
    field = replace(
        bundle["fields"]["dn_focus"],
        field_grade="formal",
        mask_evidence="registered",
        metadata={
            "temperature_evidence_method": "measured_in_situ",
            "temperature_evidence_sha256": "a" * 64,
            "temperature_protocol_matched": True,
            "temperature_evidence_license": "CC-BY-4.0",
        },
    )
    report = audit_mechanistic_field(field, bundle["mapping"])
    expected = {
        "formal_anatomy_license_required",
        "formal_material_map_license_required",
        "formal_transducer_license_required",
        "formal_calibration_evidence_sha256_required",
        "formal_calibration_protocol_match_required",
        "formal_calibration_pressure_error_limit_required",
        "formal_kwave_backend_required",
        "formal_simulation_backend_version_required",
        "formal_field_generation_manifest_sha256_required",
        "formal_grid_convergence_audit_sha256_required",
        "formal_raw_field_sha256_mismatch",
        "formal_navigation_evidence_sha256_required",
        "formal_navigation_protocol_match_required",
        "formal_navigation_uncertainty_limit_required",
        "formal_navigation_shifted_field_manifest_sha256_required",
        "formal_navigation_1mm_audit_sha256_required",
        "formal_navigation_3mm_audit_sha256_required",
        "formal_navigation_1mm_dn_coverage_required",
        "formal_navigation_1mm_pc_selectivity_required",
        "formal_navigation_3mm_failure_characterization_required",
    }
    assert expected.issubset(set(report.failures))


def test_complete_formal_acoustic_provenance_removes_provenance_failures(tmp_path) -> None:
    bundle = loaded()
    base = bundle["fields"]["dn_focus"]
    manifest_path, navigation_arguments = build_shifted_field_fixture(
        tmp_path,
        nominal_field_sha256=base.condition.field_sha256,
        navigation_evidence_sha256="e" * 64,
        protocol_id="dn-enhancement-v1",
        coordinate_frame=bundle["mapping"].coordinate_frame,
        anatomy_sha256=base.condition.anatomy_sha256,
        material_map_sha256=base.condition.material_map_sha256,
        transducer_sha256=base.condition.transducer_sha256,
        response_pressure_hull_kpa=base.response_pressure_hull_kpa,
    )
    metadata = {
        "temperature_evidence_method": "validated_bioheat_simulation",
        "temperature_evidence_sha256": "a" * 64,
        "temperature_protocol_matched": True,
        "temperature_evidence_license": "CC-BY-4.0",
        "anatomy_license_id": "CC-BY-4.0",
        "anatomy_license_reuse_verified": True,
        "anatomy_evidence_kind": "subject_specific_ct_mri_registered",
        "anatomy_subject_specific": True,
        "dn_mask_source_sha256": "5" * 64,
        "pc_mask_source_sha256": "6" * 64,
        "anatomy_registration_transform_sha256": "7" * 64,
        "anatomy_registration_audit_sha256": "8" * 64,
        "anatomy_registration_protocol_matched": True,
        "material_map_license_id": "CC-BY-4.0",
        "material_map_license_reuse_verified": True,
        "transducer_license_id": "CC-BY-4.0",
        "transducer_license_reuse_verified": True,
        "calibration_evidence_sha256": "b" * 64,
        "calibration_evidence_license_id": "CC-BY-4.0",
        "calibration_license_reuse_verified": True,
        "calibration_protocol_matched": True,
        "calibration_pressure_error_fraction": 0.10,
        "simulation_backend": "kwave_python_cpu",
        "simulation_backend_version": "1.4.0",
        "field_generation_manifest_sha256": "c" * 64,
        "grid_convergence_audit_sha256": "d" * 64,
        "raw_field_file_sha256": base.condition.field_sha256,
        "navigation_evidence_sha256": "e" * 64,
        "navigation_evidence_license_id": "CC-BY-4.0",
        "navigation_license_reuse_verified": True,
        "navigation_protocol_matched": True,
        "navigation_uncertainty_mm": 1.0,
        "navigation_shifted_field_manifest_sha256": navigation_arguments["expected_manifest_sha256"],
        "navigation_shifted_field_manifest_path": str(manifest_path),
        "ultrasound_protocol_id": "dn-enhancement-v1",
        "navigation_sensitivity_1mm_audit_sha256": "1" * 64,
        "navigation_sensitivity_3mm_audit_sha256": "2" * 64,
        "navigation_worst_case_1mm_dn_coverage_fraction": 1.0,
        "navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio": 0.10,
        "navigation_3mm_failure_mode_characterized": True,
    }
    field = replace(base, field_grade="formal", mask_evidence="registered", metadata=metadata)
    report = audit_mechanistic_field(field, bundle["mapping"])
    provenance_prefixes = (
        "formal_anatomy_",
        "formal_material_map_",
        "formal_transducer_",
        "formal_calibration_",
        "formal_kwave_",
        "formal_simulation_",
        "formal_field_generation_",
        "formal_grid_convergence_",
        "formal_raw_field_",
        "formal_temperature_",
        "formal_navigation_",
    )
    assert not any(failure.startswith(provenance_prefixes) for failure in report.failures)
    assert report.metrics["formal_acoustic_source_licenses_complete"] is True
    assert report.metrics["calibration_pressure_error_fraction"] == 0.10
    assert report.metrics["raw_field_sha256_matches_condition"] is True
    assert report.metrics["navigation_uncertainty_mm"] == 1.0
    assert report.metrics["navigation_shifted_field_file_audit_passed"] is True
    assert report.metrics["navigation_3mm_failure_mode_characterized"] is True


def test_dn_pc_spatial_gates_detect_off_target_exposure() -> None:
    bundle = loaded()
    focus = bundle["fields"]["dn_focus"]
    broad = np.full_like(focus.pressure_peak_kpa, 200.0)
    failed = audit_mechanistic_field(
        replace(focus, pressure_peak_kpa=broad),
        bundle["mapping"],
    )
    assert "pc_off_target_ratio_exceeded" in failed.failures


def convergence_fields():
    bundle = loaded()
    base = bundle["fields"]["dn_focus"]
    fields = []
    center = np.asarray(base.pressure_peak_kpa.shape) // 2
    flat_distance_order = np.argsort(
        np.sum((np.indices(base.pressure_peak_kpa.shape).reshape(3, -1).T - center) ** 2, axis=1)
    )
    for spacing, scale, focal_voxels in (
        (0.75, 0.98, 8),
        (0.6, 0.99, 16),
        (0.5, 1.0, 27),
    ):
        pressure = np.zeros_like(base.pressure_peak_kpa)
        pressure.flat[flat_distance_order[:focal_voxels]] = 165.0 * scale
        pressure[tuple(center)] = 220.0 * scale
        dn_mask = pressure > 0
        affine = np.diag([spacing, spacing, spacing, 1.0])
        affine[:3, 3] = -center * spacing
        fields.append(
            replace(
                base,
                pressure_peak_kpa=pressure,
                dn_mask=dn_mask,
                spacing_mm=np.asarray([spacing, spacing, spacing]),
                affine_mm=affine,
            )
        )
    return fields


def test_three_level_convergence_requires_exactly_three_ordered_levels() -> None:
    fields = convergence_fields()
    report = audit_three_level_convergence(fields)
    assert report.passed
    assert len(report.comparisons) == 2
    with pytest.raises(ValueError, match="three convergence levels"):
        audit_three_level_convergence(fields[:2])
    with pytest.raises(ValueError, match="coarse to fine"):
        audit_three_level_convergence(list(reversed(fields)))


def test_condition_set_requires_focus_sham_two_off_focus_and_formal_audits() -> None:
    bundle = loaded()
    fields = bundle["fields"]
    convergence = audit_three_level_convergence(convergence_fields())
    audits = {
        name: audit_mechanistic_field(field, bundle["mapping"])
        for name, field in fields.items()
    }
    report = audit_condition_set(fields, convergence, audits)
    assert report.status == ACOUSTIC_TARGETING_BLOCKED
    assert not report.eligible_for_formal_use
    assert "field_not_formally_eligible:dn_focus" in report.failures
    assert set(report.condition_metrics) == {
        "dn_focus",
        "sham",
        "off_focus_lateral",
        "off_focus_axial",
    }

    missing = audit_condition_set(
        {name: field for name, field in fields.items() if name != "off_focus_axial"},
        convergence,
        audits,
    )
    assert "missing_condition:off_focus_axial" in missing.failures
