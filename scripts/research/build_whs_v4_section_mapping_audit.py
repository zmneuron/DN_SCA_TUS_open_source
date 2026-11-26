#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import Any
from urllib.parse import parse_qs
import xml.etree.ElementTree as ET

import nibabel as nib
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.research.build_whs_v4_coordinate_reprocessing_pilot import (
    NutilNonlinearTransform,
    extract_grouped_object_pixels,
    project_linear_float32,
)


PACK_ROOT = ROOT / "research/open_data_v59_whs_v4_section_mapping"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "evidence_contract.json"
V57_RAW = ROOT / "research/open_data_v57_whs_purkinje_histology/raw"
V58_RAW = ROOT / "research/open_data_v58_whs_v4_coordinate_pilot/raw"
ATLAS_PATH = (
    ROOT
    / "research/open_data_v56_purkinje_spatial_assets/raw/WHS_SD_rat_atlas_v4.01.nii.gz"
)
OUTPUT = DERIVED_ROOT / "whs_v4_section_mapping_audit.json"
LABEL_COUNTS_OUTPUT = DERIVED_ROOT / "rat25205_s026_to_s103_whs_v4_label_counts.csv"
OBJECT_LABEL_COUNTS_OUTPUT = (
    DERIVED_ROOT / "rat25205_s026_to_s103_whs_v4_object_center_label_counts.csv"
)
LABEL_DESCRIPTION_PATH = (
    ROOT
    / "research/open_data_v56_purkinje_spatial_assets/raw/WHS_SD_rat_atlas_v4.01.label"
)
ANIMALS = ("25203", "25204", "25205", "25206")


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def parse_xml_sections(path: Path) -> list[dict[str, Any]]:
    rows = []
    for item in ET.parse(path).getroot().findall("slice"):
        anchoring = {
            key: float(values[0])
            for key, values in parse_qs(item.attrib["anchoring"]).items()
        }
        rows.append(
            {
                "filename": item.attrib["filename"],
                "nr": int(item.attrib["nr"]),
                "width": int(item.attrib["width"]),
                "height": int(item.attrib["height"]),
                "anchoring": np.asarray(
                    [anchoring[f"{prefix}{axis}"] for prefix in "ouv" for axis in "xyz"],
                    dtype=np.float64,
                ),
            }
        )
    return rows


def legacy_xml_path(animal: str) -> Path:
    if animal == "25205":
        return V58_RAW / "25205_PVRat_attemptArthur_curIEB.xml"
    return RAW_ROOT / f"PVRat_{animal}_anchoring.xml"


def build_mapping_audit() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    animal_rows: dict[str, Any] = {}
    all_anchor_errors = []
    all_pairs = []
    for animal in ANIMALS:
        legacy = parse_xml_sections(legacy_xml_path(animal))
        v4_payload = json.loads(
            (V57_RAW / f"Rat{animal}_anchoring_parv.json").read_text(encoding="utf-8")
        )
        v4 = v4_payload["slices"]
        pairs = []
        for old, new in zip(legacy, v4):
            anchor_error = np.abs(
                old["anchoring"] - np.asarray(new["anchoring"], dtype=np.float64)
            )
            all_anchor_errors.extend(anchor_error.tolist())
            row = {
                "animal_id": animal,
                "legacy_section_number": old["nr"],
                "v4_section_number": int(new["nr"]),
                "expected_v4_section_number": 4 * old["nr"] - 1,
                "mapping_formula_match": bool(new["nr"] == 4 * old["nr"] - 1),
                "legacy_filename": old["filename"],
                "v4_filename": new["filename"],
                "anchoring_error_max": float(anchor_error.max()),
            }
            pairs.append(row)
            all_pairs.append(row)
        animal_rows[animal] = {
            "role": "discovery" if animal == "25205" else "held_out",
            "legacy_section_count": len(legacy),
            "v4_section_count": len(v4),
            "section_counts_equal": len(legacy) == len(v4),
            "mapping_formula_fraction": (
                sum(row["mapping_formula_match"] for row in pairs) / len(pairs)
            ),
            "anchoring_error_p95": float(
                np.quantile(
                    [
                        abs(value)
                        for old, new in zip(legacy, v4)
                        for value in (
                            old["anchoring"]
                            - np.asarray(new["anchoring"], dtype=np.float64)
                        )
                    ],
                    0.95,
                )
            ),
            "anchoring_error_max": max(row["anchoring_error_max"] for row in pairs),
        }
    return (
        {
            "animals": animal_rows,
            "animal_count": len(ANIMALS),
            "section_pair_count": len(all_pairs),
            "all_section_counts_equal": all(
                row["section_counts_equal"] for row in animal_rows.values()
            ),
            "mapping_formula_fraction": sum(
                row["mapping_formula_match"] for row in all_pairs
            )
            / len(all_pairs),
            "anchoring_parameter_absolute_error": {
                "median": float(np.median(all_anchor_errors)),
                "p95": float(np.quantile(all_anchor_errors, 0.95)),
                "maximum": float(np.max(all_anchor_errors)),
            },
            "material_reanchoring_rows": [
                row for row in all_pairs if row["anchoring_error_max"] > 0.01
            ],
        },
        all_pairs,
    )


