#!/usr/bin/env python3
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
H5AD_PATH = ROOT / "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_211027_mouse.h5ad"
CONTRACT_PATH = ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_contract.json"
DEFAULT_OUTPUT = ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived"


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


def decode(values: np.ndarray) -> list[str]:
    return [value.decode() if isinstance(value, bytes) else str(value) for value in values]


def categorical(handle: h5py.File, column: str) -> np.ndarray:
    dataset = handle[f"obs/{column}"]
    categories = np.asarray(decode(handle[dataset.attrs["categories"]][:]), dtype=object)
    return categories[dataset[:].astype(int)]


def exact_permutation_p(wt: np.ndarray, sca1: np.ndarray) -> float:
    values = np.concatenate([wt, sca1])
    observed = abs(float(np.mean(sca1) - np.mean(wt)))
    differences = []
    for sca_indices in itertools.combinations(range(len(values)), len(sca1)):
        mask = np.zeros(len(values), dtype=bool)
        mask[list(sca_indices)] = True
        differences.append(abs(float(np.mean(values[mask]) - np.mean(values[~mask]))))
    return float(np.mean(np.asarray(differences) >= observed - 1e-12))


def leave_one_out_robust(wt: np.ndarray, sca1: np.ndarray, direction: int) -> bool:
    if direction == 0 or len(wt) < 3 or len(sca1) < 3:
        return False
    return all(
        int(np.sign(np.mean(np.delete(sca1, sca_drop)) - np.mean(np.delete(wt, wt_drop)))) == direction
        for wt_drop in range(len(wt))
        for sca_drop in range(len(sca1))
    )


