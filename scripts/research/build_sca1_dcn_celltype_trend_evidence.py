#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends"
NONIMPUTED_PATH = SOURCE_ROOT / "raw/Table_S4_non_imputed.xlsx"
IMPUTED_PATH = SOURCE_ROOT / "raw/Table_S6_mouse_imputed.xlsx"
CONTRACT_PATH = SOURCE_ROOT / "derived/sca1_dcn_published_de_contract.json"
LICENSE_PATH = SOURCE_ROOT / "metadata/license_and_distribution_audit.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"
EXPECTED_SHA256 = {
    "Table_S4_non_imputed.xlsx": "5d9b4b79c8550083bb2895ff396e4a5fa1adfdd32dc87b53ec85141f801068d2",
    "Table_S6_mouse_imputed.xlsx": "a534e44b7bbad54150c4d46c554346c5ee404013d57d9392f78f71d6dcb11370",
}
AGES = [5, 12, 18, 24, 30]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_sources() -> dict[str, Any]:
    files = {}
    for path in (NONIMPUTED_PATH, IMPUTED_PATH):
        actual = sha256(path)
        if actual != EXPECTED_SHA256[path.name]:
            raise ValueError({"file": path.name, "expected": EXPECTED_SHA256[path.name], "actual": actual})
        files[path.name] = {
            "path": str(path.relative_to(ROOT)),
            "size_bytes": path.stat().st_size,
            "sha256": actual,
        }
    return files


def parse_dcn_sheets(path: Path, sheets: list[tuple[str, str]], genes: set[str]) -> list[dict[str, Any]]:
    rows = []
    for sheet, source_direction in sheets:
        raw = pd.read_excel(path, sheet_name=sheet, header=None)
        for block, age in enumerate(AGES):
            chunk = raw.iloc[:, block * 8 : (block + 1) * 8].copy()
            header_index = 1 if str(chunk.iloc[0, 0]).endswith("wks") else 0
            chunk.columns = chunk.iloc[header_index].tolist()
            chunk = chunk.iloc[header_index + 1 :]
            for _, source_row in chunk.iterrows():
                gene = str(source_row.get("Gene"))
                if gene not in genes:
                    continue
                log2_fc = pd.to_numeric(source_row.get("log2FC"), errors="coerce")
                emd = pd.to_numeric(source_row.get("emd"), errors="coerce")
                p_value = pd.to_numeric(source_row.get("pval"), errors="coerce")
                q_value = pd.to_numeric(source_row.get("pval_corrected"), errors="coerce")
                rows.append(
                    {
                        "gene": gene,
                        "age_weeks": age,
                        "source_direction": source_direction,
                        "log2_fold_change_sca1_vs_wt": float(log2_fc) if np.isfinite(log2_fc) else None,
                        "emd_sca1_vs_wt": float(emd) if np.isfinite(emd) else None,
                        "source_p_value": float(p_value) if np.isfinite(p_value) else None,
                        "source_corrected_p_value": float(q_value) if np.isfinite(q_value) else None,
                        "strict_publisher_style_signal": bool(
                            np.isfinite(q_value) and np.isfinite(emd) and q_value < 0.01 and abs(emd) >= 0.1
                        ),
                    }
                )
    return rows


