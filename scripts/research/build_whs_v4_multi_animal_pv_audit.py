#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

import nibabel as nib
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.research.build_whs_v4_coordinate_reprocessing_pilot import (
    NutilNonlinearTransform,
)
from scripts.research.build_whs_v4_section_mapping_audit import (
    ATLAS_PATH,
    LABEL_DESCRIPTION_PATH,
    V57_RAW,
    legacy_xml_path,
    parse_label_names,
    parse_xml_sections,
    sample_v4_labels,
)


PACK_ROOT = ROOT / "research/open_data_v60_whs_v4_multi_animal_pv"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "evidence_contract.json"
V57_METADATA = ROOT / "research/open_data_v57_whs_purkinje_histology/metadata"
V59_AUDIT_PATH = (
    ROOT
    / "research/open_data_v59_whs_v4_section_mapping/derived/whs_v4_section_mapping_audit.json"
)
OUTPUT = DERIVED_ROOT / "whs_v4_multi_animal_pv_audit.json"
ANIMAL_SUMMARY_OUTPUT = DERIVED_ROOT / "whs_v4_pv_animal_summary.csv"
LABEL_COUNTS_OUTPUT = DERIVED_ROOT / "whs_v4_pv_label_counts_by_animal.csv"
TRANSITIONS_OUTPUT = DERIVED_ROOT / "whs_v2_to_v4_label_transitions_by_animal.csv"
SECTION_QC_OUTPUT = DERIVED_ROOT / "whs_v4_pv_section_qc.csv"
LOAO_OUTPUT = DERIVED_ROOT / "whs_v4_pv_leave_one_animal_out.csv"
ANIMALS = ("25203", "25204", "25205", "25206")
RESIZE_FACTOR = 0.15


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def input_paths() -> dict[str, Path]:
    result: dict[str, Path] = {
        ATLAS_PATH.name: ATLAS_PATH,
        LABEL_DESCRIPTION_PATH.name: LABEL_DESCRIPTION_PATH,
    }
    for animal in ANIMALS:
        object_name = f"Rat_{animal}_quantifier_IEB_Objects_All.csv"
        result[object_name] = V57_RAW / object_name
        result[legacy_xml_path(animal).name] = legacy_xml_path(animal)
        anchor_name = f"Rat{animal}_anchoring_parv.json"
        result[anchor_name] = V57_RAW / anchor_name
    return result