def extract_nucleus_markers(contract: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    marker_groups = contract["marker_groups"]
    genes = list(dict.fromkeys(gene for group in marker_groups.values() for gene in group))
    with h5py.File(H5AD_PATH, "r") as handle:
        batch = categorical(handle, "batch")
        genotype = categorical(handle, "genotype")
        timepoint = categorical(handle, "timepoint")
        sub4 = categorical(handle, "sub4")
        gene_names = decode(handle["raw/var/_index"][:])
        gene_to_index = {gene: index for index, gene in enumerate(gene_names)}
        missing = [gene for gene in genes if gene not in gene_to_index]
        selected = {gene: gene_to_index[gene] for gene in genes if gene in gene_to_index}
        index_to_gene = {index: gene for gene, index in selected.items()}
        rows = np.flatnonzero(sub4 == "DCN")
        indptr = handle["raw/X/indptr"]
        indices = handle["raw/X/indices"]
        data = handle["raw/X/data"]
        records = []
        for row in rows:
            start = int(indptr[row])
            end = int(indptr[row + 1])
            marker_counts = {gene: 0 for gene in selected}
            for gene_index, value in zip(indices[start:end], data[start:end]):
                gene = index_to_gene.get(int(gene_index))
                if gene is not None:
                    marker_counts[gene] = int(value)
            glutamatergic = marker_counts.get("Slc17a6", 0) > 0
            gabaergic = any(marker_counts.get(gene, 0) > 0 for gene in ("Gad1", "Gad2", "Slc32a1"))
            glycinergic = marker_counts.get("Slc6a5", 0) > 0
            neuronal = any(marker_counts.get(gene, 0) > 0 for gene in ("Snap25", "Rbfox3", "Syt1"))
            if glutamatergic and not gabaergic:
                category = "coarse_excitatory_compatible"
            elif gabaergic and not glutamatergic:
                category = "coarse_inhibitory_compatible"
            elif glutamatergic and gabaergic:
                category = "mixed_marker"
            else:
                category = "marker_undetected"
            records.append(
                {
                    "nucleus_index": int(row),
                    "batch": str(batch[row]),
                    "genotype": str(genotype[row]),
                    "timepoint": str(timepoint[row]),
                    "coarse_category": category,
                    "glutamatergic_positive": glutamatergic,
                    "gabaergic_positive": gabaergic,
                    "glycinergic_positive": glycinergic,
                    "pan_neuronal_positive": neuronal,
                    "raw_total_umi": int(data[start:end].sum()),
                    **{f"raw_{gene}": count for gene, count in marker_counts.items()},
                }
            )
    frame = pd.DataFrame(records)
    audit = {
        "dcn_nucleus_count": len(frame),
        "animal_count": int(frame["batch"].nunique()),
        "missing_marker_genes": missing,
        "category_counts": frame["coarse_category"].value_counts().to_dict(),
        "pan_neuronal_positive_fraction": float(frame["pan_neuronal_positive"].mean()),
        "glycinergic_positive_fraction": float(frame["glycinergic_positive"].mean()),
    }
    return frame, audit


def animal_outcomes(nuclei: pd.DataFrame, contract: dict[str, Any]) -> pd.DataFrame:
    categories = [
        "coarse_excitatory_compatible",
        "coarse_inhibitory_compatible",
        "mixed_marker",
        "marker_undetected",
    ]
    marker_groups = contract["marker_groups"]
    rows = []
    for (batch, genotype, timepoint), subset in nuclei.groupby(["batch", "genotype", "timepoint"]):
        total = len(subset)
        total_library = int(subset["raw_total_umi"].sum())
        for category in categories:
            count = int((subset["coarse_category"] == category).sum())
            rows.append(
                {
                    "batch": batch,
                    "genotype": genotype,
                    "timepoint": timepoint,
                    "outcome_family": "category_fraction",
                    "outcome": category,
                    "value": count / total,
                    "category_nuclei": count,
                    "total_dcn_nuclei": total,
                }
            )
        inhibitory = subset[subset["coarse_category"] == "coarse_inhibitory_compatible"]
        for group, genes in marker_groups.items():
            raw_columns = [f"raw_{gene}" for gene in genes]
            count = int(subset[raw_columns].to_numpy().sum())
            rows.append(
                {
                    "batch": batch,
                    "genotype": genotype,
                    "timepoint": timepoint,
                    "outcome_family": "marker_cpm_all_dcn",
                    "outcome": group,
                    "value": count / max(total_library, 1) * 1_000_000,
                    "category_nuclei": total,
                    "total_dcn_nuclei": total,
                }
            )
        for category, family in (
            ("coarse_excitatory_compatible", "marker_cpm_within_coarse_excitatory"),
            ("coarse_inhibitory_compatible", "marker_cpm_within_coarse_inhibitory"),
        ):
            compatible = subset[subset["coarse_category"] == category]
            compatible_library = int(compatible["raw_total_umi"].sum())
            for group, genes in marker_groups.items():
                raw_columns = [f"raw_{gene}" for gene in genes]
                count = int(compatible[raw_columns].to_numpy().sum())
                rows.append(
                    {
                        "batch": batch,
                        "genotype": genotype,
                        "timepoint": timepoint,
                        "outcome_family": family,
                        "outcome": group,
                        "value": count / max(compatible_library, 1) * 1_000_000,
                        "category_nuclei": int(len(compatible)),
                        "total_dcn_nuclei": total,
                    }
                )
        for label, mask in (
            ("glycinergic_inhibitory_compatible", inhibitory["glycinergic_positive"]),
            ("non_glycinergic_inhibitory_compatible", ~inhibitory["glycinergic_positive"]),
        ):
            rows.append(
                {
                    "batch": batch,
                    "genotype": genotype,
                    "timepoint": timepoint,
                    "outcome_family": "inhibitory_subcategory_fraction",
                    "outcome": label,
                    "value": float(mask.sum() / max(len(inhibitory), 1)),
                    "category_nuclei": int(len(inhibitory)),
                    "total_dcn_nuclei": total,
                }
            )
    return pd.DataFrame(rows)


def compare_outcomes(outcomes: pd.DataFrame, minimum_nuclei: int) -> pd.DataFrame:
    rows = []
    for (family, outcome, timepoint), subset in outcomes.groupby(["outcome_family", "outcome", "timepoint"]):
        used = subset[subset["category_nuclei"] >= minimum_nuclei]
        wt = used.loc[used["genotype"] == "WT", "value"].to_numpy(dtype=float)
        sca1 = used.loc[used["genotype"] == "SCA1", "value"].to_numpy(dtype=float)
        if len(wt) < 2 or len(sca1) < 2:
            continue
        effect = float(np.mean(sca1) - np.mean(wt))
        direction = int(np.sign(effect))
        rows.append(
            {
                "outcome_family": family,
                "outcome": outcome,
                "timepoint": timepoint,
                "wt_animal_count": len(wt),
                "sca1_animal_count": len(sca1),
                "mean_wt": float(np.mean(wt)),
                "mean_sca1": float(np.mean(sca1)),
                "effect_sca1_minus_wt": effect,
                "direction": "up" if direction > 0 else "down" if direction < 0 else "zero",
                "exact_permutation_p": exact_permutation_p(wt, sca1),
                "leave_one_out_direction_robust": leave_one_out_robust(wt, sca1, direction),
            }
        )
    result = pd.DataFrame(rows)
    for family, indices in result.groupby("outcome_family").groups.items():
        result.loc[indices, "bh_q_within_family"] = bh_adjust(
            result.loc[indices, "exact_permutation_p"].to_numpy(dtype=float)
        )
    return result


def build_evidence(output_dir: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    nuclei, audit = extract_nucleus_markers(contract)
    outcomes = animal_outcomes(nuclei, contract)
    comparisons = compare_outcomes(
        outcomes,
        contract["animal_level_analysis"]["minimum_category_nuclei_per_animal"],
    )
    category_summary = (
        nuclei.groupby(["timepoint", "genotype", "coarse_category"])
        .size()
        .rename("nuclei")
        .reset_index()
    )
    significant = comparisons[comparisons["bh_q_within_family"] <= 0.05]
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "disease_dcn_coarse_transcript_identity_available_without_projection_defined_subtypes",
        "quality_audit": audit,
        "analysis": {
            "animal_outcome_rows": len(outcomes),
            "comparison_rows": len(comparisons),
            "bh_q_le_0_05_count": len(significant),
            "significant_outcomes": significant[
                ["outcome_family", "outcome", "timepoint", "direction", "effect_sca1_minus_wt", "bh_q_within_family"]
            ].to_dict("records"),
        },
        "identifiability": {
            "coarse_glutamatergic_compatible_group_available": True,
            "coarse_gabaergic_compatible_group_available": True,
            "glycinergic_inhibitory_compatible_group_available": True,
            "non_glycinergic_inhibitory_compatible_group_available": True,
            "projection_verified_dn_e_available": False,
            "projection_verified_dn_i_local_available": False,
            "projection_verified_dn_i_no_available": False,
            "three_model_subtype_mapping_identified": False,
            "dropout_prevents_negative_marker_identity": True,
        },
        "mechanism_decision": {
            "disease_coarse_marker_trends_available": True,
            "disease_dn_e_parameter_fit_allowed": False,
            "disease_dn_i_local_parameter_fit_allowed": False,
            "disease_dn_i_no_parameter_fit_allowed": False,
            "functional_current_change_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "formal_boundary": contract["decision_rules"],
    }
    nuclei.to_csv(output_dir / "sca1_dcn_nucleus_coarse_marker_assignments.csv", index=False)
    outcomes.to_csv(output_dir / "sca1_dcn_animal_coarse_marker_outcomes.csv", index=False)
    comparisons.to_csv(output_dir / "sca1_dcn_coarse_marker_animal_comparisons.csv", index=False)
    category_summary.to_csv(output_dir / "sca1_dcn_coarse_marker_category_summary.csv", index=False)
    (output_dir / "sca1_dcn_coarse_identity_evidence.json").write_text(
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
