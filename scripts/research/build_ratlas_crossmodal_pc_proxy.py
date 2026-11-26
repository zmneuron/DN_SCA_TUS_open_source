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
from xml.etree import ElementTree

import nibabel as nib
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v54_ratlas_crossmodal_pc_proxy"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "ratlas_crossmodal_contract.json"
ARTICLE_XML = METADATA_ROOT / "PMC8370892_fulltext.xml"
NITRC_SNAPSHOT = METADATA_ROOT / "nitrc_ratlas_lham_project_snapshot.html"
ANATOMY_ROOT = ROOT / "research/open_rodent_anatomy/downloads"
HEAD_PATH = ANATOMY_ROOT / "Ratlas-LH.nii.gz"
BRAIN_PATH = ANATOMY_ROOT / "Ratlas-LH_Brain.nii.gz"
ATLAS_PATH = ANATOMY_ROOT / "Ratlas-LH_Atlas.nii.gz"
LABEL_PATH = ANATOMY_ROOT / "Ratlas-LH_delineations.label"
OUTPUT = DERIVED_ROOT / "ratlas_crossmodal_pc_proxy_audit.json"
PC_PROXY_OUTPUT = DERIVED_ROOT / "Ratlas-LH_cerebellar_cortical_layers_pc_offtarget_proxy.nii.gz"

