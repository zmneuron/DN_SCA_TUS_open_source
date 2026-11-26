import hashlib
import json
import stat
from pathlib import Path

from scripts.research.build_dn_inhibitory_subtype_evidence import (
    DEFAULT_DOWNLOAD_AUDIT,
    DEFAULT_OUTPUT,
    ROOT,
    build_download_audit,
    build_evidence,
)


def test_normal_i1_prior_does_not_enable_disease_or_ultrasound_fit():
    payload = build_evidence()
    gates = payload["evidence_gates"]
    assert gates["dn_i_no_identity_prior_available"] is True
    assert gates["dn_i_no_projection_identity_formally_verified"] is False
    assert gates["disease_dn_i_no_prior_available"] is False
    assert gates["disease_subtype_parameter_fit_allowed"] is False
    assert gates["direct_dn_tus_calibration_allowed"] is False


def test_i2_i3_are_not_automatically_mapped_to_dn_i_local():
    payload = build_evidence()
    identity = payload["normal_identity_evidence"]["classes"]
    assert identity["i2"]["model_mapping"] == "no_unique_DN_I_local_mapping"
    assert identity["i3"]["model_mapping"] == "no_unique_DN_I_local_mapping"
    assert payload["evidence_gates"]["dn_i_local_unique_identity_prior_available"] is False


def test_gse215336_is_rejected_as_deep_nuclei_subtype_disease_evidence():
    payload = build_evidence()
    disease = payload["disease_dataset_audit"]
    assert disease["accession"] == "GSE215336"
    assert disease["deep_cerebellar_nuclei_anatomical_subtype_data"] is False
    assert disease["disease_subtype_parameter_fit_allowed"] is False
    assert "whole cerebellum" in disease["rejection_reason"]


def test_complete_matrix_allows_identity_audit_but_not_functional_fit():
    payload = build_evidence()
    availability = payload["raw_data_availability"]
    assert availability["complete_local_matrix_present"] is True
    assert availability["raw_matrix_analyzed"] is True
    assert availability["cell_level_analysis_claim_allowed"] is True
    assert availability["animal_level_inference_allowed"] is False
    assert availability["functional_or_ultrasound_parameter_estimation_allowed"] is False
    assert payload["evidence_gates"]["normal_subtype_cell_level_matrix_available"] is True
    assert build_download_audit()["partial_files_retained"] == []


def test_generated_assets_are_hashed_and_read_only():
    payload = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    assert DEFAULT_DOWNLOAD_AUDIT.is_file()
    for relative_path, expected_hash in payload["source_hashes"].items():
        path = ROOT / relative_path
        assert path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_hash
    for path in (DEFAULT_OUTPUT, DEFAULT_DOWNLOAD_AUDIT):
        assert stat.S_IMODE(path.stat().st_mode) == 0o444


def test_code_archive_license_is_not_overclaimed():
    payload = build_evidence()
    assert payload["source_study"]["code_license_status"] == "local_research_analysis_only_license_not_asserted"
    assert "formal_candidate_promotion_allowed" in payload["evidence_gates"]
    assert payload["evidence_gates"]["formal_candidate_promotion_allowed"] is False
