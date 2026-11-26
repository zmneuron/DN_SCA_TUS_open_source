#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v30_sca1_metadata_correction"
SOFT_PATH = ROOT / "research/open_data_v12_sca_dn_subtypes/metadata/GSE246183_family_full.soft"
TABLE_PATH = ROOT / "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_Table_S1.xlsx"
H5AD_PATH = ROOT / "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_211027_mouse.h5ad"
NOTEBOOK_METADATA_PATH = SOURCE_ROOT / "metadata/github_notebook_content_metadata.json"
PSEUDOBULK_PATH = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_effects.csv"
PUBLISHED_TREND_PATH = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends/derived/sca1_dcn_prespecified_gene_age_trends.csv"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def decode(values: np.ndarray) -> list[str]:
    return [value.decode() if isinstance(value, bytes) else str(value) for value in values]


def categorical(handle: h5py.File, column: str) -> np.ndarray:
    dataset = handle[f"obs/{column}"]
    categories = np.asarray(decode(handle[dataset.attrs["categories"]][:]), dtype=object)
    return categories[dataset[:].astype(int)]


def parse_geo_mouse_samples() -> pd.DataFrame:
    text = SOFT_PATH.read_text(encoding="utf-8", errors="replace")
    rows = []
    for block in text.split("^SAMPLE = ")[1:]:
        gsm = block.splitlines()[0].strip()
        title_match = re.search(r"^!Sample_title = (.*)$", block, flags=re.MULTILINE)
        descriptions = re.findall(r"^!Sample_description = (.*)$", block, flags=re.MULTILINE)
        characteristics = {}
        for item in re.findall(r"^!Sample_characteristics_ch1 = (.*)$", block, flags=re.MULTILINE):
            if ": " in item:
                key, value = item.split(": ", 1)
                characteristics[key] = value
        if "weeks" not in characteristics.get("age", ""):
            continue
        batch = next((item for item in descriptions if item.isdigit()), None)
        rows.append(
            {
                "gsm": gsm,
                "title": title_match.group(1) if title_match else None,
                "batch": batch,
                "geo_genotype": "WT" if characteristics["genotype"] == "Wild-type" else "SCA1",
                "geo_timepoint": characteristics["age"].replace(" weeks", "wk"),
            }
        )
    return pd.DataFrame(rows)


def table_metadata() -> pd.DataFrame:
    frame = pd.read_excel(TABLE_PATH, sheet_name="mouse_tissue_snRNA-seq")
    return pd.DataFrame(
        {
            "batch": frame["sample ID"].astype(str),
            "table_genotype": frame["genotype"].replace({"SCA1 KI": "SCA1"}),
            "table_timepoint": frame["age (weeks)"].astype(int).astype(str) + "wk",
        }
    )


def h5_metadata_and_counts() -> tuple[pd.DataFrame, pd.DataFrame]:
    with h5py.File(H5AD_PATH, "r") as handle:
        batch = categorical(handle, "batch")
        genotype = categorical(handle, "genotype")
        timepoint = categorical(handle, "timepoint")
        cell_type = categorical(handle, "sub4")
    metadata = pd.DataFrame(
        {"batch": batch, "h5_genotype": genotype, "h5_timepoint": timepoint}
    ).drop_duplicates()
    counts = pd.crosstab(pd.Series(cell_type, name="cell_type"), pd.Series(genotype, name="genotype"))
    return metadata, counts


def table_count_comparison(h5_counts: pd.DataFrame) -> pd.DataFrame:
    table = pd.read_excel(TABLE_PATH, sheet_name="#_per_cluster_per_genotype", header=None, skiprows=1)
    table.columns = ["cell_type", "table_wt", "table_sca1", "human_ctrl", "human_sca1"]
    table = table.dropna(subset=["cell_type"]).set_index("cell_type")
    rows = []
    for cell_type in table.index:
        if cell_type not in h5_counts.index:
            continue
        h5_wt = int(h5_counts.loc[cell_type, "WT"])
        h5_sca1 = int(h5_counts.loc[cell_type, "SCA1"])
        table_wt = int(table.loc[cell_type, "table_wt"])
        table_sca1 = int(table.loc[cell_type, "table_sca1"])
        same_error = abs(h5_wt - table_wt) + abs(h5_sca1 - table_sca1)
        swapped_error = abs(h5_wt - table_sca1) + abs(h5_sca1 - table_wt)
        rows.append(
            {
                "cell_type": cell_type,
                "h5_wt": h5_wt,
                "h5_sca1": h5_sca1,
                "table_wt": table_wt,
                "table_sca1": table_sca1,
                "same_label_absolute_error": same_error,
                "swapped_label_absolute_error": swapped_error,
                "closer_mapping": "swapped" if swapped_error < same_error else "tie_or_same",
            }
        )
    return pd.DataFrame(rows)


