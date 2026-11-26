#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import nibabel as nib
import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.research.build_fischer_ratlas_registration_feasibility import (
    deterministic_nifti_gzip,
    dice,
    downsample_grid,
    fit_resolution,
    mask_moments,
    world_transform,
)


PACK_ROOT = ROOT / "research/open_data_v56_purkinje_spatial_assets"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "registration_contract.json"
ZENODO_API_PATH = METADATA_ROOT / "zenodo_8092060_api.json"
NITRC_DOWNLOADS_PATH = METADATA_ROOT / "nitrc_whs_downloads_snapshot.html"
NITRC_LICENSE_PATH = METADATA_ROOT / "nitrc_whs_license_gate_snapshot.html"
DATACITE_STEREOLOGY_PATH = METADATA_ROOT / "datacite_figshare_29236664.json"
FISCHER_MASK_PATH = ROOT / "research/open_data_v55_fischer_ratlas_registration/raw/tpl-Fischer344_desc-brain_mask.nii.gz"
FISCHER_DSEG_PATH = ROOT / "research/open_data_v55_fischer_ratlas_registration/raw/tpl-Fischer344_atlas-v4_dseg.nii.gz"
WHS_ATLAS_PATH = RAW_ROOT / "WHS_SD_rat_atlas_v4.01.nii.gz"
WHS_LABEL_PATH = RAW_ROOT / "WHS_SD_rat_atlas_v4.01.label"
WHS_ILF_PATH = RAW_ROOT / "WHS_SD_rat_atlas_v4_labels.ilf"
WHS_XML_PATH = RAW_ROOT / "WHS_SD_rat_atlas_v4p2.xml"
OUTPUT = DERIVED_ROOT / "whs_purkinje_spatial_proxy_audit.json"
TRANSFORM_OUTPUT = DERIVED_ROOT / "Fischer344_to_WHS_SD_v4_affine_research_only.json"
DN_OUTPUT = DERIVED_ROOT / "Fischer344_dentate_in_WHS_SD_v4_research_only.nii.gz"
MOLECULAR_OUTPUT = DERIVED_ROOT / "WHS_SD_v4_molecular_cerebellar_layer_proxy.nii.gz"
DN_LABELS = (197, 198)
MOLECULAR_LABEL = 4
DEEP_CEREBELLUM_LABEL = 5


