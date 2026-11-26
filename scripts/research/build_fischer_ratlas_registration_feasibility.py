#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy import ndimage, optimize


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v55_fischer_ratlas_registration"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "registration_contract.json"
FISCHER_MASK_PATH = RAW_ROOT / "tpl-Fischer344_desc-brain_mask.nii.gz"
FISCHER_DSEG_PATH = RAW_ROOT / "tpl-Fischer344_atlas-v4_dseg.nii.gz"
TEMPLATEFLOW_DESCRIPTION = METADATA_ROOT / "templateflow_template_description.json"
ZENODO_SNAPSHOT = METADATA_ROOT / "zenodo_3555555_api_snapshot.json"
RATLAS_BRAIN_PATH = ROOT / "research/open_rodent_anatomy/downloads/Ratlas-LH_Brain.nii.gz"
RATLAS_ATLAS_PATH = ROOT / "research/open_rodent_anatomy/downloads/Ratlas-LH_Atlas.nii.gz"
OUTPUT = DERIVED_ROOT / "fischer_ratlas_registration_feasibility_audit.json"
TRANSFORM_OUTPUT = DERIVED_ROOT / "Fischer344_to_RatlasLH_affine_research_only.json"
DN_OUTPUT = DERIVED_ROOT / "Fischer344_dentate_in_RatlasLH_research_only.nii.gz"

EXPECTED_MD5 = {
    FISCHER_MASK_PATH: "651f2d567039373689089e10c281cff4",
    FISCHER_DSEG_PATH: "68cfd25ae853171637eb2413e6e13b34",
}
DN_LABELS = (197, 198)
PC_REGION_LABELS = (4, 5)


def digest(path: Path, algorithm: str = "sha256") -> str:
    result = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def deterministic_nifti_gzip(image: nib.Nifti1Image, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dnsca_v55_nifti_") as temporary_directory:
        uncompressed = Path(temporary_directory) / "asset.nii"
        nib.save(image, uncompressed)
        with uncompressed.open("rb") as source, target.open("wb") as raw_target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_target, mtime=0, compresslevel=9) as compressed:
                shutil.copyfileobj(source, compressed)


def downsample_grid(mask: np.ndarray, affine: np.ndarray, factor: int) -> tuple[np.ndarray, np.ndarray]:
    return mask[::factor, ::factor, ::factor], affine @ np.diag([factor, factor, factor, 1.0])