EXPECTED_SHA256 = {
    HEAD_PATH: "43856d6ae6e479da64f9ab6f788156d41e371d4bfa52e0adf7daac5e600ed871",
    BRAIN_PATH: "4a1b9614800ba00588970d42a0118028cbdb6f0d0ef316b6e5db7338e04bd4cf",
    ATLAS_PATH: "e45cfdf7fd8b7a57d47930c6a3e55860b79f76c9f506d2c6d18a42217205f8f6",
    LABEL_PATH: "566395d9e7655ec9a8dbccc009b18bc0f94f3382f2ffdcb04c09cc256e88f6ed",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deterministic_nifti_gzip(image: nib.Nifti1Image, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dnsca_v54_nifti_") as temporary_directory:
        uncompressed = Path(temporary_directory) / "asset.nii"
        nib.save(image, uncompressed)
        with uncompressed.open("rb") as source, target.open("wb") as raw_target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_target, mtime=0, compresslevel=9) as compressed:
                shutil.copyfileobj(source, compressed)


def article_text() -> str:
    root = ElementTree.parse(ARTICLE_XML).getroot()
    return "\n".join("".join(paragraph.itertext()) for paragraph in root.findall(".//p"))


def build_audit() -> dict[str, Any]:
    required = (CONTRACT_PATH, ARTICLE_XML, NITRC_SNAPSHOT, *EXPECTED_SHA256)
    for path in required:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_ratlas_crossmodal_and_pc_proxy_audit":
        raise ValueError("v54 contract must be frozen before audit")
    failures: list[str] = []
    file_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in EXPECTED_SHA256}
    for path, expected in EXPECTED_SHA256.items():
        if sha256(path) != expected:
            failures.append(f"ratlas_source_sha256_mismatch:{path.name}")

    nitrc_html = NITRC_SNAPSHOT.read_text(encoding="utf-8", errors="replace")
    license_verified = (
        "Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International" in nitrc_html
        and "https://creativecommons.org/licenses/by-nc-sa/4.0/" in nitrc_html
    )
    if not license_verified:
        failures.append("ratlas_file_license_not_verified")

    text = article_text()
    method_checks = {
        "seven_mri_rats_declared": "MRI image data from the brains of seven young adult male Lister hooded rats" in text,
        "five_skulls_in_template_declared": "Five out of seven skull images were used in the construction of the skull template" in text,
        "brain_and_skull_templates_aligned_declared": "Finally, the MRI brain and micro-CT skull templates were aligned" in text,
        "no_hu_calibration_phantom_declared": "No calibration phantoms for Hounsfield-unit calibration were used" in text,
    }
    if not all(method_checks.values()):
        failures.append("ratlas_article_method_contract_mismatch")

    images = {name: nib.load(path) for name, path in (("head", HEAD_PATH), ("brain", BRAIN_PATH), ("atlas", ATLAS_PATH))}
    reference = images["head"]
    common_grid = all(image.shape == reference.shape and np.allclose(image.affine, reference.affine) for image in images.values())
    if not common_grid:
        failures.append("ratlas_common_grid_required")
    head = np.asanyarray(images["head"].dataobj, dtype=np.float32)
    brain = np.asanyarray(images["brain"].dataobj, dtype=np.float32)
    atlas = np.asanyarray(images["atlas"].dataobj)
    residual = head - brain
    if np.any(residual < 0) or not np.any(residual > 0):
        failures.append("ratlas_skull_residual_invalid")
    positive_residual = residual[residual > 0]
    residual_metrics = {
        "nonzero_voxels": int(len(positive_residual)),
        "minimum_positive": float(np.min(positive_residual)),
        "p05": float(np.percentile(positive_residual, 5)),
        "p50": float(np.percentile(positive_residual, 50)),
        "p95": float(np.percentile(positive_residual, 95)),
        "maximum": float(np.max(positive_residual)),
        "hounsfield_calibrated": False,
        "density_sound_speed_attenuation_mapping_available": False,
    }

    labels_text = LABEL_PATH.read_text(encoding="utf-8", errors="replace").lower()
    label_checks = {
        "label_4_molecular_layer": '"molecular layer of the cerebellum"' in labels_text,
        "label_5_granule_layer": '"granule cell level of the cerebellum"' in labels_text,
        "explicit_purkinje_cell_layer": '"purkinje' in labels_text,
        "explicit_dentate_nucleus": '"dentate nucleus"' in labels_text,
        "explicit_interposed_nucleus": '"interposed nucleus"' in labels_text,
        "explicit_fastigial_nucleus": '"fastigial nucleus"' in labels_text,
    }
    if not label_checks["label_4_molecular_layer"] or not label_checks["label_5_granule_layer"]:
        failures.append("ratlas_cerebellar_layer_labels_missing")
    pc_proxy = np.isin(atlas, [4, 5]).astype(np.uint8)
    if not np.any(pc_proxy):
        failures.append("ratlas_pc_region_proxy_empty")
    deterministic_nifti_gzip(nib.Nifti1Image(pc_proxy, reference.affine, reference.header), PC_PROXY_OUTPUT)
    voxel_volume_mm3 = float(np.prod(reference.header.get_zooms()[:3]))
    layer_metrics: dict[str, Any] = {}
    for label, name in ((4, "molecular_layer"), (5, "granule_cell_level")):
        indices = np.argwhere(atlas == label)
        centroid = (reference.affine @ np.append(indices.mean(axis=0), 1.0))[:3]
        layer_metrics[name] = {
            "label": label,
            "voxel_count": int(len(indices)),
            "volume_mm3": float(len(indices) * voxel_volume_mm3),
            "centroid_mm": centroid.tolist(),
        }

    research_geometry_ready = not failures and common_grid and license_verified
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": "licensed_ratlas_mri_microct_geometry_and_cerebellar_pc_region_proxy_verified_without_hu_or_dn_registration",
        "claim_boundary": contract["claim_boundary"],
        "license": {
            "id": "CC-BY-NC-SA-4.0",
            "verified_from_official_nitrc_project": license_verified,
            "commercial_reuse_allowed": False,
            "sharealike_required": True,
        },
        "article_method_checks": method_checks,
        "common_grid": {
            "passed": common_grid,
            "shape": list(reference.shape),
            "voxel_size_mm": [float(value) for value in reference.header.get_zooms()[:3]],
            "affine_mm": np.asarray(reference.affine, dtype=float).tolist(),
        },
        "microct_residual": residual_metrics,
        "atlas_resolution": label_checks,
        "pc_region_proxy": {
            "path": str(PC_PROXY_OUTPUT.relative_to(ROOT)),
            "sha256": sha256(PC_PROXY_OUTPUT),
            "label_ids": [4, 5],
            "voxel_count": int(np.count_nonzero(pc_proxy)),
            "volume_mm3": float(np.count_nonzero(pc_proxy) * voxel_volume_mm3),
            "layer_metrics": layer_metrics,
            "evidence_class": "cerebellar_cortical_region_proxy_not_purkinje_cell_layer",
        },
        "gates": {
            "ratlas_file_license_resolved": license_verified,
            "research_crossmodal_mri_microct_geometry_available": research_geometry_ready,
            "research_pc_offtarget_region_proxy_available": research_geometry_ready and bool(np.any(pc_proxy)),
            "subject_level_paired_ct_mri_files_available": False,
            "hounsfield_calibrated_ct_available": False,
            "acoustic_material_mapping_available": False,
            "explicit_purkinje_cell_layer_mask_available": False,
            "explicit_ratlas_dn_mask_available": False,
            "validated_fischer_to_ratlas_transform_available": False,
            "formal_registered_dn_pc_masks_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failures": failures,
        "next_required_assets": [
            "Subject-level paired CT and MRI volumes or a released subject-level transform chain.",
            "HU calibration phantom data or independently validated density, sound-speed and attenuation calibration.",
            "A Purkinje-cell-layer mask, or preregistered justification for using the broader molecular/granule-layer off-target region.",
            "A validated Fischer-344-to-Ratlas-LH transformation carrying the dentate masks into the fused skull coordinate frame.",
        ],
        "source_hashes": {
            **file_hashes,
            str(CONTRACT_PATH.relative_to(ROOT)): sha256(CONTRACT_PATH),
            str(ARTICLE_XML.relative_to(ROOT)): sha256(ARTICLE_XML),
            str(NITRC_SNAPSHOT.relative_to(ROOT)): sha256(NITRC_SNAPSHOT),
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
