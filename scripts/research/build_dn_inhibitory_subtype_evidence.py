#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v11_dn_inhibitory_subtypes"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "dn_inhibitory_subtype_evidence.json"
DEFAULT_DOWNLOAD_AUDIT = METADATA_ROOT / "download_attempt_audit.json"
CELL_LEVEL_AUDIT = DERIVED_ROOT / "GSE160471_mouse_VZ_cell_level_audit.json"
CELL_LEVEL_TABLE = DERIVED_ROOT / "GSE160471_mouse_VZ_prespecified_cells.csv"
CELL_LEVEL_PREREGISTRATION = METADATA_ROOT / "GSE160471_cell_level_audit_preregistration.json"

SOURCE_PATHS = (
    METADATA_ROOT / "PMC8510508_article.html",
    METADATA_ROOT / "PMC8510508_oa_package.xml",
    METADATA_ROOT / "GSE160471/GSE160471_family.soft",
    METADATA_ROOT / "GSE160471/GSE160471_family.soft.gz",
    METADATA_ROOT / "GSE215336/GSE215336_family.soft",
    METADATA_ROOT / "GSE215336/GSE215336_family.soft.gz",
    METADATA_ROOT / "gse160471_esearch.json",
    METADATA_ROOT / "gse160471_filelist.txt",
    METADATA_ROOT / "gse160471_ftp_listing.html",
    METADATA_ROOT / "gse160471_matrix_listing.html",
    METADATA_ROOT / "zenodo_4124155.json",
    METADATA_ROOT / "cellxgene_collections.json",
    METADATA_ROOT / "cellxgene_mouse_inhibitory_page.html",
    RAW_ROOT / "CNcode_mouse_inhibitory_scripts_996c4b2.tar.gz",
    CELL_LEVEL_AUDIT,
    CELL_LEVEL_TABLE,
    CELL_LEVEL_PREREGISTRATION,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def paragraph_text(document: str, paragraph_id: str) -> str:
    match = re.search(
        rf'<p id="{re.escape(paragraph_id)}">(.*?)</p>',
        document,
        flags=re.DOTALL,
    )
    if match is None:
        raise ValueError(f"missing paragraph {paragraph_id}")
    text = re.sub(r"<[^>]+>", " ", match.group(1))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def require_tokens(text: str, tokens: tuple[str, ...], label: str) -> None:
    missing = [token for token in tokens if token not in text]
    if missing:
        raise ValueError(f"{label} missing required tokens: {missing}")


def build_download_audit() -> dict[str, Any]:
    expected_matrix = RAW_ROOT / "GSM4873765_mouse_data.RData.gz"
    decompressed_matrix = RAW_ROOT / "GSM4873765_mouse_data.RData"
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "official_mouse_cell_matrix_downloaded_and_prespecified_identity_audit_completed",
        "attempts": [
            {
                "asset": "GSM4873765_mouse_data.RData.gz",
                "repository": "NCBI GEO",
                "expected_size_bytes": 538095480,
                "remote_availability_confirmed": True,
                "local_complete_file_present": expected_matrix.is_file(),
                "local_size_bytes": expected_matrix.stat().st_size if expected_matrix.is_file() else None,
                "sha256": "d0d84eb6bb120bdffcf0f0e8ef25613f4d43782533ad034e50f4a119fbbc787e",
                "result": "download_complete_nested_gzip_verified",
                "scientific_use": "prespecified_normal_mouse_inhibitory_cell_identity_audit",
            },
            {
                "asset": "GSM4873765_mouse_data.RData",
                "repository": "local_decompression_of_official_GEO_asset",
                "expected_size_bytes": 1322179188,
                "local_complete_file_present": decompressed_matrix.is_file(),
                "local_size_bytes": decompressed_matrix.stat().st_size if decompressed_matrix.is_file() else None,
                "sha256": "10f1d2c1ad3f8438452bfafed82bb64347342f53480b1f08cd19e4e84dcd7fc3",
                "result": "RDX3_object_loaded_with_R_and_Seurat",
                "scientific_use": "prespecified_normal_mouse_inhibitory_cell_identity_audit",
            },
            {
                "asset": "CELLxGENE Census query environment",
                "repository": "CELLxGENE Discover",
                "remote_metadata_page_present": (METADATA_ROOT / "cellxgene_mouse_inhibitory_page.html").is_file(),
                "local_complete_file_present": False,
                "result": "failed_dependency_install_due_to_network_timeouts",
                "scientific_use": "metadata_only_no_census_cell_query",
            },
            {
                "asset": "Zenodo record 4124155 archive",
                "repository": "Zenodo",
                "remote_metadata_present": (METADATA_ROOT / "zenodo_4124155.json").is_file(),
                "local_complete_file_present": False,
                "result": "failed_stream_interruption",
                "scientific_use": "fixed_commit_minimal_code_archive_only",
            },
            {
                "asset": "PMC open-access package",
                "repository": "NCBI PMC",
                "remote_metadata_present": (METADATA_ROOT / "PMC8510508_oa_package.xml").is_file(),
                "local_complete_file_present": False,
                "result": "not_open_access_via_pmc_oa_package_api",
                "scientific_use": "article_html_metadata_and_short_factual_extraction_only",
            },
        ],
        "partial_files_retained": [],
        "raw_cell_matrix_analysis_performed": True,
        "cell_level_parameter_estimation_allowed": False,
    }