def build_evidence(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = (output_dir or DEFAULT_OUTPUT).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    license_audit = json.loads(LICENSE_PATH.read_text(encoding="utf-8"))
    files = verify_sources()
    families = contract["prespecified_gene_families"]
    gene_to_family = {gene: family for family, genes in families.items() for gene in genes}
    genes = set(gene_to_family)
    primary_rows = parse_dcn_sheets(
        NONIMPUTED_PATH,
        [("mouse_nonimp_DCN_down", "down"), ("mouse_nonimp_DCN_up", "up")],
        genes,
    )
    sensitivity_rows = parse_dcn_sheets(
        IMPUTED_PATH,
        [("mouse_DCN_imp_down", "down"), ("mouse_DCN_imp_up", "up")],
        genes,
    )
    sensitivity_map = {(row["gene"], row["age_weeks"]): row for row in sensitivity_rows}
    for row in primary_rows:
        row["family"] = gene_to_family[row["gene"]]
        sensitivity = sensitivity_map.get((row["gene"], row["age_weeks"]))
        row["imputed_strict_signal_present"] = sensitivity is not None
        row["imputed_direction_agrees"] = (
            sensitivity is not None and sensitivity["source_direction"] == row["source_direction"]
        )
    present = {(row["gene"], row["age_weeks"]) for row in primary_rows}
    missing = [
        {"family": family, "gene": gene, "age_weeks": age}
        for family, family_genes in families.items()
        for gene in family_genes
        for age in AGES
        if (gene, age) not in present
    ]
    family_summaries = []
    for family in families:
        subset = [row for row in primary_rows if row["family"] == family]
        finite = [row["log2_fold_change_sca1_vs_wt"] for row in subset if row["log2_fold_change_sca1_vs_wt"] is not None]
        strict = [row for row in subset if row["strict_publisher_style_signal"]]
        family_summaries.append(
            {
                "family": family,
                "observed_gene_age_count": len(subset),
                "median_log2_fold_change_sca1_vs_wt": float(np.median(finite)) if finite else None,
                "negative_gene_age_count": sum(row["source_direction"] == "down" for row in subset),
                "positive_gene_age_count": sum(row["source_direction"] == "up" for row in subset),
                "strict_signal_gene_age_pairs": [f"{row['gene']}@{row['age_weeks']}w" for row in strict],
            }
        )
    strict_rows = [row for row in primary_rows if row["strict_publisher_style_signal"]]
    gene_signs: dict[str, set[str]] = {}
    for row in strict_rows:
        gene_signs.setdefault(row["gene"], set()).add(row["source_direction"])
    reversing_genes = sorted(gene for gene, signs in gene_signs.items() if len(signs) > 1)
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "restricted_publisher_sca1_dcn_age_dependent_expression_trends_available_without_animal_pseudobulk_or_tus",
        "source": {
            "doi": "10.1016/j.neuron.2023.10.039",
            "publisher_pii": "S0896627323008449",
            "license": "CC BY-NC-ND 4.0",
            "formal_unrestricted_evidence_pack_allowed": False,
            "cell_type": "DCN",
            "ages_weeks": AGES,
            "animal_level_expression_available": False,
            "ultrasound_recording": False,
            "files": files,
        },
        "license_audit": license_audit,
        "analysis": {
            "primary_table": "non-imputed Table S4",
            "sensitivity_table": "imputed Table S6",
            "strict_signal_rule": "source corrected p < 0.01 and absolute EMD >= 0.1",
            "gene_age_rows": primary_rows,
            "missing_gene_age_rows": missing,
            "family_summaries": family_summaries,
            "strict_signal_rows": strict_rows,
            "strict_signal_direction_reversal_genes": reversing_genes,
        },
        "mechanism_decision": {
            "sca1_dcn_celltype_expression_direction_available": True,
            "age_dependent_direction_reversal_supported": bool(reversing_genes),
            "single_shared_sca_parameter_direction_supported": False,
            "animal_pseudobulk_replication_available": False,
            "functional_current_change_identified": False,
            "dn_subtype_specific_disease_state_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "The published differential tests compare nucleus-level expression distributions and are not animal-pseudobulk statistics.",
            "The source license is non-commercial and no-derivatives, so the original files are excluded from unrestricted formal evidence packs.",
            "DCN identity is not projection-validated DN_E, DN_I_local or DN_I_NO identity.",
            "Expression changes do not prove functional changes in channels, firing or rebound.",
        ],
        "formal_boundary": contract["formal_boundary"],
    }
    (output_dir / "sca1_dcn_celltype_trend_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    pd.DataFrame(primary_rows).to_csv(output_dir / "sca1_dcn_prespecified_gene_age_trends.csv", index=False)
    pd.DataFrame(strict_rows).to_csv(output_dir / "sca1_dcn_strict_signal_rows.csv", index=False)
    pd.DataFrame(family_summaries).to_csv(output_dir / "sca1_dcn_family_summary.csv", index=False)
    (output_dir / "SCA1_DCN_CELLTYPE_TREND_ASSESSMENT_ZH.md").write_text(
        "# v26 SCA1 DCN cell-type trend assessment\n\n"
        "Publisher-supplied non-imputed DCN tables provide age-resolved expression directions for the prespecified panel. Strict source-style signals include age-dependent sign reversals, so a single shared SCA parameter direction is not supported. The tables are cell-distribution analyses rather than animal-pseudobulk data and cannot establish functional currents or TUS efficacy.\n",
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
