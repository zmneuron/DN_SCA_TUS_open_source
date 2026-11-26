from __future__ import annotations

import json

import h5py

from dn_sca_tus.acoustics3d.navigation import audit_navigation_shifted_fields, sha256_file
from navigation_shifted_field_fixtures import build_shifted_field_fixture, rewrite_manifest


def test_complete_shifted_field_manifest_recomputes_and_passes(tmp_path):
    manifest_path, arguments = build_shifted_field_fixture(tmp_path)
    audit = audit_navigation_shifted_fields(manifest_path, **arguments)
    assert audit.passed is True
    assert audit.failures == ()
    assert audit.metrics["worst_case_1mm_dn_coverage_fraction"] == 1.0
    assert audit.metrics["worst_case_1mm_pc_p95_to_dn_p50_ratio"] == 0.1
    assert len(audit.metrics["three_mm_failed_directions"]) == 6


def test_missing_direction_and_field_hash_mismatch_are_rejected(tmp_path):
    manifest_path, arguments = build_shifted_field_fixture(tmp_path)
    payload = json.loads(manifest_path.read_text())
    removed = payload["shifted_fields"].pop()
    payload["shifted_fields"][0]["sha256"] = "0" * 64
    arguments["expected_manifest_sha256"] = rewrite_manifest(manifest_path, payload)
    audit = audit_navigation_shifted_fields(manifest_path, **arguments)
    assert "formal_navigation_shifted_field_direction_set_incomplete" in audit.failures
    assert "formal_navigation_shifted_field_hash_mismatch" in audit.failures
    assert removed["direction"] not in {
        record["direction"] for record in audit.metrics["recalculated_fields"] if record["offset_mm"] == 3.0
    }


def test_claimed_metrics_cannot_override_recalculated_field_metrics(tmp_path):
    manifest_path, arguments = build_shifted_field_fixture(tmp_path)
    payload = json.loads(manifest_path.read_text())
    payload["shifted_fields"][0]["metrics"]["dn_coverage_fraction"] = 0.01
    arguments["expected_manifest_sha256"] = rewrite_manifest(manifest_path, payload)
    audit = audit_navigation_shifted_fields(manifest_path, **arguments)
    assert "formal_navigation_shifted_field_summary_metric_mismatch" in audit.failures
    assert audit.metrics["worst_case_1mm_dn_coverage_fraction"] == 1.0


def test_array_roll_proxy_and_unhashed_solver_manifest_are_rejected(tmp_path):
    manifest_path, arguments = build_shifted_field_fixture(tmp_path)
    payload = json.loads(manifest_path.read_text())
    entry = payload["shifted_fields"][0]
    field_path = tmp_path / entry["path"]
    with h5py.File(field_path, "r+") as handle:
        handle.attrs["solver_execution_mode"] = "array_roll"
    entry["sha256"] = sha256_file(field_path)
    solver_path = tmp_path / entry["solver_run_manifest_path"]
    solver_path.write_text("tampered", encoding="utf-8")
    arguments["expected_manifest_sha256"] = rewrite_manifest(manifest_path, payload)
    audit = audit_navigation_shifted_fields(manifest_path, **arguments)
    assert "formal_navigation_full_physics_resimulation_required" in audit.failures
    assert "formal_navigation_solver_run_manifest_hash_mismatch" in audit.failures


def test_single_one_mm_failure_blocks_worst_case_gate(tmp_path):
    manifest_path, arguments = build_shifted_field_fixture(tmp_path)
    payload = json.loads(manifest_path.read_text())
    entry = next(item for item in payload["shifted_fields"] if item["offset_mm"] == 1.0)
    field_path = tmp_path / entry["path"]
    with h5py.File(field_path, "r+") as handle:
        pressure = handle["pressure_peak_kpa"][:]
        dn_mask = handle["masks/dn"][:].astype(bool)
        pressure[dn_mask] = 50.0
        handle["pressure_peak_kpa"][:] = pressure
    entry["sha256"] = sha256_file(field_path)
    entry["metrics"]["dn_coverage_fraction"] = 0.0
    entry["metrics"]["dn_p50_kpa"] = 50.0
    entry["metrics"]["pc_p95_to_dn_p50_ratio"] = 0.2
    entry["metrics"]["mechanical_index"] = 0.05 / (0.5 ** 0.5)
    arguments["expected_manifest_sha256"] = rewrite_manifest(manifest_path, payload)
    audit = audit_navigation_shifted_fields(manifest_path, **arguments)
    assert "formal_navigation_1mm_dn_coverage_required" in audit.failures
    assert audit.metrics["worst_case_1mm_dn_coverage_fraction"] == 0.0
