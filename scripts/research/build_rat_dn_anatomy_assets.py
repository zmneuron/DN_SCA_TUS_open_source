#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import tempfile
import zlib
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v53_rat_dn_anatomy_assets"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
FISCHER_LABELS = RAW_ROOT / "Fischer344_template_labels.nii.gz"
FISCHER_HIERARCHY = RAW_ROOT / "Fischer344_Label_Hierarchy.xlsx"
SIGMA_SKULL = RAW_ROOT / "SIGMA_ExVivo_Anatomical_Brain_skull.nii.gz"
WHS_LABELS = RAW_ROOT / "WHS_SD_rat_atlas_v4.01.label"
SOURCE_RECORDS = METADATA_ROOT / "source_records.json"
MEMBER_MANIFEST = METADATA_ROOT / "selected_zip_members.json"
SEARCH_INVENTORY = METADATA_ROOT / "search_inventory.json"
FISCHER_API = METADATA_ROOT / "zenodo_3900544_api_snapshot.json"
SIGMA_API = METADATA_ROOT / "zenodo_10635831_api_snapshot.json"
SKULL_API = METADATA_ROOT / "zenodo_1164088_api_snapshot.json"
NITRC_LICENSE = METADATA_ROOT / "nitrc_whs_v4_01_license_agreement.html"
OUTPUT = DERIVED_ROOT / "rat_dn_anatomy_asset_audit.json"
DCN_LABELS_OUTPUT = DERIVED_ROOT / "Fischer344_deep_cerebellar_nuclei_labels.nii.gz"
DN_MASK_OUTPUT = DERIVED_ROOT / "Fischer344_dentate_nucleus_bilateral_mask.nii.gz"