def mask_moments(mask: np.ndarray, affine: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    indices = np.argwhere(mask)
    points = (affine @ np.column_stack((indices, np.ones(len(indices)))).T).T[:, :3]
    return points.mean(axis=0), points.std(axis=0)


def rotation_matrix(angles: np.ndarray) -> np.ndarray:
    rx, ry, rz = angles
    cx, sx = np.cos(rx), np.sin(rx)
    cy, sy = np.cos(ry), np.sin(ry)
    cz, sz = np.cos(rz), np.sin(rz)
    rotation_x = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    rotation_y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rotation_z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rotation_z @ rotation_y @ rotation_x


def world_transform(parameters: np.ndarray, moving_centroid: np.ndarray, fixed_centroid: np.ndarray) -> np.ndarray:
    linear = rotation_matrix(parameters[3:6]) @ np.diag(parameters[6:9])
    transform = np.eye(4)
    transform[:3, :3] = linear
    transform[:3, 3] = fixed_centroid + parameters[:3] - linear @ moving_centroid
    return transform


def resample_mask(
    moving: np.ndarray,
    moving_affine: np.ndarray,
    fixed_shape: tuple[int, int, int],
    fixed_affine: np.ndarray,
    transform: np.ndarray,
) -> np.ndarray:
    mapping = np.linalg.inv(moving_affine) @ np.linalg.inv(transform) @ fixed_affine
    return ndimage.affine_transform(
        moving.astype(np.uint8),
        mapping[:3, :3],
        offset=mapping[:3, 3],
        output_shape=fixed_shape,
        order=0,
        mode="constant",
        cval=0,
        prefilter=False,
    ).astype(bool)


def dice(left: np.ndarray, right: np.ndarray) -> float:
    denominator = np.count_nonzero(left) + np.count_nonzero(right)
    return float(2 * np.count_nonzero(left & right) / denominator) if denominator else 0.0


def fit_resolution(
    moving: np.ndarray,
    moving_affine: np.ndarray,
    fixed: np.ndarray,
    fixed_affine: np.ndarray,
    initial: np.ndarray | None,
    coarse: bool,
) -> tuple[np.ndarray, np.ndarray, float, int]:
    moving_centroid, moving_std = mask_moments(moving, moving_affine)
    fixed_centroid, fixed_std = mask_moments(fixed, fixed_affine)
    moment_parameters = np.concatenate((np.zeros(6), fixed_std / moving_std))
    start = moment_parameters if initial is None else initial.copy()
    if coarse:
        bounds = [(-2.0, 2.0)] * 3 + [(-0.2, 0.2)] * 3 + [
            (value * 0.75, value * 1.25) for value in moment_parameters[6:9]
        ]
        options = {"maxiter": 40, "xtol": 1e-3, "ftol": 1e-4}
    else:
        bounds = [(start[index] - 0.35, start[index] + 0.35) for index in range(3)]
        bounds += [(start[index] - 0.05, start[index] + 0.05) for index in range(3, 6)]
        bounds += [(start[index] * 0.95, start[index] * 1.05) for index in range(6, 9)]
        options = {"maxiter": 25, "xtol": 2e-4, "ftol": 2e-5}

    def objective(parameters: np.ndarray) -> float:
        transform = world_transform(parameters, moving_centroid, fixed_centroid)
        return 1.0 - dice(resample_mask(moving, moving_affine, fixed.shape, fixed_affine, transform), fixed)

    result = optimize.minimize(objective, start, method="Powell", bounds=bounds, options=options)
    transform = world_transform(result.x, moving_centroid, fixed_centroid)
    return result.x, transform, 1.0 - float(result.fun), int(result.nfev)


def dn_variant_metrics(
    transform: np.ndarray,
    dseg: np.ndarray,
    moving_affine: np.ndarray,
    fixed_brain: np.ndarray,
    fixed_pc_region: np.ndarray,
    fixed_affine: np.ndarray,
) -> dict[str, Any]:
    inverse_fixed = np.linalg.inv(fixed_affine)
    metrics: dict[str, Any] = {}
    for label in DN_LABELS:
        indices = np.argwhere(dseg == label)
        moving_world = (moving_affine @ np.column_stack((indices, np.ones(len(indices)))).T).T
        fixed_world = (transform @ moving_world.T).T[:, :3]
        fixed_indices = np.rint((inverse_fixed @ np.column_stack((fixed_world, np.ones(len(fixed_world)))).T).T[:, :3]).astype(int)
        valid = np.all((fixed_indices >= 0) & (fixed_indices < np.asarray(fixed_brain.shape)), axis=1)
        valid_indices = fixed_indices[valid]
        inside_brain = fixed_brain[tuple(valid_indices.T)] if len(valid_indices) else np.asarray([], dtype=bool)
        inside_pc = fixed_pc_region[tuple(valid_indices.T)] if len(valid_indices) else np.asarray([], dtype=bool)
        metrics[str(label)] = {
            "source_voxel_count": int(len(indices)),
            "in_bounds_fraction": float(np.mean(valid)),
            "inside_ratlas_brain_fraction": float(np.mean(inside_brain)) if len(inside_brain) else 0.0,
            "ratlas_pc_region_overlap_fraction": float(np.mean(inside_pc)) if len(inside_pc) else 0.0,
            "transformed_centroid_mm": fixed_world.mean(axis=0).tolist(),
        }
    return metrics


def build_audit() -> dict[str, Any]:
    required = (
        CONTRACT_PATH, FISCHER_MASK_PATH, FISCHER_DSEG_PATH, TEMPLATEFLOW_DESCRIPTION,
        ZENODO_SNAPSHOT, RATLAS_BRAIN_PATH, RATLAS_ATLAS_PATH,
    )
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_after_exploratory_code_debug_before_v55_formal_audit_generation":
        raise ValueError("v55 registration contract is not frozen")
    failures: list[str] = []
    for path, expected_md5 in EXPECTED_MD5.items():
        if digest(path, "md5") != expected_md5:
            failures.append(f"templateflow_md5_mismatch:{path.name}")

    templateflow = json.loads(TEMPLATEFLOW_DESCRIPTION.read_text(encoding="utf-8"))
    zenodo = json.loads(ZENODO_SNAPSHOT.read_text(encoding="utf-8"))
    templateflow_license = str(templateflow.get("License"))
    zenodo_license = str(zenodo.get("metadata", {}).get("license", {}).get("id"))
    license_conflict = templateflow_license.lower() != zenodo_license.lower()

    moving_image = nib.load(FISCHER_MASK_PATH)
    moving_mask = np.asanyarray(moving_image.dataobj).astype(bool)
    dseg_image = nib.load(FISCHER_DSEG_PATH)
    dseg = np.rint(np.asanyarray(dseg_image.dataobj)).astype(np.int16)
    fixed_image = nib.load(RATLAS_BRAIN_PATH)
    fixed_brain = np.asanyarray(fixed_image.dataobj) > 0
    fixed_atlas_image = nib.load(RATLAS_ATLAS_PATH)
    fixed_atlas = np.asanyarray(fixed_atlas_image.dataobj)
    fixed_atlas_support = fixed_atlas > 0
    fixed_pc_region = np.isin(fixed_atlas, PC_REGION_LABELS)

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

    moving_atlas_support, moving_atlas_affine = downsample_grid(dseg > 0, dseg_image.affine, 5)
    fixed_atlas_coarse, fixed_atlas_affine = downsample_grid(fixed_atlas_support, fixed_atlas_image.affine, 4)
    atlas_support_dice = dice(
        resample_mask(
            moving_atlas_support,
            moving_atlas_affine,
            fixed_atlas_coarse.shape,
            fixed_atlas_affine,
            fine_transform,
        ),
        fixed_atlas_coarse,
    )

    variants = {
        "moment_only": dn_variant_metrics(moment_transform, dseg, dseg_image.affine, fixed_brain, fixed_pc_region, fixed_image.affine),
        "coarse_brain_fit": dn_variant_metrics(coarse_transform, dseg, dseg_image.affine, fixed_brain, fixed_pc_region, fixed_image.affine),
        "fine_brain_fit": dn_variant_metrics(fine_transform, dseg, dseg_image.affine, fixed_brain, fixed_pc_region, fixed_image.affine),
    }
    uncertainty: dict[str, Any] = {}
    for label in DN_LABELS:
        centroids = np.asarray([variant[str(label)]["transformed_centroid_mm"] for variant in variants.values()])
        pairwise = [float(np.linalg.norm(left - right)) for index, left in enumerate(centroids) for right in centroids[index + 1 :]]
        overlaps = [variant[str(label)]["ratlas_pc_region_overlap_fraction"] for variant in variants.values()]
        uncertainty[str(label)] = {
            "maximum_centroid_spread_mm": max(pairwise),
            "pc_region_overlap_fraction_range": [min(overlaps), max(overlaps)],
        }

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

    transform_payload = {
        "schema_version": 1,
        "status": "research_only_affine_mask_registration_not_formal",
        "moving_space": "TemplateFlow_Fischer344",
        "fixed_space": "Ratlas-LH",
        "world_transform_fischer_to_ratlas": fine_transform.tolist(),
        "parameters": fine_parameters.tolist(),
        "brain_mask_dice": fine_dice,
        "atlas_support_dice": atlas_support_dice,
        "source_sha256": {
            str(FISCHER_MASK_PATH.relative_to(ROOT)): digest(FISCHER_MASK_PATH),
            str(FISCHER_DSEG_PATH.relative_to(ROOT)): digest(FISCHER_DSEG_PATH),
            str(RATLAS_BRAIN_PATH.relative_to(ROOT)): digest(RATLAS_BRAIN_PATH),
        },
    }
    TRANSFORM_OUTPUT.write_text(json.dumps(transform_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    thresholds = contract["protocol"]
    registration_feasible = fine_dice >= thresholds["brain_dice_feasibility_minimum"] and atlas_support_dice >= thresholds["atlas_support_dice_feasibility_minimum"]
    held_out_final = variants["fine_brain_fit"]
    inside_brain_pass = all(
        held_out_final[str(label)]["inside_ratlas_brain_fraction"] >= thresholds["dn_inside_brain_fraction_minimum"]
        for label in DN_LABELS
    )
    spatial_identifiability = all(
        held_out_final[str(label)]["ratlas_pc_region_overlap_fraction"] <= thresholds["dn_pc_region_overlap_maximum_for_spatial_identifiability"]
        for label in DN_LABELS
    )
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": "fischer_to_ratlas_mask_affine_feasible_but_dn_pc_spatial_identifiability_failed",
        "contract": contract,
        "license_audit": {
            "templateflow_license": templateflow_license,
            "zenodo_license": zenodo_license,
            "license_metadata_conflict": license_conflict,
            "formal_reuse_terms_unambiguous": False,
        },
        "registration": {
            "coarse_brain_mask_dice": coarse_dice,
            "fine_brain_mask_dice": fine_dice,
            "atlas_support_dice": atlas_support_dice,
            "coarse_optimizer_evaluations": coarse_evaluations,
            "fine_optimizer_evaluations": fine_evaluations,
            "fine_world_transform": fine_transform.tolist(),
            "fine_parameters": fine_parameters.tolist(),
            "transform_path": str(TRANSFORM_OUTPUT.relative_to(ROOT)),
        },
        "held_out_dn_transfer": {
            "variants": variants,
            "uncertainty": uncertainty,
            "transferred_dn_path": str(DN_OUTPUT.relative_to(ROOT)),
            "transferred_dn_sha256": digest(DN_OUTPUT),
        },
        "gates": {
            "brain_mask_affine_registration_feasible": registration_feasible,
            "held_out_dn_inside_ratlas_brain": inside_brain_pass,
            "dn_pc_region_spatial_identifiability_passed": spatial_identifiability,
            "research_transferred_dn_prior_available": registration_feasible and inside_brain_pass,
            "license_reuse_terms_unambiguous": False,
            "independent_landmark_validation_available": False,
            "subject_specific_registration_available": False,
            "formal_fischer_to_ratlas_transform_available": False,
            "formal_registered_dn_pc_masks_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failures": failures + ([] if spatial_identifiability else ["transferred_dn_overlaps_broad_ratlas_pc_region_proxy"]),
        "interpretation": [
            "Whole-brain affine alignment is technically feasible without using DN or PC labels during fitting.",
            "The held-out transferred DN labels fall almost entirely inside Ratlas labels 4/5, so those labels cannot identify PC exposure separately from DN exposure in the deep cerebellar region.",
            "No transform tuning based on DN-PC overlap is permitted; the failed spatial-identifiability result is retained.",
        ],
        "next_required_assets": [
            "A histology- or MRI-derived Purkinje-cell-layer mask that excludes the deep cerebellar nuclei.",
            "Independent anatomical landmarks or subject-level paired data for transform error measurement.",
            "A released nonlinear Fischer-to-Ratlas or Fischer-to-WHS-to-Ratlas transform chain with provenance.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in required},
        "derived_hashes": {
            str(TRANSFORM_OUTPUT.relative_to(ROOT)): digest(TRANSFORM_OUTPUT),
            str(DN_OUTPUT.relative_to(ROOT)): digest(DN_OUTPUT),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