def digest(path: Path, algorithm: str = "sha256") -> str:
    result = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def parse_label_names(path: Path) -> dict[int, str]:
    names: dict[int, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.strip().split(maxsplit=7)
        if len(fields) < 8 or not fields[0].isdigit():
            continue
        names[int(fields[0])] = fields[7].strip().strip('"')
    return names


def dn_metrics(
    transform: np.ndarray,
    dseg: np.ndarray,
    moving_affine: np.ndarray,
    fixed_brain: np.ndarray,
    molecular_layer: np.ndarray,
    deep_cerebellum: np.ndarray,
    fixed_affine: np.ndarray,
) -> dict[str, Any]:
    inverse_fixed = np.linalg.inv(fixed_affine)
    metrics: dict[str, Any] = {}
    for label in DN_LABELS:
        indices = np.argwhere(dseg == label)
        moving_world = (moving_affine @ np.column_stack((indices, np.ones(len(indices)))).T).T
        fixed_world = (transform @ moving_world.T).T[:, :3]
        fixed_indices = np.rint(
            (inverse_fixed @ np.column_stack((fixed_world, np.ones(len(fixed_world)))).T).T[:, :3]
        ).astype(int)
        valid = np.all((fixed_indices >= 0) & (fixed_indices < np.asarray(fixed_brain.shape)), axis=1)
        valid_indices = fixed_indices[valid]
        inside_brain = fixed_brain[tuple(valid_indices.T)] if len(valid_indices) else np.asarray([], dtype=bool)
        inside_molecular = molecular_layer[tuple(valid_indices.T)] if len(valid_indices) else np.asarray([], dtype=bool)
        inside_deep = deep_cerebellum[tuple(valid_indices.T)] if len(valid_indices) else np.asarray([], dtype=bool)
        metrics[str(label)] = {
            "source_voxel_count": int(len(indices)),
            "in_bounds_fraction": float(np.mean(valid)),
            "inside_whs_brain_fraction": float(np.mean(inside_brain)) if len(inside_brain) else 0.0,
            "whs_molecular_layer_overlap_fraction": float(np.mean(inside_molecular)) if len(inside_molecular) else 0.0,
            "whs_unspecified_deep_cerebellum_overlap_fraction": float(np.mean(inside_deep)) if len(inside_deep) else 0.0,
            "transformed_centroid_mm": fixed_world.mean(axis=0).tolist(),
        }
    return metrics


def build_audit() -> dict[str, Any]:
    required = (
        CONTRACT_PATH,
        ZENODO_API_PATH,
        NITRC_DOWNLOADS_PATH,
        NITRC_LICENSE_PATH,
        DATACITE_STEREOLOGY_PATH,
        FISCHER_MASK_PATH,
        FISCHER_DSEG_PATH,
        WHS_ATLAS_PATH,
        WHS_LABEL_PATH,
        WHS_ILF_PATH,
        WHS_XML_PATH,
    )
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_v56_fischer_to_whs_registration_audit":
        raise ValueError("v56 registration contract is not frozen")

    zenodo = json.loads(ZENODO_API_PATH.read_text(encoding="utf-8"))
    datacite = json.loads(DATACITE_STEREOLOGY_PATH.read_text(encoding="utf-8"))
    nitrc_license = NITRC_LICENSE_PATH.read_text(encoding="utf-8", errors="replace")
    names = parse_label_names(WHS_LABEL_PATH)
    ilf_root = ElementTree.parse(WHS_ILF_PATH).getroot()
    ilf_names = {int(node.attrib["id"]): node.attrib["name"] for node in ilf_root.findall(".//label")}

    source_files = {file["key"]: file for file in zenodo["files"]}
    label_md5_verified = (
        source_files["WHS_SD_rat_atlas_v4_labels.ilf"]["checksum"] == f"md5:{digest(WHS_ILF_PATH, 'md5')}"
    )
    license_verified = (
        zenodo["metadata"]["license"]["id"] == "cc-by-4.0"
        and "The atlas is freely available under the CC BY 4.0 license" in nitrc_license
    )

    moving_image = nib.load(FISCHER_MASK_PATH)
    moving_mask = np.asanyarray(moving_image.dataobj).astype(bool)
    dseg_image = nib.load(FISCHER_DSEG_PATH)
    dseg = np.rint(np.asanyarray(dseg_image.dataobj)).astype(np.int16)
    fixed_image = nib.load(WHS_ATLAS_PATH)
    fixed_atlas = np.asanyarray(fixed_image.dataobj).astype(np.uint16)
    fixed_brain = fixed_atlas > 0
    molecular_layer = fixed_atlas == MOLECULAR_LABEL
    deep_cerebellum = fixed_atlas == DEEP_CEREBELLUM_LABEL

    coarse_moving, coarse_moving_affine = downsample_grid(moving_mask, moving_image.affine, 10)
    coarse_fixed, coarse_fixed_affine = downsample_grid(fixed_brain, fixed_image.affine, 8)
    coarse_parameters, coarse_transform, coarse_dice, coarse_evaluations = fit_resolution(
        coarse_moving, coarse_moving_affine, coarse_fixed, coarse_fixed_affine, None, True
    )
    fine_moving, fine_moving_affine = downsample_grid(moving_mask, moving_image.affine, 5)
    fine_fixed, fine_fixed_affine = downsample_grid(fixed_brain, fixed_image.affine, 4)
    fine_parameters, fine_transform, fine_dice, fine_evaluations = fit_resolution(
        fine_moving, fine_moving_affine, fine_fixed, fine_fixed_affine, coarse_parameters, False
    )
    moving_centroid, moving_std = mask_moments(fine_moving, fine_moving_affine)
    fixed_centroid, fixed_std = mask_moments(fine_fixed, fine_fixed_affine)
    moment_parameters = np.concatenate((np.zeros(6), fixed_std / moving_std))
    moment_transform = world_transform(moment_parameters, moving_centroid, fixed_centroid)

    variants = {
        "moment_only": dn_metrics(moment_transform, dseg, dseg_image.affine, fixed_brain, molecular_layer, deep_cerebellum, fixed_image.affine),
        "coarse_brain_fit": dn_metrics(coarse_transform, dseg, dseg_image.affine, fixed_brain, molecular_layer, deep_cerebellum, fixed_image.affine),
        "fine_brain_fit": dn_metrics(fine_transform, dseg, dseg_image.affine, fixed_brain, molecular_layer, deep_cerebellum, fixed_image.affine),
    }
    final = variants["fine_brain_fit"]
    inside_brain = all(row["inside_whs_brain_fraction"] >= 0.95 for row in final.values())
    research_spatial_separation = all(
        row["whs_molecular_layer_overlap_fraction"] <= 0.25 for row in final.values()
    )

    mapping = np.linalg.inv(dseg_image.affine) @ np.linalg.inv(fine_transform) @ fixed_image.affine
    source_dn = np.where(np.isin(dseg, DN_LABELS), dseg, 0).astype(np.uint16)
    transferred_dn = ndimage.affine_transform(
        source_dn,
        mapping[:3, :3],
        offset=mapping[:3, 3],
        output_shape=fixed_image.shape,
        order=0,
        mode="constant",
        cval=0,
        prefilter=False,
    ).astype(np.uint16)
    output_header = fixed_image.header.copy()
    output_header.set_data_dtype(np.uint16)
    deterministic_nifti_gzip(nib.Nifti1Image(transferred_dn, fixed_image.affine, output_header), DN_OUTPUT)
    deterministic_nifti_gzip(
        nib.Nifti1Image(molecular_layer.astype(np.uint8), fixed_image.affine, fixed_image.header),
        MOLECULAR_OUTPUT,
    )
    transform_payload = {
        "schema_version": 1,
        "status": "research_only_affine_mask_registration_not_formal",
        "moving_space": "TemplateFlow_Fischer344",
        "fixed_space": "WHS_SD_v4.01",
        "world_transform_fischer_to_whs": fine_transform.tolist(),
        "parameters": fine_parameters.tolist(),
        "brain_mask_dice": fine_dice,
    }
    TRANSFORM_OUTPUT.write_text(
        json.dumps(transform_payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    voxel_volume = float(np.prod(fixed_image.header.get_zooms()[:3]))
    stereology = datacite["data"]["attributes"]
    failures = []
    if not license_verified:
        failures.append("whs_license_not_verified")
    if not label_md5_verified:
        failures.append("whs_ilf_md5_mismatch")
    if not inside_brain:
        failures.append("held_out_dn_not_inside_whs_brain")
    if not research_spatial_separation:
        failures.append("transferred_dn_overlaps_whs_molecular_layer_proxy")
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": (
            "whs_molecular_layer_research_proxy_spatially_separates_transferred_dn_but_is_not_purkinje_layer"
            if research_spatial_separation
            else "whs_molecular_layer_research_proxy_dn_spatial_separation_failed"
        ),
        "contract": contract,
        "license": {
            "id": "CC-BY-4.0",
            "verified_from_zenodo_and_nitrc": license_verified,
        },
        "whs_atlas": {
            "shape": list(fixed_image.shape),
            "voxel_size_mm": [float(value) for value in fixed_image.header.get_zooms()[:3]],
            "unique_label_count": int(len(np.unique(fixed_atlas))),
            "molecular_layer": {
                "label_id": MOLECULAR_LABEL,
                "label_name": names.get(MOLECULAR_LABEL),
                "ilf_label_name": ilf_names.get(MOLECULAR_LABEL),
                "voxel_count": int(np.count_nonzero(molecular_layer)),
                "volume_mm3": float(np.count_nonzero(molecular_layer) * voxel_volume),
                "path": str(MOLECULAR_OUTPUT.relative_to(ROOT)),
                "sha256": digest(MOLECULAR_OUTPUT),
                "evidence_class": "molecular_cerebellar_layer_proxy_not_purkinje_cell_layer",
            },
            "unspecified_deeper_cerebellum": {
                "label_id": DEEP_CEREBELLUM_LABEL,
                "label_name": names.get(DEEP_CEREBELLUM_LABEL),
                "voxel_count": int(np.count_nonzero(deep_cerebellum)),
                "volume_mm3": float(np.count_nonzero(deep_cerebellum) * voxel_volume),
            },
            "explicit_purkinje_cell_layer_label_available": False,
            "explicit_deep_cerebellar_nucleus_labels_available": False,
        },
        "registration": {
            "coarse_brain_mask_dice": coarse_dice,
            "fine_brain_mask_dice": fine_dice,
            "coarse_optimizer_evaluations": coarse_evaluations,
            "fine_optimizer_evaluations": fine_evaluations,
            "fine_world_transform": fine_transform.tolist(),
            "transform_path": str(TRANSFORM_OUTPUT.relative_to(ROOT)),
        },
        "held_out_dn_transfer": {
            "variants": variants,
            "transferred_dn_path": str(DN_OUTPUT.relative_to(ROOT)),
            "transferred_dn_sha256": digest(DN_OUTPUT),
        },
        "open_stereology_dataset": {
            "doi": stereology["doi"],
            "license": stereology["rightsList"][0]["rightsIdentifier"],
            "size_bytes_declared": stereology["sizes"],
            "contains_layer_volumes_and_purkinje_cell_counts": True,
            "contains_3d_spatial_images_or_masks": False,
            "use_allowed": "quantitative_anatomy_trend_only",
        },
        "gates": {
            "whs_open_license_verified": license_verified,
            "whs_atlas_hash_and_label_integrity_verified": label_md5_verified,
            "whole_brain_affine_registration_feasible": fine_dice >= 0.90,
            "held_out_dn_inside_whs_brain": inside_brain,
            "research_dn_molecular_layer_spatial_separation_passed": research_spatial_separation,
            "research_pc_offtarget_region_proxy_available": research_spatial_separation,
            "explicit_purkinje_cell_layer_mask_available": False,
            "explicit_whs_dn_mask_available": False,
            "subject_specific_registration_available": False,
            "formal_registered_dn_pc_masks_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failures": failures,
        "claim_boundary": contract["claim_boundary"],
        "next_required_assets": [
            "A histology-derived Purkinje soma layer or calibrated PC-density map in the WHS coordinate frame.",
            "An explicit WHS dentate/interposed/fastigial segmentation or independently validated cross-atlas transform.",
            "Subject-level paired skull CT and MRI for acoustic registration.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in required},
        "derived_hashes": {
            str(TRANSFORM_OUTPUT.relative_to(ROOT)): digest(TRANSFORM_OUTPUT),
            str(DN_OUTPUT.relative_to(ROOT)): digest(DN_OUTPUT),
            str(MOLECULAR_OUTPUT.relative_to(ROOT)): digest(MOLECULAR_OUTPUT),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    DERIVED_ROOT.mkdir(parents=True, exist_ok=True)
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