EXPECTED_STRUCTURES = {
    "Fastigial Nucleus": (193, 194),
    "Interposed Nucleus": (195, 196),
    "Dentate Nucleus": (197, 198),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def deterministic_nifti_gzip(image: nib.Nifti1Image, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dnsca_v53_nifti_") as temporary_directory:
        uncompressed = Path(temporary_directory) / "asset.nii"
        nib.save(image, uncompressed)
        with uncompressed.open("rb") as source, target.open("wb") as raw_target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_target, mtime=0, compresslevel=9) as compressed:
                shutil.copyfileobj(source, compressed)


def hierarchy_records() -> dict[str, tuple[int, int]]:
    workbook = load_workbook(FISCHER_HIERARCHY, data_only=True, read_only=True)
    worksheet = workbook["labels"]
    records: dict[str, tuple[int, int]] = {}
    for row in worksheet.iter_rows(min_row=2, values_only=True):
        if row[3] in EXPECTED_STRUCTURES:
            records[str(row[3])] = (int(row[0]), int(row[1]))
    return records


def build_audit() -> dict[str, Any]:
    required_paths = (
        FISCHER_LABELS, FISCHER_HIERARCHY, SIGMA_SKULL, WHS_LABELS,
        SOURCE_RECORDS, MEMBER_MANIFEST, SEARCH_INVENTORY,
        FISCHER_API, SIGMA_API, SKULL_API, NITRC_LICENSE,
    )
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    source_records = load_json(SOURCE_RECORDS)
    member_manifest = load_json(MEMBER_MANIFEST)
    fischer_api = load_json(FISCHER_API)
    sigma_api = load_json(SIGMA_API)
    skull_api = load_json(SKULL_API)
    failures: list[str] = []

    source_license_checks = {
        "fischer_zenodo_cc_by_4_0": fischer_api.get("metadata", {}).get("license", {}).get("id") == "cc-by-4.0",
        "sigma_zenodo_cc_by_4_0": sigma_api.get("metadata", {}).get("license", {}).get("id") == "cc-by-4.0",
        "raw_skull_zenodo_cc_by_4_0": skull_api.get("metadata", {}).get("license", {}).get("id") == "cc-by-4.0",
        "whs_nitrc_cc_by_4_0_text_present": "CC BY 4.0" in NITRC_LICENSE.read_text(encoding="utf-8", errors="replace"),
    }
    if not all(source_license_checks.values()):
        failures.append("source_license_verification_failed")

    local_hashes = {str(path.relative_to(PACK_ROOT)): sha256(path) for path in required_paths}
    for member in member_manifest["members"]:
        local_path = PACK_ROOT / member["local_path"]
        if sha256(local_path) != member.get("local_sha256"):
            failures.append(f"selected_member_sha256_mismatch:{member['local_path']}")
        raw_bytes = gzip.decompress(local_path.read_bytes()) if member.get("local_transform", "").startswith("deterministic gzip") else local_path.read_bytes()
        if member.get("source_uncompressed_sha256") and hashlib.sha256(raw_bytes).hexdigest() != member["source_uncompressed_sha256"]:
            failures.append(f"selected_member_source_sha256_mismatch:{member['local_path']}")
        if member.get("zip_crc32_decimal") is not None and zlib.crc32(raw_bytes) & 0xFFFFFFFF != member["zip_crc32_decimal"]:
            failures.append(f"selected_member_crc32_mismatch:{member['local_path']}")
        if member.get("uncompressed_size") is not None and len(raw_bytes) != member["uncompressed_size"]:
            failures.append(f"selected_member_size_mismatch:{member['local_path']}")

    hierarchy = hierarchy_records()
    if hierarchy != EXPECTED_STRUCTURES:
        failures.append("fischer_deep_cerebellar_hierarchy_mismatch")
    image = nib.load(FISCHER_LABELS)
    labels = np.rint(np.asanyarray(image.dataobj)).astype(np.int16)
    if not np.allclose(np.asanyarray(image.dataobj), labels):
        failures.append("fischer_label_volume_not_integer_valued")
    voxel_volume_mm3 = float(np.prod(image.header.get_zooms()[:3]))
    structure_metrics: dict[str, Any] = {}
    for structure, (left_label, right_label) in EXPECTED_STRUCTURES.items():
        side_metrics: dict[str, Any] = {}
        for side, label in (("left", left_label), ("right", right_label)):
            indices = np.argwhere(labels == label)
            if not len(indices):
                failures.append(f"fischer_label_missing:{label}")
                continue
            centroid = (image.affine @ np.append(indices.mean(axis=0), 1.0))[:3]
            side_metrics[side] = {
                "label": label,
                "voxel_count": int(len(indices)),
                "volume_mm3": float(len(indices) * voxel_volume_mm3),
                "centroid_mm": centroid.tolist(),
            }
        if set(side_metrics) == {"left", "right"} and not side_metrics["left"]["centroid_mm"][0] < side_metrics["right"]["centroid_mm"][0]:
            failures.append(f"fischer_laterality_invalid:{structure}")
        structure_metrics[structure] = side_metrics

    dcn_labels = np.where(np.isin(labels, [193, 194, 195, 196, 197, 198]), labels, 0).astype(np.uint16)
    dn_mask = np.isin(labels, [197, 198]).astype(np.uint8)
    deterministic_nifti_gzip(nib.Nifti1Image(dcn_labels, image.affine, image.header), DCN_LABELS_OUTPUT)
    deterministic_nifti_gzip(nib.Nifti1Image(dn_mask, image.affine, image.header), DN_MASK_OUTPUT)

    skull_image = nib.load(SIGMA_SKULL)
    skull_values = np.asanyarray(skull_image.dataobj, dtype=float)
    skull_metrics = {
        "shape": list(skull_image.shape),
        "voxel_size_mm": [float(value) for value in skull_image.header.get_zooms()[:3]],
        "minimum": float(np.min(skull_values)),
        "maximum": float(np.max(skull_values)),
        "nonzero_voxels": int(np.count_nonzero(skull_values)),
        "unique_value_count": int(len(np.unique(skull_values))),
        "asset_class": "probabilistic_mri_derived_skull_prior",
        "ct_hounsfield_units_available": False,
        "density_sound_speed_attenuation_mapping_available": False,
    }
    whs_text = WHS_LABELS.read_text(encoding="utf-8", errors="replace")
    whs_resolution = {
        "cerebellum_unspecified_present": '"Cerebellum, unspecified"' in whs_text,
        "dentate_nucleus_present": '"Dentate Nucleus"' in whs_text,
        "interposed_nucleus_present": '"Interposed Nucleus"' in whs_text,
        "fastigial_nucleus_present": '"Fastigial Nucleus"' in whs_text,
    }
    if not whs_resolution["cerebellum_unspecified_present"] or any(
        whs_resolution[key] for key in ("dentate_nucleus_present", "interposed_nucleus_present", "fastigial_nucleus_present")
    ):
        failures.append("whs_v4_01_resolution_audit_unexpected")

    derived_hashes = {
        str(DCN_LABELS_OUTPUT.relative_to(PACK_ROOT)): sha256(DCN_LABELS_OUTPUT),
        str(DN_MASK_OUTPUT.relative_to(PACK_ROOT)): sha256(DN_MASK_OUTPUT),
    }
    anatomy_prior_ready = not failures and set(hierarchy) == set(EXPECTED_STRUCTURES)
    return {
        "schema_version": 1,
        "generated_on": "2026-08-02",
        "status": "open_fischer344_deep_cerebellar_nuclei_prior_verified_without_subject_specific_acoustic_registration",
        "claim_boundary": source_records["claim_boundary"],
        "source_license_checks": source_license_checks,
        "selected_member_integrity_failures": [failure for failure in failures if "member" in failure],
        "fischer344_atlas": {
            "shape": list(image.shape),
            "voxel_size_mm": [float(value) for value in image.header.get_zooms()[:3]],
            "hierarchy": {key: list(value) for key, value in hierarchy.items()},
            "structure_metrics": structure_metrics,
            "derived_dcn_labels_path": str(DCN_LABELS_OUTPUT.relative_to(ROOT)),
            "derived_dn_mask_path": str(DN_MASK_OUTPUT.relative_to(ROOT)),
        },
        "sigma_skull_prior": skull_metrics,
        "whs_v4_01_resolution": whs_resolution,
        "gates": {
            "source_licenses_verified": all(source_license_checks.values()),
            "selected_member_hash_crc_and_size_verified": not any("member" in failure for failure in failures),
            "bilateral_fastigial_interposed_and_dentate_labels_verified": anatomy_prior_ready,
            "research_dn_atlas_prior_available": anatomy_prior_ready,
            "subject_specific_ct_mri_registration_available": False,
            "purkinje_cell_layer_mask_available": False,
            "ct_hu_skull_material_map_available": False,
            "fischer_dn_and_sigma_skull_same_coordinate_frame": False,
            "formal_registered_dn_pc_masks_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "failures": failures,
        "next_required_assets": [
            "Subject-specific rat CT and MRI from the same animal or a validated cross-modal registration chain.",
            "A Purkinje-cell-layer or cerebellar-cortex off-target mask registered into the same coordinate frame.",
            "CT intensity calibration and density, sound-speed and attenuation mappings suitable for acoustic simulation.",
            "Registration uncertainty and shifted-field sensitivity audits linked to the final transducer protocol.",
        ],
        "source_hashes": local_hashes,
        "derived_hashes": derived_hashes,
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
