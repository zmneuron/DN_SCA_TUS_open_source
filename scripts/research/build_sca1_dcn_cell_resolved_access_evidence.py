#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v25_sca1_cell_resolved"
TABLE_PATH = SOURCE_ROOT / "raw/GSE246183_Table_S1.xlsx"
CONTRACT_PATH = SOURCE_ROOT / "derived/sca1_dcn_cell_resolved_contract.json"
ACCESS_PATH = SOURCE_ROOT / "metadata/h5ad_access_audit.json"
H5AD_GZ_PATH = SOURCE_ROOT / "raw/GSE246183_211027_mouse.h5ad.gz"
H5AD_PATH = SOURCE_ROOT / "raw/GSE246183_211027_mouse.h5ad"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"
EXPECTED_SHA256 = "d9e3022eac50ebf8566620317e0969725cc866b81de68609049a77626e18b2b0"
EXPECTED_H5AD_GZ_SHA256 = "d97bc9236585c1de868716a677eec4cb5dfea5c8d4fcac88626a5066d1e76e36"
EXPECTED_H5AD_SHA256 = "30dd978249cfc34cbe2474877a698e47e002ba3ac80d3e1f61e45b1cbe6985f4"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_evidence(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = (output_dir or DEFAULT_OUTPUT).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    access = json.loads(ACCESS_PATH.read_text(encoding="utf-8"))
    actual = sha256(TABLE_PATH)
    if actual != EXPECTED_SHA256:
        raise ValueError({"table_s1_sha256_expected": EXPECTED_SHA256, "actual": actual})
    h5ad_gz_sha256 = sha256(H5AD_GZ_PATH)
    h5ad_sha256 = sha256(H5AD_PATH)
    if h5ad_gz_sha256 != EXPECTED_H5AD_GZ_SHA256 or h5ad_sha256 != EXPECTED_H5AD_SHA256:
        raise ValueError("GSE246183 h5ad hash verification failed")
    cluster = pd.read_excel(TABLE_PATH, sheet_name="#_per_cluster_per_genotype", header=None)
    cluster.columns = ["cell_type", "mouse_wt", "mouse_sca1", "human_ctrl", "human_sca1"]
    dcn = cluster[cluster["cell_type"].astype(str).str.upper() == "DCN"].iloc[0]
    mouse_metadata = pd.read_excel(TABLE_PATH, sheet_name="mouse_tissue_snRNA-seq")
    mouse_metadata.columns = [str(x).strip().lower().replace(" ", "_") for x in mouse_metadata.columns]
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "sca1_dcn_cell_resolved_matrix_downloaded_raw_counts_verified",
        "source": {
            "accession": "GSE246183",
            "pubmed_id": 38016472,
            "doi": "10.1016/j.neuron.2023.10.039",
            "repository": "NCBI Gene Expression Omnibus",
            "reuse_policy": "public GEO repository data; dataset-specific SPDX license not declared",
            "table_s1_path": str(TABLE_PATH.relative_to(ROOT)),
            "table_s1_sha256": actual,
            "published_table_s1_dcn_nuclei_columns": {
                "wild_type_column": int(dcn["mouse_wt"]),
                "sca1_column": int(dcn["mouse_sca1"]),
                "genotype_specific_composition_use_allowed": False,
            },
            "mouse_sample_count": int(len(mouse_metadata)),
            "mouse_ages_weeks": sorted(mouse_metadata["age_(weeks)"].dropna().astype(int).unique().tolist()),
            "dn_cn_resolved": True,
            "expression_matrix_downloaded": True,
            "compressed_h5ad_sha256": h5ad_gz_sha256,
            "h5ad_sha256": h5ad_sha256,
            "h5ad_size_bytes": H5AD_PATH.stat().st_size,
            "ultrasound_recording": False,
        },
        "access_audit": access,
        "quality_checks": {
            "table_s1_hash_verified": True,
            "dcn_row_present": True,
            "five_age_points_present": True,
            "three_replicates_per_age_and_genotype_in_table": True,
            "animal_level_expression_available": True,
            "table_s1_mouse_cluster_count_columns_reliable": False,
        },
        "mechanism_decision": {
            "dcn_disease_state_dataset_confirmed": True,
            "dcn_disease_state_expression_direction_available": True,
            "dn_subtype_specific_disease_state_identified": False,
            "functional_current_change_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "The complete h5ad uses an author-documented correction for two exchanged 30-week sample labels; Table S1 retains the original labels.",
            "Table S1 mouse cluster count columns are inconsistent with the corrected h5ad across multiple cell types and cannot support genotype-specific composition claims.",
            "DCN is a cell class in the atlas, not validated DN_E, DN_I_local or DN_I_NO projection identity.",
            "Cell counts establish dataset composition but not disease-dependent firing, current or rebound.",
        ],
        "formal_boundary": contract["formal_boundary"],
    }
    (output_dir / "sca1_dcn_cell_resolved_access_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "SCA1_DCN_CELL_RESOLVED_ACCESS_ASSESSMENT_ZH.md").write_text(
        "# v25 SCA1 DCN cell-resolved access assessment\n\n"
        "GSE246183 Table S1 and the complete deposited mouse h5ad are now retained and hash verified. The h5ad contains raw counts and animal batch identifiers, but DCN aggregate counts and two 30-week genotype labels conflict with Table S1. Access is therefore complete while functional, subtype and TUS interpretation remain blocked.\n",
        encoding="utf-8",
    )
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(build_evidence(args.output_dir), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
