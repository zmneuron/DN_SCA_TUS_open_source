#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v11_dn_inhibitory_subtypes"
PREREGISTRATION = PACK_ROOT / "metadata/GSE160471_cell_level_audit_preregistration.json"
CELL_TABLE = PACK_ROOT / "derived/GSE160471_mouse_VZ_prespecified_cells.csv"
DEFAULT_OUTPUT = PACK_ROOT / "derived/GSE160471_mouse_VZ_cell_level_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def nested_counts(table: pd.DataFrame, row: str, column: str) -> dict[str, dict[str, int]]:
    counts = pd.crosstab(table[row], table[column])
    return {
        str(index): {str(name): int(value) for name, value in values.items()}
        for index, values in counts.to_dict(orient="index").items()
    }


def audit(cell_table: Path = CELL_TABLE, preregistration: Path = PREREGISTRATION) -> dict[str, Any]:
    contract = json.loads(preregistration.read_text(encoding="utf-8"))
    table = pd.read_csv(cell_table)
    source_mapping = contract["prespecified_labels"]
    labels = list(source_mapping.values())
    genes = [gene for group in contract["prespecified_genes"].values() for gene in group]
    observed_labels = sorted(table["author_cell_type"].unique().tolist())
    expected_labels = sorted(labels)
    if observed_labels != expected_labels:
        raise ValueError(f"author labels differ from preregistration: {observed_labels}")
    observed_mapping = dict(table[["source_cluster", "author_cell_type"]].drop_duplicates().values.tolist())
    if observed_mapping != source_mapping:
        raise ValueError(f"source cluster mapping differs from preregistration: {observed_mapping}")

    missing_columns = [
        column
        for gene in genes
        for column in (f"raw_{gene}", f"normalized_{gene}")
        if column not in table.columns
    ]
    if missing_columns:
        raise ValueError(f"missing preregistered expression columns: {missing_columns}")

    summaries: dict[str, Any] = {}
    for label in labels:
        cells = table.loc[table["author_cell_type"] == label]
        summaries[label] = {
            "cell_count": int(len(cells)),
            "FACS_pool_count": int(cells["facs"].nunique()),
            "library_or_plate_count": int(cells["orig_ident"].nunique()),
            "nuclei_present": sorted(cells["nucleus"].unique().tolist()),
            "markers": {
                gene: {
                    "detection_fraction": float((cells[f"raw_{gene}"] > 0).mean()),
                    "mean_normalized_expression": float(cells[f"normalized_{gene}"].mean()),
                }
                for gene in genes
            },
        }

    nucleus_complete = all(set(summary["nuclei_present"]) == {"Int", "Lat", "Med"} for summary in summaries.values())
    slc6a5 = {label: summaries[label]["markers"]["Slc6a5"]["detection_fraction"] for label in labels}
    article_direction_reproduced = slc6a5["i1"] < slc6a5["i2.1"] and slc6a5["i1"] < slc6a5["i3"]

    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "normal_mouse_cn_inhibitory_cell_level_matrix_audited_without_projection_or_functional_identity",
        "source": {
            "accession": "GSE160471",
            "object": "VZ",
            "cell_table": str(cell_table.relative_to(ROOT)),
            "cell_table_sha256": sha256(cell_table),
            "preregistration": str(preregistration.relative_to(ROOT)),
            "preregistration_sha256": sha256(preregistration),
        },
        "study_design": {
            "cell_count": int(len(table)),
            "FACS_pool_count_observed": int(table["facs"].nunique()),
            "library_or_plate_count_observed": int(table["orig_ident"].nunique()),
            "animals_per_reported_FACS_pool": int(contract["statistical_unit"]["animals_per_pool"]),
            "animal_level_inference_allowed": False,
            "cell_level_p_values_computed": False,
        },
        "author_label_mapping": source_mapping,
        "cell_type_summaries": summaries,
        "FACS_pool_counts_by_cell_type": nested_counts(table, "author_cell_type", "facs"),
        "library_or_plate_counts_by_cell_type": nested_counts(table, "author_cell_type", "orig_ident"),
        "nucleus_counts_by_cell_type": nested_counts(table, "author_cell_type", "nucleus"),
        "prespecified_checks": {
            "exact_five_author_labels_present": True,
            "all_labels_present_in_all_three_nuclei": nucleus_complete,
            "article_Slc6a5_direction_reproduced": article_direction_reproduced,
        },
        "identity_conclusions": {
            "i1_candidate_DN_I_NO_prior_strength": "cell_level_transcriptomic_candidate_only",
            "i1_projection_identity_verified": False,
            "DN_I_local_unique_mapping_available": False,
            "normal_subtype_cell_level_matrix_available": True,
            "functional_current_or_firing_inference_allowed": False,
            "ultrasound_response_inference_allowed": False,
        },
        "forbidden_analyses": contract["forbidden_analyses"],
    }


def write_read_only_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o444)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cell-table", type=Path, default=CELL_TABLE)
    parser.add_argument("--preregistration", type=Path, default=PREREGISTRATION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = audit(args.cell_table, args.preregistration)
    write_read_only_json(args.output, payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