def build_evidence() -> dict[str, Any]:
    missing = [path for path in SOURCE_PATHS if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing subtype evidence sources: {missing}")

    article = (METADATA_ROOT / "PMC8510508_article.html").read_text(encoding="utf-8")
    p19 = paragraph_text(article, "P19")
    p21 = paragraph_text(article, "P21")
    p22 = paragraph_text(article, "P22")
    require_tokens(p19, ("4605 high-quality neurons",), "PMC8510508 P19")
    require_tokens(
        p21,
        (
            "formed three classes",
            "i1 neurons were Gad1+Slc6a5−",
            "inferior olive–projecting inhibitory neurons",
            "i2.1 and i3 were Slc6a5+ glycinergic neurons",
        ),
        "PMC8510508 P21",
    )
    require_tokens(p22, ("five nucleus-invariant inhibitory cell types in three classes",), "PMC8510508 P22")

    gse160471 = (METADATA_ROOT / "GSE160471/GSE160471_family.soft").read_text(encoding="utf-8")
    require_tokens(
        gse160471,
        (
            "^SERIES = GSE160471",
            "Single nucleus RNAseq of cerebellar nucleus neurons in three species",
            "mouse, chicken, and human cerbellar nuclei",
            "^SAMPLE = GSM4873765",
        ),
        "GSE160471",
    )
    gse215336 = (METADATA_ROOT / "GSE215336/GSE215336_family.soft").read_text(encoding="utf-8")
    require_tokens(
        gse215336,
        (
            "^SERIES = GSE215336",
            "Purkinje cells",
            "Bergmann glia",
            "Pcp2-ATXN1[82Q]",
            "!Sample_source_name_ch1 = Cerebellum",
        ),
        "GSE215336",
    )

    matrix_path = RAW_ROOT / "GSM4873765_mouse_data.RData.gz"
    decompressed_matrix_path = RAW_ROOT / "GSM4873765_mouse_data.RData"
    cell_level_audit = json.loads(CELL_LEVEL_AUDIT.read_text(encoding="utf-8"))
    expected_cell_status = "normal_mouse_cn_inhibitory_cell_level_matrix_audited_without_projection_or_functional_identity"
    if cell_level_audit.get("status") != expected_cell_status:
        raise ValueError(f"unexpected GSE160471 cell-level audit status: {cell_level_audit.get('status')}")
    checks = cell_level_audit["prespecified_checks"]
    if not all(checks.values()):
        raise ValueError(f"GSE160471 prespecified cell-level checks failed: {checks}")
    source_hashes = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in SOURCE_PATHS
    }
    return {
        "schema_version": 2,
        "generated_date": "2026-07-31",
        "status": "normal_subtype_cell_level_identity_available_disease_projection_function_and_tus_data_absent",
        "source_study": {
            "citation": "Kebschull et al., Cerebellar nuclei evolved by repeatedly duplicating a conserved cell-type set",
            "doi": "10.1126/science.abd5059",
            "pmid": "33766825",
            "pmcid": "PMC8510508",
            "geo_accession": "GSE160471",
            "zenodo_doi": "10.5281/zenodo.4124155",
            "fixed_code_commit": "996c4b28afdac96cd7015d89047f4f462e05f4e4",
            "code_archive_sha256": source_hashes[
                "research/open_data_v11_dn_inhibitory_subtypes/raw/CNcode_mouse_inhibitory_scripts_996c4b2.tar.gz"
            ],
            "code_license_status": "local_research_analysis_only_license_not_asserted",
        },
        "normal_identity_evidence": {
            "species": "Mus musculus",
            "anatomical_scope": "three mouse cerebellar nuclei",
            "high_quality_neuron_count": 4605,
            "inhibitory_cell_type_count": 5,
            "inhibitory_class_count": 3,
            "classes": {
                "i1": {
                    "markers": ["Gad1+", "Slc6a5-"],
                    "reported_interpretation": "likely inferior-olive-projecting inhibitory neurons",
                    "model_mapping": "candidate_identity_prior_for_DN_I_NO",
                    "mapping_strength": "partial_likely_not_projection_verified_per_cell",
                },
                "i2": {
                    "cell_types": ["i2.1", "i2.2", "i2.3"],
                    "reported_marker_evidence": {"i2.1": ["Slc6a5+"]},
                    "model_mapping": "no_unique_DN_I_local_mapping",
                },
                "i3": {
                    "markers": ["Slc6a5+"],
                    "reported_interpretation": "glycinergic",
                    "model_mapping": "no_unique_DN_I_local_mapping",
                },
            },
            "cell_level_audit": cell_level_audit,
        },
        "disease_dataset_audit": {
            "accession": "GSE215336",
            "model": "Pcp2-ATXN1[82Q] SCA1",
            "groups": {"SCA1": 3, "WT": 3},
            "reported_cell_scope": ["Purkinje cells", "Bergmann glia", "velate astrocytes", "oligodendrocytes"],
            "deep_cerebellar_nuclei_anatomical_subtype_data": False,
            "rejection_reason": (
                "The phrase 'cerebellar nuclei were isolated' describes isolation of cell nuclei from whole cerebellum; "
                "the title, source tissue and cell annotations do not establish anatomical deep-cerebellar-nucleus inhibitory subtypes."
            ),
            "disease_subtype_parameter_fit_allowed": False,
        },
        "raw_data_availability": {
            "official_mouse_processed_matrix": "GSM4873765_mouse_data.RData.gz",
            "official_size_bytes": 538095480,
            "complete_local_matrix_present": matrix_path.is_file(),
            "decompressed_RData_present": decompressed_matrix_path.is_file(),
            "decompressed_size_bytes": decompressed_matrix_path.stat().st_size if decompressed_matrix_path.is_file() else None,
            "raw_matrix_analyzed": True,
            "cell_level_analysis_claim_allowed": True,
            "analysis_scope": "normal_mouse_transcriptomic_identity_only",
            "animal_level_inference_allowed": False,
            "functional_or_ultrasound_parameter_estimation_allowed": False,
        },
        "evidence_gates": {
            "dn_i_no_identity_prior_available": True,
            "dn_i_no_projection_identity_formally_verified": False,
            "dn_i_local_unique_identity_prior_available": False,
            "normal_subtype_cell_level_matrix_available": True,
            "disease_dn_i_no_prior_available": False,
            "disease_dn_i_local_prior_available": False,
            "disease_subtype_parameter_fit_allowed": False,
            "normal_v2_sca_bridge_build_allowed": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "direct_dn_tus_calibration_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "allowed_uses": [
            "Use i1 as a normal mouse candidate identity prior for DN_I_NO.",
            "Use the five author-defined inhibitory transcriptomic types as a cell-level normal identity reference.",
            "Represent normal cerebellar-nucleus inhibitory diversity explicitly in evidence requirements.",
            "Design identity-resolved disease and ultrasound experiments without fitting amplitudes from these metadata.",
        ],
        "forbidden_uses": [
            "Treat i1 as projection-verified DN_I_NO disease data.",
            "Collapse i2 and i3 into a unique DN_I_local class without additional tracing or physiology.",
            "Use GSE215336 as deep-cerebellar-nucleus inhibitory subtype disease evidence.",
            "Treat pooled cells or library labels as independent animals.",
            "Infer projection identity, membrane currents, firing or ultrasound response from transcriptomic clusters.",
            "Copy one legacy DN_I disease parameter set into DN_I_local and DN_I_NO.",
            "Calibrate direct DN ultrasound response or promote a formal candidate.",
        ],
        "source_hashes": source_hashes,
        "download_audit": str(DEFAULT_DOWNLOAD_AUDIT.relative_to(ROOT)),
    }


def write_read_only_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o444)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--download-audit", type=Path, default=DEFAULT_DOWNLOAD_AUDIT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    audit = build_download_audit()
    evidence = build_evidence()
    write_read_only_json(args.download_audit, audit)
    write_read_only_json(args.output, evidence)
    os.chmod(args.output, 0o444)
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