def published_direction_concordance() -> tuple[pd.DataFrame, dict[str, Any]]:
    published = pd.read_csv(PUBLISHED_TREND_PATH)
    pseudobulk = pd.read_csv(PSEUDOBULK_PATH)
    pseudobulk = pseudobulk[
        (pseudobulk["metadata_mapping"] == "h5") & (~pseudobulk["low_nucleus_exclusion"])
    ].copy()
    pseudobulk["age_weeks"] = pseudobulk["timepoint"].str.replace("wk", "", regex=False).astype(int)
    merged = published.merge(
        pseudobulk[
            [
                "gene",
                "age_weeks",
                "effect_sca1_minus_wt_log2",
                "leave_one_out_direction_robust",
                "large_robust_trend",
            ]
        ],
        on=["gene", "age_weeks"],
        how="inner",
    )
    merged["direction_concordant"] = (
        np.sign(merged["log2_fold_change_sca1_vs_wt"])
        == np.sign(merged["effect_sca1_minus_wt_log2"])
    )
    strict = merged[merged["strict_publisher_style_signal"]]
    robust = merged[merged["leave_one_out_direction_robust"]]
    summary = {
        "all_gene_age_count": len(merged),
        "all_direction_concordance_fraction": float(merged["direction_concordant"].mean()),
        "publisher_strict_count": len(strict),
        "publisher_strict_direction_concordant_count": int(strict["direction_concordant"].sum()),
        "publisher_strict_direction_concordance_fraction": float(strict["direction_concordant"].mean()),
        "animal_leave_one_out_robust_count": len(robust),
        "animal_leave_one_out_robust_direction_concordance_fraction": float(
            robust["direction_concordant"].mean()
        ),
    }
    return merged, summary


def build_evidence(output_dir: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    geo = parse_geo_mouse_samples()
    table = table_metadata()
    h5, h5_counts = h5_metadata_and_counts()
    mapping = geo.merge(table, on="batch").merge(h5, on="batch")
    mapping["geo_table_agree"] = mapping["geo_genotype"] == mapping["table_genotype"]
    mapping["geo_h5_agree"] = mapping["geo_genotype"] == mapping["h5_genotype"]
    mapping["table_h5_agree"] = mapping["table_genotype"] == mapping["h5_genotype"]
    count_comparison = table_count_comparison(h5_counts)
    direction_rows, direction_summary = published_direction_concordance()
    notebook_metadata = json.loads(NOTEBOOK_METADATA_PATH.read_text(encoding="utf-8"))
    genotype_conflicts = mapping.loc[~mapping["table_h5_agree"], "batch"].tolist()
    evidence = {
        "schema_version": 1,
        "status": "author_corrected_h5ad_genotype_mapping_supported_table_s1_count_columns_unreliable",
        "generated_date": "2026-07-31",
        "mapping_decision": {
            "author_corrected_h5ad_mapping_preferred": True,
            "preferred_mapping": "h5ad obs genotype labels generated by the author correction notebook",
            "geo_and_table_s1_original_mapping_agree": bool(mapping["geo_table_agree"].all()),
            "corrected_batches": genotype_conflicts,
            "correction": {"5822": "WT", "58231": "SCA1"},
            "notebook_blob_sha": notebook_metadata["sha"],
            "notebook_commit": "7ce2e1089ef9dfaed82b4d1f2537ea5e8ea06d21",
            "uncorrected_table_mapping_should_remain_primary": False,
        },
        "count_table_audit": {
            "cell_types_compared": len(count_comparison),
            "swapped_columns_closer_count": int((count_comparison["closer_mapping"] == "swapped").sum()),
            "tie_or_same_count": int((count_comparison["closer_mapping"] == "tie_or_same").sum()),
            "dcn_h5_counts": {
                "WT": int(h5_counts.loc["DCN", "WT"]),
                "SCA1": int(h5_counts.loc["DCN", "SCA1"]),
            },
            "dcn_table_s1_counts": {
                "WT_column": int(
                    count_comparison.loc[count_comparison["cell_type"] == "DCN", "table_wt"].iloc[0]
                ),
                "SCA1_column": int(
                    count_comparison.loc[count_comparison["cell_type"] == "DCN", "table_sca1"].iloc[0]
                ),
            },
            "table_s1_mouse_cluster_count_columns_reliable": False,
        },
        "published_direction_audit": {
            **direction_summary,
            "strict_published_directions_retained_as_trends": bool(
                direction_summary["publisher_strict_count"] > 0
                and direction_summary["publisher_strict_count"]
                == direction_summary["publisher_strict_direction_concordant_count"]
            ),
            "table_s1_count_column_problem_invalidates_strict_de_direction": False,
        },
        "mechanism_decision": {
            "animal_pseudobulk_primary_mapping_resolved": True,
            "table_s1_count_composition_claim_allowed": False,
            "published_strict_expression_direction_supported_as_trend": True,
            "functional_current_change_identified": False,
            "dn_subtype_specific_disease_state_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "absolute_conductance_fit_allowed": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "formal_boundary": [
            "The author correction notebook resolves the two 30-week sample labels for analysis but does not repair the published Table S1 file.",
            "Table S1 mouse cluster counts must not be used as genotype-specific composition evidence.",
            "Seven strict published gene-age directions are concordant with corrected animal-level pseudobulk, but none is functional-current or ultrasound evidence.",
            "No genotype correction permits fitting conductance, ultrasound gain or disease efficacy parameters.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in [SOFT_PATH, TABLE_PATH, H5AD_PATH, NOTEBOOK_METADATA_PATH, PSEUDOBULK_PATH, PUBLISHED_TREND_PATH]
        },
    }
    mapping.to_csv(output_dir / "sca1_sample_genotype_mapping_audit.csv", index=False)
    count_comparison.to_csv(output_dir / "sca1_table_s1_cluster_count_mapping_audit.csv", index=False)
    direction_rows.to_csv(output_dir / "sca1_published_vs_animal_direction_concordance.csv", index=False)
    (output_dir / "sca1_metadata_correction_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build_evidence(args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