def write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def process_animal(
    animal: str,
    atlas: np.ndarray,
    label_names: dict[int, str],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    object_path = V57_RAW / f"Rat_{animal}_quantifier_IEB_Objects_All.csv"
    frame = pd.read_csv(
        object_path,
        sep=";",
        usecols=["Section ID", "Center X", "Center Y", "Region ID"],
    )
    frame["legacy_section_number"] = (
        frame["Section ID"].str.extract(r"(\d+)")[0].astype(int)
    )
    legacy_sections = {
        row["nr"]: row for row in parse_xml_sections(legacy_xml_path(animal))
    }
    v4_payload = json.loads(
        (V57_RAW / f"Rat{animal}_anchoring_parv.json").read_text(encoding="utf-8")
    )
    v4_sections = {
        int(row["nr"]): row for row in v4_payload["slices"]
    }
    all_labels = np.full(len(frame), -1, dtype=np.int64)
    transform_success = np.zeros(len(frame), dtype=bool)
    inside = np.zeros(len(frame), dtype=bool)
    bounds_valid = np.zeros(len(frame), dtype=bool)
    section_rows = []
    for legacy_number, section_frame in frame.groupby("legacy_section_number"):
        legacy = legacy_sections[int(legacy_number)]
        v4_number = 4 * int(legacy_number) - 1
        if v4_number not in v4_sections:
            raise ValueError(
                f"Missing v4 section {v4_number} for animal {animal}, legacy {legacy_number}"
            )
        v4 = v4_sections[v4_number]
        image_width = int(legacy["width"] * RESIZE_FACTOR)
        image_height = int(legacy["height"] * RESIZE_FACTOR)
        points = section_frame[["Center X", "Center Y"]].to_numpy(dtype=np.float32)
        section_bounds_valid = (
            (points[:, 0] >= 0)
            & (points[:, 0] < image_width)
            & (points[:, 1] >= 0)
            & (points[:, 1] < image_height)
        )
        if not section_bounds_valid.all():
            raise ValueError(
                f"Legacy object centers exceed inferred image bounds: {animal} s{legacy_number:03d}"
            )
        transform = NutilNonlinearTransform(
            int(v4["width"]), int(v4["height"]), v4.get("markers", [])
        )
        labels, section_transform_success, section_inside = sample_v4_labels(
            points,
            image_width=image_width,
            image_height=image_height,
            section=v4,
            transform=transform,
            atlas=atlas,
        )
        indices = section_frame.index.to_numpy()
        all_labels[indices] = labels
        transform_success[indices] = section_transform_success
        inside[indices] = section_inside
        bounds_valid[indices] = section_bounds_valid
        section_rows.append(
            {
                "animal_id": animal,
                "legacy_section_number": int(legacy_number),
                "v4_section_number": v4_number,
                "v4_filename": v4["filename"],
                "object_count": len(section_frame),
                "legacy_image_width": image_width,
                "legacy_image_height": image_height,
                "marker_count": len(v4.get("markers", [])),
                "triangle_count": len(transform.triangles),
                "legacy_bounds_fraction": float(section_bounds_valid.mean()),
                "nonlinear_transform_success_fraction": float(
                    section_transform_success.mean()
                ),
                "inside_atlas_fraction": float(section_inside.mean()),
            }
        )

    unique, counts = np.unique(all_labels, return_counts=True)
    label_rows = [
        {
            "animal_id": animal,
            "whs_v4_label": int(label),
            "label_name": (
                "unassigned_or_out_of_bounds"
                if label == -1
                else label_names.get(int(label), "unknown_label")
            ),
            "object_count": int(count),
            "fraction_of_animal_objects": float(count / len(frame)),
        }
        for label, count in zip(unique, counts)
    ]
    label_counts = {int(label): int(count) for label, count in zip(unique, counts)}
    transitions = (
        pd.DataFrame(
            {
                "legacy_whs_v2_label": frame["Region ID"].fillna(-1).astype(int),
                "whs_v4_label": all_labels,
            }
        )
        .value_counts()
        .reset_index(name="object_count")
    )
    transition_rows = [
        {
            "animal_id": animal,
            "legacy_whs_v2_label": int(row.legacy_whs_v2_label),
            "whs_v4_label": int(row.whs_v4_label),
            "whs_v4_label_name": (
                "unassigned_or_out_of_bounds"
                if row.whs_v4_label == -1
                else label_names.get(int(row.whs_v4_label), "unknown_label")
            ),
            "object_count": int(row.object_count),
            "fraction_of_animal_objects": float(row.object_count / len(frame)),
        }
        for row in transitions.itertuples(index=False)
    ]
    valid_count = int(inside.sum())
    summary = {
        "animal_id": animal,
        "object_count": len(frame),
        "object_bearing_section_count": int(frame["legacy_section_number"].nunique()),
        "anchored_section_count": len(legacy_sections),
        "empty_anchored_section_count": len(legacy_sections)
        - int(frame["legacy_section_number"].nunique()),
        "legacy_bounds_fraction": float(bounds_valid.mean()),
        "section_mapping_fraction": 1.0,
        "nonlinear_transform_success_fraction": float(transform_success.mean()),
        "inside_atlas_fraction": float(inside.mean()),
        "molecular_layer_label_4_count": label_counts.get(4, 0),
        "molecular_layer_label_4_fraction_of_inside": (
            label_counts.get(4, 0) / valid_count if valid_count else 0.0
        ),
        "cerebellum_unspecified_label_5_count": label_counts.get(5, 0),
        "cerebellum_unspecified_label_5_fraction_of_inside": (
            label_counts.get(5, 0) / valid_count if valid_count else 0.0
        ),
        "unassigned_or_out_of_bounds_count": label_counts.get(-1, 0),
        "legacy_whs_v2_clear_label_count": int(frame["Region ID"].isna().sum()),
        "legacy_whs_v2_clear_label_fraction": float(frame["Region ID"].isna().mean()),
    }
    return summary, label_rows, transition_rows, section_rows


def descriptive_summary(values: list[float]) -> dict[str, float]:
    array = np.asarray(values, dtype=np.float64)
    mean = float(array.mean())
    return {
        "mean": mean,
        "median": float(np.median(array)),
        "minimum": float(array.min()),
        "maximum": float(array.max()),
        "standard_deviation": float(array.std(ddof=1)),
        "coefficient_of_variation": float(array.std(ddof=1) / mean) if mean else 0.0,
    }


def build_audit() -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_multi_animal_v4_projection":
        raise ValueError("v60 evidence contract is not frozen")
    paths = input_paths()
    for name, expected_digest in contract["input_sha256"].items():
        if name not in paths or digest(paths[name]) != expected_digest:
            raise ValueError(f"v60 input hash mismatch: {name}")
    v59 = json.loads(V59_AUDIT_PATH.read_text(encoding="utf-8"))
    if not v59.get("gates", {}).get("cross_animal_section_mapping_validated"):
        raise ValueError("v59 cross-animal mapping gate is not passed")

    atlas = np.asanyarray(nib.load(ATLAS_PATH).dataobj)
    label_names = parse_label_names(LABEL_DESCRIPTION_PATH)
    animal_rows = []
    label_rows = []
    transition_rows = []
    section_rows = []
    for animal in ANIMALS:
        animal_summary, animal_labels, animal_transitions, animal_sections = (
            process_animal(animal, atlas, label_names)
        )
        animal_rows.append(animal_summary)
        label_rows.extend(animal_labels)
        transition_rows.extend(animal_transitions)
        section_rows.extend(animal_sections)

    thresholds = contract["pre_registered_technical_thresholds"]
    animal_gate_results = {
        row["animal_id"]: {
            "legacy_image_bounds": row["legacy_bounds_fraction"]
            >= thresholds["object_center_legacy_image_bounds_fraction_min_per_animal"],
            "section_mapping": row["section_mapping_fraction"]
            >= thresholds["section_mapping_fraction_min_per_animal"],
            "nonlinear_transform": row["nonlinear_transform_success_fraction"]
            >= thresholds["nonlinear_transform_success_fraction_min_per_animal"],
            "inside_atlas": row["inside_atlas_fraction"]
            >= thresholds["inside_whs_v4_atlas_fraction_min_per_animal"],
        }
        for row in animal_rows
    }
    technical_pass = len(animal_rows) == 4 and all(
        all(results.values()) for results in animal_gate_results.values()
    )
    label4_values = [
        row["molecular_layer_label_4_fraction_of_inside"] for row in animal_rows
    ]
    label5_values = [
        row["cerebellum_unspecified_label_5_fraction_of_inside"]
        for row in animal_rows
    ]
    loao_rows = []
    for held_out in ANIMALS:
        retained = [row for row in animal_rows if row["animal_id"] != held_out]
        loao_rows.append(
            {
                "held_out_animal_id": held_out,
                "retained_animal_count": len(retained),
                "label_4_fraction_mean": float(
                    np.mean(
                        [
                            row["molecular_layer_label_4_fraction_of_inside"]
                            for row in retained
                        ]
                    )
                ),
                "label_5_fraction_mean": float(
                    np.mean(
                        [
                            row["cerebellum_unspecified_label_5_fraction_of_inside"]
                            for row in retained
                        ]
                    )
                ),
            }
        )
    payload = {
        "schema_version": "dnsca.whs_v4_multi_animal_pv_audit.v1",
        "status": (
            "four_animal_whs_v4_pv_object_center_trends_available_without_purkinje_identity"
            if technical_pass
            else "multi_animal_whs_v4_pv_projection_gate_failed"
        ),
        "contract": contract,
        "animal_summaries": {row["animal_id"]: row for row in animal_rows},
        "animal_gate_results": animal_gate_results,
        "animal_level_descriptive_statistics": {
            "molecular_layer_label_4_fraction": descriptive_summary(label4_values),
            "cerebellum_unspecified_label_5_fraction": descriptive_summary(label5_values),
            "animal_count": len(animal_rows),
            "inference_allowed": False,
            "reason": (
                "The animal is the biological unit and n=4 supports descriptive variability only; "
                "the approximately 1.85 million objects are not independent replicates."
            ),
        },
        "gates": {
            "v59_mapping_precondition_passed": True,
            "four_animal_projection_complete": technical_pass,
            "animal_level_variability_available": technical_pass,
            "multi_animal_whs_v4_pv_spatial_trend_available": technical_pass,
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "blockers": [
            "PV-positive segmented objects are not Purkinje-specific and include non-Purkinje populations.",
            "The object masks originate from the legacy segmentation workflow rather than an independently repeated WHS v4 segmentation.",
            "All four animals are adult female Sprague-Dawley rats, so sex and strain generalization are unavailable.",
            "n=4 supports descriptive animal-level variability, not a definitive population estimate.",
            "No subject-specific skull CT, acoustic field, direct DN recording or ultrasound perturbation is present.",
        ],
        "interpretation": (
            "All available PV object centers from four animals are now reprojected through their "
            "section-specific nonlinear WHS v4 anchorings. This replaces the v59 single-section "
            "technical trend with a four-animal descriptive spatial trend and quantifies cross-animal "
            "variation. It still cannot identify Purkinje somata, define a Purkinje layer, calibrate "
            "direct DN ultrasound mechanisms or open formal optimization gates."
        ),
        "source_assets": {
            str(path.relative_to(ROOT)): digest(path) for path in paths.values()
        },
    }
    return payload, animal_rows, label_rows, transition_rows, section_rows, loao_rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload, animal_rows, label_rows, transition_rows, section_rows, loao_rows = (
        build_audit()
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / OUTPUT.name).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    write_csv(args.output_dir / ANIMAL_SUMMARY_OUTPUT.name, animal_rows, list(animal_rows[0]))
    write_csv(args.output_dir / LABEL_COUNTS_OUTPUT.name, label_rows, list(label_rows[0]))
    write_csv(
        args.output_dir / TRANSITIONS_OUTPUT.name,
        transition_rows,
        list(transition_rows[0]),
    )
    write_csv(args.output_dir / SECTION_QC_OUTPUT.name, section_rows, list(section_rows[0]))
    write_csv(args.output_dir / LOAO_OUTPUT.name, loao_rows, list(loao_rows[0]))
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