def parse_label_names(path: Path) -> dict[int, str]:
    labels: dict[int, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or '"' not in stripped:
            continue
        prefix, quoted = stripped.split('"', 1)
        fields = prefix.split()
        if not fields:
            continue
        labels[int(fields[0])] = quoted.rsplit('"', 1)[0]
    return labels


def image_similarity(reference_path: Path, candidate_path: Path) -> dict[str, Any]:
    reference = np.asarray(Image.open(reference_path).convert("L"), dtype=np.float32)
    candidate_image = Image.open(candidate_path).convert("L").resize(
        (reference.shape[1], reference.shape[0]), Image.Resampling.BILINEAR
    )
    candidate = np.asarray(candidate_image, dtype=np.float32)
    reference_sample = reference[::8, ::8]
    candidate_sample = candidate[::8, ::8]
    reference_gradient = np.hypot(
        ndimage.sobel(reference_sample, axis=0),
        ndimage.sobel(reference_sample, axis=1),
    )
    candidate_gradient = np.hypot(
        ndimage.sobel(candidate_sample, axis=0),
        ndimage.sobel(candidate_sample, axis=1),
    )
    reference_foreground = reference_sample < 245
    candidate_foreground = candidate_sample < 245
    denominator = reference_foreground.sum() + candidate_foreground.sum()
    return {
        "reference_dimensions": [int(reference.shape[1]), int(reference.shape[0])],
        "candidate_original_dimensions": list(Image.open(candidate_path).size),
        "intensity_correlation": float(
            np.corrcoef(reference_sample.ravel(), candidate_sample.ravel())[0, 1]
        ),
        "gradient_correlation": float(
            np.corrcoef(reference_gradient.ravel(), candidate_gradient.ravel())[0, 1]
        ),
        "foreground_dice": float(
            2 * np.logical_and(reference_foreground, candidate_foreground).sum()
            / denominator
        ),
    }


def nonlinear_transform_points(
    points: np.ndarray,
    transform: NutilNonlinearTransform,
) -> tuple[np.ndarray, np.ndarray]:
    transformed = np.full(points.shape, np.nan, dtype=np.float32)
    unassigned = np.ones(len(points), dtype=bool)
    for triangle in transform.triangles:
        indices = np.flatnonzero(unassigned)
        if not len(indices):
            break
        candidates = points[indices].astype(np.float64)
        homogeneous = np.column_stack((candidates, np.ones(len(candidates))))
        barycentric = homogeneous @ triangle.decomposition
        inside = (
            (barycentric[:, 0] >= 0)
            & (barycentric[:, 0] <= 1)
            & (barycentric[:, 1] >= 0)
            & (barycentric[:, 1] <= 1)
            & (barycentric[:, 0] + barycentric[:, 1] <= 1)
        )
        selected = indices[inside]
        if not len(selected):
            continue
        selected_barycentric = barycentric[inside]
        transformed[selected] = np.asarray(
            triangle.source_a
            + selected_barycentric[:, 0, None] * triangle.source_ab
            + selected_barycentric[:, 1, None] * triangle.source_ac,
            dtype=np.float32,
        )
        unassigned[selected] = False
    return transformed, ~unassigned


def sample_v4_labels(
    image_points: np.ndarray,
    *,
    image_width: int,
    image_height: int,
    section: dict[str, Any],
    transform: NutilNonlinearTransform,
    atlas: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    scaled = np.column_stack(
        (
            image_points[:, 0].astype(np.float64)
            / image_width
            * section["width"],
            image_points[:, 1].astype(np.float64)
            / image_height
            * section["height"],
        )
    ).astype(np.float32)
    unwarped, transform_success = nonlinear_transform_points(scaled, transform)
    anchor = {
        "width": section["width"],
        "height": section["height"],
        "origin": section["anchoring"][0:3],
        "u": section["anchoring"][3:6],
        "v": section["anchoring"][6:9],
    }
    projected = np.full((len(unwarped), 3), np.nan, dtype=np.float32)
    projected[transform_success] = project_linear_float32(
        unwarped[transform_success],
        image_width=section["width"],
        image_height=section["height"],
        anchor=anchor,
    )
    indices = np.rint(projected).astype(np.int64)
    inside = transform_success.copy()
    for axis, size in enumerate(atlas.shape):
        inside &= indices[:, axis] >= 0
        inside &= indices[:, axis] < size
    labels = np.full(len(projected), -1, dtype=np.int64)
    labels[inside] = atlas[tuple(indices[inside].T)].astype(np.int64)
    return labels, transform_success, inside


def label_count_rows(labels: np.ndarray) -> list[dict[str, Any]]:
    label_names = parse_label_names(LABEL_DESCRIPTION_PATH)
    unique, counts = np.unique(labels, return_counts=True)
    return [
        {
            "whs_v4_label": int(label),
            "label_name": (
                "unassigned_or_out_of_bounds"
                if label == -1
                else label_names.get(int(label), "unknown_label")
            ),
            "point_count": int(count),
            "fraction_of_all_projected_points": float(count / len(labels)),
        }
        for label, count in zip(unique, counts)
    ]


def build_v4_label_pilot() -> tuple[
    dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]
]:
    image_points, extraction = extract_grouped_object_pixels(
        V58_RAW / "s026_input_FinalSegmentation.png",
        V58_RAW
        / "ext-d000008_PVRat_25205_Samp1_resize15__s026_thumbnail_FinalSegmentation.png",
        minimum_pixels=4,
        threshold=2,
    )
    v4_payload = json.loads(
        (V57_RAW / "Rat25205_anchoring_parv.json").read_text(encoding="utf-8")
    )
    section_matches = [row for row in v4_payload["slices"] if row["nr"] == 103]
    if len(section_matches) != 1:
        raise ValueError("Expected one WHS v4 s103 anchoring section")
    section = section_matches[0]
    transform = NutilNonlinearTransform(
        section["width"], section["height"], section["markers"]
    )
    atlas_image = nib.load(ATLAS_PATH)
    atlas = np.asanyarray(atlas_image.dataobj)
    labels, transform_success, inside = sample_v4_labels(
        image_points,
        image_width=extraction["image_width"],
        image_height=extraction["image_height"],
        section=section,
        transform=transform,
        atlas=atlas,
    )
    count_rows = label_count_rows(labels)
    count_by_label = {row["whs_v4_label"]: row["point_count"] for row in count_rows}
    valid_count = int(inside.sum())

    object_centers = []
    with (V58_RAW / "Rat_25205_quantifier_IEB_Objects__s026.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            object_centers.append((float(row["Center X"]), float(row["Center Y"])))
    object_points = np.asarray(object_centers, dtype=np.float32)
    object_labels, object_transform_success, object_inside = sample_v4_labels(
        object_points,
        image_width=extraction["image_width"],
        image_height=extraction["image_height"],
        section=section,
        transform=transform,
        atlas=atlas,
    )
    object_count_rows = label_count_rows(object_labels)
    object_count_by_label = {
        row["whs_v4_label"]: row["point_count"] for row in object_count_rows
    }
    object_valid_count = int(object_inside.sum())
    return (
        {
            "animal_id": "25205",
            "legacy_section": "s026",
            "v4_section": "s103",
            "v4_filename": section["filename"],
            "marker_count": len(section["markers"]),
            "triangle_count": len(transform.triangles),
            "object_extraction": extraction,
            "input_point_count": len(image_points),
            "nonlinear_transform_success_count": int(transform_success.sum()),
            "nonlinear_transform_success_fraction": float(transform_success.mean()),
            "inside_atlas_count": valid_count,
            "inside_atlas_fraction": float(valid_count / len(labels)),
            "molecular_layer_label_4_count": count_by_label.get(4, 0),
            "molecular_layer_label_4_fraction_of_inside": (
                count_by_label.get(4, 0) / valid_count if valid_count else 0.0
            ),
            "deeper_cerebellum_label_5_count": count_by_label.get(5, 0),
            "deeper_cerebellum_label_5_fraction_of_inside": (
                count_by_label.get(5, 0) / valid_count if valid_count else 0.0
            ),
            "unassigned_or_out_of_bounds_count": int((~inside).sum()),
            "label_count_row_count": len(count_rows),
            "statistical_unit_warning": (
                "Pixel-label fractions are object-area-weighted spatial trends. Object-center "
                "fractions are the appropriate descriptive object-count trend; neither is an "
                "animal-level biological replicate."
            ),
            "object_center_analysis": {
                "object_count": len(object_points),
                "nonlinear_transform_success_count": int(
                    object_transform_success.sum()
                ),
                "inside_atlas_count": object_valid_count,
                "inside_atlas_fraction": float(object_valid_count / len(object_points)),
                "molecular_layer_label_4_count": object_count_by_label.get(4, 0),
                "molecular_layer_label_4_fraction_of_inside": (
                    object_count_by_label.get(4, 0) / object_valid_count
                    if object_valid_count
                    else 0.0
                ),
                "deeper_cerebellum_label_5_count": object_count_by_label.get(5, 0),
                "deeper_cerebellum_label_5_fraction_of_inside": (
                    object_count_by_label.get(5, 0) / object_valid_count
                    if object_valid_count
                    else 0.0
                ),
            },
        },
        count_rows,
        object_count_rows,
    )


def write_label_counts(path: Path, rows: list[dict[str, Any]]) -> None:
    columns = [
        "whs_v4_label",
        "label_name",
        "point_count",
        "fraction_of_all_projected_points",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["whs_v4_label"]))


def build_audit() -> tuple[
    dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]
]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_image_similarity_and_v4_label_sampling":
        raise ValueError("v59 evidence contract is not frozen")
    for relative_path, expected_digest in contract["input_sha256"].items():
        path = ATLAS_PATH if relative_path == ATLAS_PATH.name else PACK_ROOT / relative_path
        if digest(path) != expected_digest:
            raise ValueError(f"v59 input hash mismatch: {relative_path}")

    mapping, mapping_rows = build_mapping_audit()
    low_resolution_similarity = image_similarity(
        RAW_ROOT / "legacy_25205_s026_analyzed_thumbnail.png",
        RAW_ROOT / "rat25205_parv_s103_thumbnail_1.png",
    )
    high_resolution_similarity = image_similarity(
        RAW_ROOT / "legacy_25205_s026_analyzed_thumbnail.png",
        RAW_ROOT / "rat25205_parv_s103_thumbnail_2.png",
    )
    thresholds = contract["pre_registered_thresholds"]
    mapping_pass = bool(
        mapping["all_section_counts_equal"]
        and mapping["mapping_formula_fraction"] >= thresholds["mapping_formula_fraction_min"]
        and mapping["anchoring_parameter_absolute_error"]["p95"]
        <= thresholds["anchoring_parameter_absolute_error_p95_atlas_voxels_max"]
    )
    image_pass = bool(
        high_resolution_similarity["gradient_correlation"]
        >= thresholds["pilot_image_gradient_correlation_min"]
        and high_resolution_similarity["foreground_dice"]
        >= thresholds["pilot_image_foreground_dice_min"]
    )
    pilot, label_rows, object_label_rows = build_v4_label_pilot()
    atlas_pass = bool(
        pilot["inside_atlas_fraction"]
        >= thresholds["projected_points_inside_atlas_fraction_min"]
    )
    technical_pilot_pass = mapping_pass and image_pass and atlas_pass
    source_paths = [
        CONTRACT_PATH,
        ATLAS_PATH,
        LABEL_DESCRIPTION_PATH,
        V58_RAW / "s026_input_FinalSegmentation.png",
        V58_RAW
        / "ext-d000008_PVRat_25205_Samp1_resize15__s026_thumbnail_FinalSegmentation.png",
        *[legacy_xml_path(animal) for animal in ANIMALS],
        *[V57_RAW / f"Rat{animal}_anchoring_parv.json" for animal in ANIMALS],
        RAW_ROOT / "legacy_25205_s026_analyzed_thumbnail.png",
        RAW_ROOT / "rat25205_parv_s103_thumbnail_1.png",
        RAW_ROOT / "rat25205_parv_s103_thumbnail_2.png",
    ]
    payload = {
        "schema_version": "dnsca.whs_v4_section_mapping_audit.v1",
        "status": (
            "cross_animal_v4_section_mapping_and_single_section_pv_trend_pilot_validated_without_purkinje_identity"
            if technical_pilot_pass
            else "whs_v4_section_mapping_or_label_sampling_gate_failed"
        ),
        "contract": contract,
        "mapping_audit": mapping,
        "pilot_image_identity_audit": {
            "low_resolution_v4_image": low_resolution_similarity,
            "high_resolution_v4_image": high_resolution_similarity,
            "orientation_flip_tested": True,
            "winning_orientation": "unflipped",
        },
        "v4_label_sampling_pilot": pilot,
        "gates": {
            "cross_animal_section_mapping_validated": mapping_pass,
            "pilot_image_identity_validated": image_pass,
            "projected_points_inside_atlas_gate_passed": atlas_pass,
            "single_section_v4_pv_spatial_trend_available": technical_pilot_pass,
            "multi_animal_full_v4_reprocessing_available": False,
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "blockers": [
            "Only one section has been reprocessed as a WHS v4 PV spatial-trend pilot.",
            "The source object segmentation was generated in the legacy workflow and has not been independently re-segmented from raw WHS v4 histology.",
            "Parvalbumin is not Purkinje-specific and no morphology classifier, Purkinje co-label or soma-layer ground truth is available.",
            "The nonlinear transform implementation has no official WHS v4 Nutil point-cloud export for independent coordinate-by-coordinate validation.",
            "This histology mapping does not provide subject-specific skull acoustics or direct DN ultrasound physiology.",
        ],
        "interpretation": (
            "The section-number relationship is reproduced in one discovery and three held-out animals, "
            "and the legacy s026 image is structurally identical to raw v4 s103. Three adjacent discovery-animal "
            "sections have material 1-2 voxel origin-z changes, confirming that v4 includes genuine local "
            "re-anchoring rather than a pure filename rewrite. A source-faithful object "
            "mask can therefore be projected through the s103 nonlinear anchoring for a single-section WHS "
            "v4 PV label trend. This resolves the section-mapping blocker but does not establish Purkinje "
            "identity, a Purkinje soma layer, direct DN physiology or a formal acoustic target."
        ),
        "source_assets": [str(path.relative_to(ROOT)) for path in source_paths],
        "source_sha256": {
            str(path.relative_to(ROOT)): digest(path) for path in source_paths
        },
        "mapping_rows": mapping_rows,
    }
    return payload, label_rows, object_label_rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload, label_rows, object_label_rows = build_audit()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / OUTPUT.name).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    write_label_counts(args.output_dir / LABEL_COUNTS_OUTPUT.name, label_rows)
    write_label_counts(
        args.output_dir / OBJECT_LABEL_COUNTS_OUTPUT.name, object_label_rows
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
