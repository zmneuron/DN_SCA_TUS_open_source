from __future__ import annotations

import hashlib
import json
from pathlib import Path

import h5py
import numpy as np

from .schema import FieldAudit3D, ResearchField3D


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_research_field_hdf5(field: ResearchField3D, audit: FieldAudit3D, path: Path) -> Path:
    field.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as handle:
        handle.create_dataset("pressure_peak_kpa", data=field.pressure_peak_kpa, compression="gzip")
        if field.phase_rad is not None:
            handle.create_dataset("phase_rad", data=field.phase_rad, compression="gzip")
        masks = handle.create_group("masks")
        for name in ("brain", "skull", "soft_tissue", "air", "dn_proxy", "pc_proxy"):
            source_name = f"{name}_mask" if name not in {"dn_proxy", "pc_proxy"} else f"{name}_mask"
            masks.create_dataset(name, data=getattr(field.anatomy, source_name), compression="gzip")
        handle.attrs["schema_version"] = 1
        handle.attrs["evidence_level"] = field.evidence_level
        handle.attrs["formal_use_allowed"] = False
        handle.attrs["simulation_kind"] = field.simulation_kind
        handle.attrs["carrier_freq_hz"] = field.carrier_freq_hz
        handle.attrs["source_pressure_kpa"] = field.source_pressure_kpa
        handle.attrs["duty_cycle"] = field.duty_cycle
        handle.attrs["coordinate_unit"] = "mm"
        handle.attrs["axis_order"] = "xyz"
        handle.attrs["affine_mm_json"] = json.dumps(field.anatomy.affine_mm.tolist())
        handle.attrs["spacing_mm_json"] = json.dumps(field.anatomy.spacing_mm.tolist())
        handle.attrs["anatomy_metadata_json"] = json.dumps(field.anatomy.metadata, sort_keys=True)
        handle.attrs["simulation_metadata_json"] = json.dumps(field.metadata, sort_keys=True)
        handle.attrs["audit_json"] = json.dumps(
            {
                "passed_research_gates": audit.passed_research_gates,
                "eligible_for_formal_use": audit.eligible_for_formal_use,
                "failures": list(audit.failures),
                "warnings": list(audit.warnings),
                "metrics": audit.metrics,
            },
            sort_keys=True,
        )
    return path


def summarize_hdf5(path: Path) -> dict[str, object]:
    with h5py.File(path, "r") as handle:
        return {
            "shape": list(handle["pressure_peak_kpa"].shape),
            "evidence_level": str(handle.attrs["evidence_level"]),
            "formal_use_allowed": bool(handle.attrs["formal_use_allowed"]),
            "simulation_kind": str(handle.attrs["simulation_kind"]),
            "sha256": sha256_file(path),
        }

