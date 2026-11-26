#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v24_sca1_disease_state"
COUNTS_PATH = SOURCE_ROOT / "raw/GSE211678_DESeq2_Normalized_Counts.csv.gz"
SOFT_PATH = SOURCE_ROOT / "metadata/GSE211678_family.soft.gz"
CONTRACT_PATH = SOURCE_ROOT / "derived/sca1_disease_state_contract.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"
EXPECTED_SHA256 = {
    "GSE211678_DESeq2_Normalized_Counts.csv.gz": "c88937de77007b95528ef9b8820309067f936d56db83b5757430085243b79185",
    "GSE211678_family.soft.gz": "ea2f2191c2369b79667715c37cee278c9e5df6759402b6f6b72528ced093dce3",
}
KI_COLUMNS = ["CB_12W_KI_1", "CB_12W_KI_3", "CB_12W_KI_5"]
WT_COLUMNS = ["CB_12W_WT_2", "CB_12W_WT_4", "CB_12W_WT_6"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_sources() -> dict[str, Any]:
    files = {}
    failures = []
    for path in (COUNTS_PATH, SOFT_PATH):
        expected = EXPECTED_SHA256[path.name]
        actual = sha256(path) if path.is_file() else None
        if actual != expected:
            failures.append({"file": path.name, "expected_sha256": expected, "actual_sha256": actual})
        files[path.name] = {
            "path": str(path.relative_to(ROOT)),
            "size_bytes": path.stat().st_size if path.is_file() else None,
            "sha256": actual,
        }
    if failures:
        raise ValueError({"source_hash_failures": failures})
    return {
        "accession": "GSE211678",
        "repository": "NCBI Gene Expression Omnibus",
        "reuse_policy": "NCBI places no restrictions on use or distribution of GEO molecular data, with a submitter-rights caveat",
        "dataset_specific_spdx_license": None,
        "files": files,
        "official_hash_manifest_available": False,
        "local_sha256_locked": True,
    }


def exact_permutation_p(values: np.ndarray, observed_group: tuple[int, ...]) -> float:
    all_indices = range(len(values))
    observed = abs(values[list(observed_group)].mean() - values[[i for i in all_indices if i not in observed_group]].mean())
    permuted = []
    for group in combinations(all_indices, len(observed_group)):
        complement = [i for i in all_indices if i not in group]
        permuted.append(abs(values[list(group)].mean() - values[complement].mean()))
    return float(np.mean(np.asarray(permuted) >= observed - 1e-12))


def bh_adjust(p_values: list[float]) -> list[float]:
    values = np.asarray(p_values, dtype=float)
    order = np.argsort(values)
    adjusted = np.empty(len(values), dtype=float)
    running = 1.0
    for rank_index in range(len(values) - 1, -1, -1):
        original_index = order[rank_index]
        rank = rank_index + 1
        running = min(running, values[original_index] * len(values) / rank)
        adjusted[original_index] = min(1.0, running)
    return adjusted.tolist()


def build_evidence(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = (output_dir or DEFAULT_OUTPUT).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source = verify_sources()
    frame = pd.read_csv(COUNTS_PATH, index_col=0)
    required_columns = KI_COLUMNS + WT_COLUMNS
    missing_columns = [column for column in required_columns if column not in frame.columns]
    if missing_columns:
        raise ValueError({"missing_prespecified_columns": missing_columns})
    rows = []
    for family, genes in contract["prespecified_gene_families"].items():
        for gene in genes:
            if gene not in frame.index:
                rows.append({"family": family, "gene": gene, "status": "missing"})
                continue
            ki = frame.loc[gene, KI_COLUMNS].astype(float).to_numpy()
            wt = frame.loc[gene, WT_COLUMNS].astype(float).to_numpy()
            log_values = np.log2(np.concatenate([ki, wt]) + 1.0)
            log2_fc = float(np.log2(ki + 1.0).mean() - np.log2(wt + 1.0).mean())
            rows.append(
                {
                    "family": family,
                    "gene": gene,
                    "status": "observed",
                    "ki_values": ki.tolist(),
                    "wt_values": wt.tolist(),
                    "ki_mean": float(ki.mean()),
                    "wt_mean": float(wt.mean()),
                    "log2_fold_change_ki_vs_wt": log2_fc,
                    "exact_permutation_p_two_sided": exact_permutation_p(log_values, (0, 1, 2)),
                }
            )
    observed = [row for row in rows if row["status"] == "observed"]
    adjusted = bh_adjust([row["exact_permutation_p_two_sided"] for row in observed])
    for row, q_value in zip(observed, adjusted):
        row["bh_q_value_prespecified_panel"] = q_value
    family_summaries = []
    for family in contract["prespecified_gene_families"]:
        subset = [row for row in observed if row["family"] == family]
        effects = np.asarray([row["log2_fold_change_ki_vs_wt"] for row in subset])
        family_summaries.append(
            {
                "family": family,
                "observed_gene_count": len(subset),
                "median_log2_fold_change_ki_vs_wt": float(np.median(effects)),
                "negative_gene_count": int(np.sum(effects < 0)),
                "positive_gene_count": int(np.sum(effects > 0)),
                "genes_with_abs_log2fc_at_least_0_5": [
                    row["gene"] for row in subset if abs(row["log2_fold_change_ki_vs_wt"]) >= 0.5
                ],
                "genes_with_panel_bh_q_at_most_0_05": [
                    row["gene"] for row in subset if row["bh_q_value_prespecified_panel"] <= 0.05
                ],
            }
        )
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "public_sca1_cerebellum_expression_prior_available_without_dn_resolution_or_tus",
        "source": {
            **source,
            "species": "Mus musculus",
            "age": "12 weeks",
            "disease_model": "Atxn1 154Q/2Q SCA1 knock-in",
            "tissue": "whole cerebellum",
            "biological_replicates": {"SCA1_KI": 3, "wild_type": 3},
            "dn_cn_resolved": False,
            "ultrasound_recording": False,
        },
        "analysis": {
            "transform": "log2(normalized_count + 1)",
            "effect": "mean transformed SCA1 KI minus mean transformed WT",
            "statistical_test": "exact two-sided label permutation over all 20 allocations",
            "multiplicity": "Benjamini-Hochberg across the prespecified observed-gene panel",
            "gene_rows": rows,
            "family_summaries": family_summaries,
        },
        "mechanism_decision": {
            "sca1_cerebellum_disease_state_direction_available": True,
            "whole_cerebellum_mechanosensitive_direction_available": True,
            "whole_cerebellum_ahp_rebound_gaba_direction_available": True,
            "dn_subtype_specific_disease_state_identified": False,
            "functional_current_change_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "Whole-cerebellum bulk RNA-seq cannot separate Purkinje, granule, glial and cerebellar-nuclear contributions.",
            "Normalized counts are not direct measurements of membrane current, firing, burst or rebound.",
            "The count-file column names identify groups but are not directly keyed to the GSM accessions in the retained file.",
            "NCBI permits GEO reuse but does not transfer any submitter intellectual-property rights.",
            "No ultrasound, sham, sensory or off-focus condition is present.",
        ],
        "formal_boundary": contract["formal_boundary"],
    }
    (output_dir / "sca1_disease_state_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    pd.DataFrame(observed).drop(columns=["ki_values", "wt_values"]).to_csv(
        output_dir / "sca1_prespecified_gene_effects.csv", index=False
    )
    pd.DataFrame(family_summaries).to_csv(output_dir / "sca1_gene_family_summary.csv", index=False)
    (output_dir / "SCA1_DISEASE_STATE_ASSESSMENT_ZH.md").write_text(
        "# v24 SCA1 disease-state assessment\n\n"
        "GSE211678 provides a public 3-versus-3 whole-cerebellum expression comparison at 12 weeks. The prespecified panel constrains disease-state expression directions only. Because the tissue is not DN/CN-resolved and expression is not functional electrophysiology, the result cannot identify a DN subtype mechanism, fit ultrasound parameters, or support TUS efficacy.\n",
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
