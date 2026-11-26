#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v25_sca1_cell_resolved"
H5AD_PATH = SOURCE_ROOT / "raw/GSE246183_211027_mouse.h5ad"
TABLE_PATH = SOURCE_ROOT / "raw/GSE246183_Table_S1.xlsx"
CONTRACT_PATH = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_contract.json"
GENE_CONTRACT_PATH = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends/derived/sca1_dcn_published_de_contract.json"
DEFAULT_OUTPUT = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived"
EXPECTED_H5AD_SHA256 = "30dd978249cfc34cbe2474877a698e47e002ba3ac80d3e1f61e45b1cbe6985f4"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def decode(values: np.ndarray) -> list[str]:
    return [value.decode() if isinstance(value, bytes) else str(value) for value in values]


def categorical_values(handle: h5py.File, column: str) -> np.ndarray:
    dataset = handle[f"obs/{column}"]
    categories = np.asarray(decode(handle[dataset.attrs["categories"]][:]), dtype=object)
    return categories[dataset[:].astype(int)]


def bh_adjust(p_values: np.ndarray) -> np.ndarray:
    order = np.argsort(p_values)
    ranked = p_values[order]
    adjusted = np.empty_like(ranked, dtype=float)
    running = 1.0
    count = len(ranked)
    for index in range(count - 1, -1, -1):
        running = min(running, ranked[index] * count / (index + 1))
        adjusted[index] = running
    result = np.empty_like(adjusted)
    result[order] = adjusted
    return result


def exact_permutation_p(wt: np.ndarray, sca1: np.ndarray) -> float:
    values = np.concatenate([wt, sca1])
    observed = abs(float(np.mean(sca1) - np.mean(wt)))
    indices = range(len(values))
    differences = []
    for sca_indices in itertools.combinations(indices, len(sca1)):
        sca_mask = np.zeros(len(values), dtype=bool)
        sca_mask[list(sca_indices)] = True
        differences.append(abs(float(np.mean(values[sca_mask]) - np.mean(values[~sca_mask]))))
    return float(np.mean(np.asarray(differences) >= observed - 1e-12))


def leave_one_out_direction_robust(wt: np.ndarray, sca1: np.ndarray, direction: int) -> bool:
    if direction == 0:
        return False
    signs = []
    for wt_drop in range(len(wt)):
        for sca_drop in range(len(sca1)):
            difference = float(np.mean(np.delete(sca1, sca_drop)) - np.mean(np.delete(wt, wt_drop)))
            signs.append(int(np.sign(difference)))
    return bool(signs) and all(sign == direction for sign in signs)


