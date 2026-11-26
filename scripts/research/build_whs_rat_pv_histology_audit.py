#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v57_whs_purkinje_histology"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "evidence_contract.json"
PV_DATASET_CSL = METADATA_ROOT / "doi_MB6S-K0S_csl.json"
QUANT_DATASET_CSL = METADATA_ROOT / "doi_KR92-C33_csl.json"
PV_DOCUMENT = METADATA_ROOT / "ebrains_MB6S-K0S_document.json"
QUANT_DOCUMENT = METADATA_ROOT / "ebrains_KR92-C33_document.json"
PV_FILES = METADATA_ROOT / "ebrains_MB6S-K0S_files.json"
QUANT_FILES = METADATA_ROOT / "ebrains_KR92-C33_files.json"
OUTPUT = DERIVED_ROOT / "whs_rat_pv_histology_audit.json"
SUMMARY_OUTPUT = DERIVED_ROOT / "whs_rat_pv_cerebellar_object_summary.csv"
ANIMALS = ("25203", "25204", "25205", "25206")
MOLECULAR_LABEL = 4
DEEP_CEREBELLUM_LABEL = 5


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def parse_nut(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def file_record_by_title(
    payload: dict[str, Any],
    title: str,
    *,
    excluded_url_fragment: str | None = None,
) -> dict[str, Any]:
    matches = [
        row
        for row in payload["data"]
        if (row.get("title") or {}).get("value") == title
        and (
            excluded_url_fragment is None
            or excluded_url_fragment not in (row.get("iri") or {}).get("url", "")
        )
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one repository record for {title!r}, found {len(matches)}")
    return matches[0]


def build_audit() -> dict[str, Any]:
    raw_paths = tuple(
        path
        for animal in ANIMALS
        for path in (
            RAW_ROOT / f"Rat_{animal}_quantifier_IEB_Objects_All.csv",
            RAW_ROOT / f"Rat_{animal}_quantifier_IEB.nut",
            RAW_ROOT / f"Rat{animal}_anchoring_parv.json",
        )
    )
    required = (
        CONTRACT_PATH,
        PV_DATASET_CSL,
        QUANT_DATASET_CSL,
        PV_DOCUMENT,
        QUANT_DOCUMENT,
        PV_FILES,
        QUANT_FILES,
        *raw_paths,
    )
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_v57_parvalbumin_histology_audit":
        raise ValueError("v57 evidence contract is not frozen")
    pv_csl = json.loads(PV_DATASET_CSL.read_text(encoding="utf-8"))
    quant_csl = json.loads(QUANT_DATASET_CSL.read_text(encoding="utf-8"))
    pv_document = json.loads(PV_DOCUMENT.read_text(encoding="utf-8"))
    quant_document = json.loads(QUANT_DOCUMENT.read_text(encoding="utf-8"))
    pv_files = json.loads(PV_FILES.read_text(encoding="utf-8"))
    quant_files = json.loads(QUANT_FILES.read_text(encoding="utf-8"))

    rows: list[dict[str, Any]] = []
    animal_audits: dict[str, Any] = {}
    for animal in ANIMALS:
        object_path = RAW_ROOT / f"Rat_{animal}_quantifier_IEB_Objects_All.csv"
        nut_path = RAW_ROOT / f"Rat_{animal}_quantifier_IEB.nut"
        anchoring_path = RAW_ROOT / f"Rat{animal}_anchoring_parv.json"
        frame = pd.read_csv(object_path, sep=";")
        nut = parse_nut(nut_path)
        anchoring = json.loads(anchoring_path.read_text(encoding="utf-8"))
        molecular = frame.loc[frame["Region ID"] == MOLECULAR_LABEL]
        deep = frame.loc[frame["Region ID"] == DEEP_CEREBELLUM_LABEL]
        total = int(len(frame))
        molecular_count = int(len(molecular))
        deep_count = int(len(deep))
        rows.append(
            {
                "animal_id": animal,
                "total_objects": total,
                "molecular_layer_objects": molecular_count,
                "deep_cerebellum_objects": deep_count,
                "molecular_fraction_of_all_objects": molecular_count / total,
                "deep_fraction_of_all_objects": deep_count / total,
                "molecular_to_deep_object_ratio": molecular_count / deep_count,
                "molecular_object_area_median_um2": float(molecular["Object area"].median()),
                "deep_object_area_median_um2": float(deep["Object area"].median()),
                "quantification_atlas_version": nut.get("label_file"),
                "anchoring_target": anchoring.get("target"),
                "anchored_section_count": len(anchoring.get("slices", [])),
            }
        )
        object_record = file_record_by_title(
            quant_files,
            f"Rat {animal} quantifier_IEB_Objects_All.csv",
            excluded_url_fragment="Output_dir_colliculi",
        )
        anchoring_record = file_record_by_title(
            pv_files, f"Rat{animal}_anchoring_parv.json"
        )
        animal_audits[animal] = {
            "object_table": {
                "path": str(object_path.relative_to(ROOT)),
                "sha256": digest(object_path),
                "repository_file_id": object_record["id"],
                "repository_url": (object_record.get("iri") or {}).get("url"),
                "row_count": total,
                "columns": list(frame.columns),
            },
            "quantifier_configuration": {
                "path": str(nut_path.relative_to(ROOT)),
                "sha256": digest(nut_path),
                "label_file": nut.get("label_file"),
                "coordinate_extraction": nut.get("coordinate_extraction"),
                "global_pixel_scale": nut.get("global_pixel_scale"),
            },
            "v4_anchoring": {
                "path": str(anchoring_path.relative_to(ROOT)),
                "sha256": digest(anchoring_path),
                "repository_file_id": anchoring_record["id"],
                "repository_url": (anchoring_record.get("iri") or {}).get("url"),
                "target": anchoring.get("target"),
                "target_resolution": anchoring.get("target-resolution"),
                "section_count": len(anchoring.get("slices", [])),
            },
        }

    summary = pd.DataFrame(rows).sort_values("animal_id")
    DERIVED_ROOT.mkdir(parents=True, exist_ok=True)
    summary.to_csv(SUMMARY_OUTPUT, index=False)
    quant_versions = sorted(summary["quantification_atlas_version"].unique())
    anchoring_targets = sorted(summary["anchoring_target"].unique())
    source_version_mismatch = bool(
        quant_versions == ["WHS Atlas Rat v2"]
        and anchoring_targets == ["WHS_Rat_v4_39um.cutlas"]
    )
    animal_level_data_complete = bool(
        len(summary) == 4 and summary["total_objects"].gt(0).all()
    )
    v4_anchoring_complete = bool(summary["anchored_section_count"].gt(0).all())
    license_verified = (
        pv_csl.get("copyright") == "Creative Commons Attribution 4.0 International"
        and quant_csl.get("copyright") == "Creative Commons Attribution Share Alike 4.0 International"
        and pv_document["fields"]["dataAccessibility"]["value"] == "free access"
        and quant_document["fields"]["dataAccessibility"]["value"] == "free access"
    )
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": "open_rat_pv_histology_and_whs_v4_anchoring_available_but_purkinje_specific_v4_quantification_absent",
        "contract": contract,
        "datasets": {
            "raw_histology": {
                "doi": pv_csl["DOI"],
                "released_on": pv_document["fields"]["releasedAt"]["value"],
                "license": pv_csl["copyright"],
                "repository_id": pv_document["fields"]["fileRepositoryId"],
                "repository_file_count": pv_files["total"],
                "marker": "parvalbumin",
                "animal_count": 4,
            },
            "published_quantification": {
                "doi": quant_csl["DOI"],
                "released_on": quant_document["fields"]["releasedAt"]["value"],
                "license": quant_csl["copyright"],
                "repository_id": quant_document["fields"]["fileRepositoryId"],
                "repository_file_count": quant_files["total"],
                "atlas_version": quant_versions,
            },
        },
        "animal_audits": animal_audits,
        "cerebellar_object_summary": {
            "path": str(SUMMARY_OUTPUT.relative_to(ROOT)),
            "sha256": digest(SUMMARY_OUTPUT),
            "rows": rows,
            "molecular_to_deep_ratio_range": [
                float(summary["molecular_to_deep_object_ratio"].min()),
                float(summary["molecular_to_deep_object_ratio"].max()),
            ],
            "interpretation": (
                "PV-positive object counts are abundant in both WHS v2 cerebellar labels 4 and 5. "
                "Without Purkinje-specific morphology or co-labeling, these objects cannot define a Purkinje soma layer."
            ),
        },
        "version_audit": {
            "published_object_table_atlas_versions": quant_versions,
            "raw_histology_anchoring_targets": anchoring_targets,
            "v2_quantification_v4_anchoring_mismatch": source_version_mismatch,
            "cross_version_coordinate_reuse_allowed": False,
            "v4_reprocessing_technically_possible": v4_anchoring_complete,
            "v4_reprocessed_object_coordinates_available": False,
        },
        "identity_audit": {
            "stain": "parvalbumin DAB immunohistochemistry",
            "parvalbumin_is_purkinje_specific": False,
            "purkinje_morphology_classifier_available": False,
            "purkinje_specific_colabel_available": False,
            "purkinje_soma_layer_mask_available": False,
            "allowed_evidence_class": "animal_level_pv_histology_trend_not_purkinje_identity",
        },
        "gates": {
            "open_license_and_access_verified": license_verified,
            "four_animal_raw_pv_histology_available": animal_level_data_complete,
            "four_animal_whs_v2_object_tables_available": animal_level_data_complete,
            "four_animal_whs_v4_anchoring_available": v4_anchoring_complete,
            "v2_v4_version_mismatch_detected": source_version_mismatch,
            "v4_reprocessing_required": True,
            "v4_reprocessed_point_coordinates_available": False,
            "purkinje_specific_cell_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "formal_registered_dn_pc_masks_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failures": [
            "published_object_tables_use_whs_v2_while_new_anchoring_targets_whs_v4",
            "parvalbumin_objects_are_not_purkinje_specific",
            "no_v4_reprocessed_purkinje_soma_coordinates_or_mask",
        ],
        "next_required_processing": [
            "Re-run segmentation and coordinate extraction from the CC-BY raw PV sections using the released WHS v4 VisuAlign anchoring files.",
            "Apply a preregistered Purkinje morphology classifier or Purkinje-specific co-label validation rather than treating all PV objects as Purkinje cells.",
            "Construct an animal-level WHS v4 Purkinje soma-density map with held-out manual validation and uncertainty.",
            "Keep the resulting histology map research-only until subject-specific skull CT/MRI registration exists.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in required},
        "derived_hashes": {str(SUMMARY_OUTPUT.relative_to(ROOT)): digest(SUMMARY_OUTPUT)},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
