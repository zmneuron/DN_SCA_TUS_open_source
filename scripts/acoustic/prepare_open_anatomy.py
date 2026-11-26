from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import nibabel as nib
import numpy as np


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the open Ratlas-LH MRI-microCT anatomical template.")
    parser.add_argument("--input-dir", type=Path, default=Path("research/open_rodent_anatomy/downloads"))
    parser.add_argument("--output", type=Path, default=Path("research/open_rodent_anatomy/anatomy_manifest.json"))
    args = parser.parse_args()

    paths = {
        "fused_head": args.input_dir / "Ratlas-LH.nii.gz",
        "brain": args.input_dir / "Ratlas-LH_Brain.nii.gz",
        "atlas": args.input_dir / "Ratlas-LH_Atlas.nii.gz",
        "labels": args.input_dir / "Ratlas-LH_delineations.label",
    }
    missing = [str(path) for path in paths.values() if not path.exists()]
    if missing:
        raise SystemExit("Missing Ratlas-LH inputs: " + ", ".join(missing))

    images = {name: nib.load(str(path)) for name, path in paths.items() if path.suffix != ".label"}
    reference = images["fused_head"]
    if any(image.shape != reference.shape for image in images.values()):
        raise SystemExit("Ratlas-LH volumes do not share a common grid")
    if any(not np.allclose(image.affine, reference.affine) for image in images.values()):
        raise SystemExit("Ratlas-LH volumes do not share a common affine")

    atlas_values = np.unique(np.asanyarray(images["atlas"].dataobj))
    label_text = paths["labels"].read_text(encoding="utf-8", errors="replace").lower()
    explicit_dn_label = any(term in label_text for term in ("deep cerebellar", "lateral cerebellar", "dentate nucleus"))
    manifest = {
        "schema_version": 1,
        "dataset": "Ratlas-LH",
        "species": "rat",
        "anatomy_type": "population_template_mri_microct_fusion",
        "status": "research_only_license_resolved_missing_explicit_dn_and_pc_cell_layer_labels",
        "eligible_for_formal_dn_candidate": False,
        "shape": list(reference.shape),
        "spacing_mm": list(map(float, reference.header.get_zooms()[:3])),
        "affine": np.asarray(reference.affine, dtype=float).tolist(),
        "atlas_label_count": int(atlas_values.size),
        "explicit_dn_label_present": explicit_dn_label,
        "license_status": "CC-BY-NC-SA-4.0_verified_from_official_NITRC_project",
        "license_commercial_reuse_allowed": False,
        "license_sharealike_required": True,
        "registration_status": "native_fused_template_no_independent_dn_mask_registration",
        "source": {
            "project": "NITRC Ratlas-LH",
            "article_doi": "10.1007/s12021-021-09518-x",
            "downloaded_on": "2026-07-16",
        },
        "files": {name: {"path": str(path), "sha256": _sha256(path)} for name, path in paths.items()},
        "allowed_uses": ["noncommercial_research_anatomy_audit", "noncommercial_research_kwave_demonstrator"],
        "forbidden_claims": ["formal_3d_dn_pressure_field", "dn_mask_registration_pass", "candidate_acoustic_gate_pass"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