def extract_counts(gene_names: list[str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    with h5py.File(H5AD_PATH, "r") as handle:
        batch = categorical_values(handle, "batch")
        h5_genotype = categorical_values(handle, "genotype")
        h5_timepoint = categorical_values(handle, "timepoint")
        sub4 = categorical_values(handle, "sub4")
        all_genes = decode(handle["raw/var/_index"][:])
        gene_to_index = {gene: index for index, gene in enumerate(all_genes)}
        missing_genes = [gene for gene in gene_names if gene not in gene_to_index]
        selected_genes = [gene for gene in gene_names if gene in gene_to_index]
        selected_indices = np.asarray([gene_to_index[gene] for gene in selected_genes], dtype=int)
        selected_lookup = {gene_index: position for position, gene_index in enumerate(selected_indices)}
        dcn_rows = np.flatnonzero(sub4 == "DCN")
        batches = sorted(set(batch[dcn_rows]))
        batch_to_position = {animal: index for index, animal in enumerate(batches)}
        counts = np.zeros((len(batches), len(selected_genes)), dtype=np.int64)
        library = np.zeros(len(batches), dtype=np.int64)
        nuclei = np.zeros(len(batches), dtype=np.int64)
        indptr = handle["raw/X/indptr"]
        indices = handle["raw/X/indices"]
        data = handle["raw/X/data"]
        for row in dcn_rows:
            animal_position = batch_to_position[str(batch[row])]
            start = int(indptr[row])
            end = int(indptr[row + 1])
            row_indices = indices[start:end]
            row_data = data[start:end].astype(np.int64)
            library[animal_position] += int(row_data.sum())
            nuclei[animal_position] += 1
            for gene_index, value in zip(row_indices, row_data):
                panel_position = selected_lookup.get(int(gene_index))
                if panel_position is not None:
                    counts[animal_position, panel_position] += int(value)
        metadata = (
            pd.DataFrame({"batch": batch, "h5_genotype": h5_genotype, "h5_timepoint": h5_timepoint})
            .drop_duplicates()
            .set_index("batch")
        )
    table = pd.read_excel(TABLE_PATH, sheet_name="mouse_tissue_snRNA-seq")
    table["batch"] = table["sample ID"].astype(str)
    table["table_genotype"] = table["genotype"].replace({"SCA1 KI": "SCA1"})
    table["table_timepoint"] = table["age (weeks)"].astype(int).astype(str) + "wk"
    table = table.set_index("batch")
    rows = []
    for animal_position, animal in enumerate(batches):
        base = {
            "batch": animal,
            "h5_genotype": metadata.loc[animal, "h5_genotype"],
            "h5_timepoint": metadata.loc[animal, "h5_timepoint"],
            "table_genotype": table.loc[animal, "table_genotype"],
            "table_timepoint": table.loc[animal, "table_timepoint"],
            "sex": table.loc[animal, "sex"],
            "dcn_nuclei": int(nuclei[animal_position]),
            "dcn_raw_library_size": int(library[animal_position]),
        }
        for gene_position, gene in enumerate(selected_genes):
            count = int(counts[animal_position, gene_position])
            rows.append(
                {
                    **base,
                    "gene": gene,
                    "raw_count": count,
                    "log2_cpm_plus_1": float(np.log2(count / library[animal_position] * 1_000_000 + 1)),
                }
            )
    audit = {
        "dcn_nucleus_count": int(len(dcn_rows)),
        "animal_count": len(batches),
        "selected_gene_count": len(selected_genes),
        "missing_genes": missing_genes,
        "h5ad_genotype_counts": pd.Series(h5_genotype[dcn_rows]).value_counts().to_dict(),
        "metadata_genotype_conflict_batches": sorted(
            animal for animal in batches if metadata.loc[animal, "h5_genotype"] != table.loc[animal, "table_genotype"]
        ),
        "metadata_timepoint_conflict_batches": sorted(
            animal for animal in batches if metadata.loc[animal, "h5_timepoint"] != table.loc[animal, "table_timepoint"]
        ),
    }
    return pd.DataFrame(rows), audit


def summarize(frame: pd.DataFrame, mapping: str, minimum_nuclei: int) -> pd.DataFrame:
    genotype_column = f"{mapping}_genotype"
    timepoint_column = f"{mapping}_timepoint"
    rows = []
    for (gene, timepoint), subset in frame.groupby(["gene", timepoint_column]):
        for sensitivity in (False, True):
            used = subset[subset["dcn_nuclei"] >= minimum_nuclei] if sensitivity else subset
            wt = used.loc[used[genotype_column] == "WT", "log2_cpm_plus_1"].to_numpy(dtype=float)
            sca1 = used.loc[used[genotype_column] == "SCA1", "log2_cpm_plus_1"].to_numpy(dtype=float)
            if len(wt) < 2 or len(sca1) < 2:
                continue
            effect = float(np.mean(sca1) - np.mean(wt))
            direction = int(np.sign(effect))
            rows.append(
                {
                    "metadata_mapping": mapping,
                    "low_nucleus_exclusion": sensitivity,
                    "gene": gene,
                    "timepoint": timepoint,
                    "wt_animal_count": len(wt),
                    "sca1_animal_count": len(sca1),
                    "mean_log2_cpm_plus_1_wt": float(np.mean(wt)),
                    "mean_log2_cpm_plus_1_sca1": float(np.mean(sca1)),
                    "effect_sca1_minus_wt_log2": effect,
                    "direction": "up" if direction > 0 else "down" if direction < 0 else "zero",
                    "exact_permutation_p": exact_permutation_p(wt, sca1),
                    "leave_one_out_direction_robust": leave_one_out_direction_robust(wt, sca1, direction),
                    "large_robust_trend": bool(
                        abs(effect) >= np.log2(1.5) and leave_one_out_direction_robust(wt, sca1, direction)
                    ),
                }
            )
    result = pd.DataFrame(rows)
    for (_, sensitivity), indices in result.groupby(["metadata_mapping", "low_nucleus_exclusion"]).groups.items():
        result.loc[indices, "bh_q"] = bh_adjust(result.loc[indices, "exact_permutation_p"].to_numpy(dtype=float))
    return result


def build_evidence(output_dir: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    gene_contract = json.loads(GENE_CONTRACT_PATH.read_text(encoding="utf-8"))
    gene_families = gene_contract["prespecified_gene_families"]
    genes = list(dict.fromkeys(gene for family in gene_families.values() for gene in family))
    source_hash = sha256(H5AD_PATH)
    if source_hash != EXPECTED_H5AD_SHA256:
        raise ValueError("h5ad SHA-256 mismatch")
    animal_frame, audit = extract_counts(genes)
    animal_frame["family"] = animal_frame["gene"].map(
        {gene: family for family, family_genes in gene_families.items() for gene in family_genes}
    )
    summary = pd.concat(
        [
            summarize(animal_frame, "h5", contract["analysis"]["minimum_dcn_nuclei_per_animal"]),
            summarize(animal_frame, "table", contract["analysis"]["minimum_dcn_nuclei_per_animal"]),
        ],
        ignore_index=True,
    )
    published_reversal_genes = {"Gabrb2", "Kcnn2"}
    primary = summary[(summary["metadata_mapping"] == "h5") & (~summary["low_nucleus_exclusion"])]
    robust = primary[primary["large_robust_trend"]]
    reversal_validation = {}
    for gene in sorted(published_reversal_genes | {"Cacna1g"}):
        rows = primary[primary["gene"] == gene].sort_values("timepoint")
        reversal_validation[gene] = {
            "age_directions": dict(zip(rows["timepoint"], rows["direction"])),
            "large_robust_trend_ages": rows.loc[rows["large_robust_trend"], "timepoint"].tolist(),
            "animal_level_direction_reversal_observed": len(set(rows["direction"]) - {"zero"}) > 1,
            "bh_q_le_0_05_any_age": bool((rows["bh_q"] <= 0.05).any()),
        }
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "animal_level_dcn_raw_count_pseudobulk_available_with_metadata_conflict_without_functional_or_tus_evidence",
        "source": {
            "accession": "GSE246183",
            "h5ad_sha256": source_hash,
            "h5ad_size_bytes": H5AD_PATH.stat().st_size,
            "table_s1_sha256": sha256(TABLE_PATH),
            "raw_counts_verified": True,
            "statistical_unit": "animal batch",
        },
        "quality_audit": audit,
        "analysis": {
            "animal_gene_rows": len(animal_frame),
            "effect_rows": len(summary),
            "primary_mapping": "h5ad obs",
            "sensitivity_mapping": "Table S1",
            "large_robust_primary_trend_count": len(robust),
            "primary_bh_q_le_0_05_count": int((primary["bh_q"] <= 0.05).sum()),
            "reversal_validation": reversal_validation,
        },
        "mechanism_decision": {
            "animal_pseudobulk_replication_available": True,
            "metadata_conflict_present": bool(audit["metadata_genotype_conflict_batches"]),
            "primary_h5ad_mapping_author_corrected": True,
            "primary_mapping_resolved_by_author_notebook": True,
            "table_s1_mapping_inference_allowed": False,
            "published_cell_distribution_directions_fully_validated": False,
            "functional_current_change_identified": False,
            "dn_subtype_specific_disease_state_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "absolute_conductance_fit_allowed": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "The deposited h5ad contains author-corrected labels for two 30-week batches while Table S1 retains the original exchanged labels.",
            "The Table S1 mouse cluster count columns are inconsistent with corrected h5ad counts and are excluded from composition inference.",
            "Several animals have very few DCN nuclei, reducing pseudobulk stability.",
            "DCN transcript counts do not identify projection-defined DN_E, DN_I_local or DN_I_NO cells or functional currents.",
            "No ultrasound exposure is present in this dataset.",
        ],
    }
    animal_frame.to_csv(output_dir / "sca1_dcn_animal_gene_pseudobulk.csv", index=False)
    summary.to_csv(output_dir / "sca1_dcn_animal_pseudobulk_effects.csv", index=False)
    (output_dir / "sca1_dcn_animal_pseudobulk_evidence.json").write_text(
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
