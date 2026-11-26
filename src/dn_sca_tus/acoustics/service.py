from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import h5py
import numpy as np
import yaml

from .audit import DN_CELL_TYPES, PC_CELL_TYPE, audit_acoustic_exposure
from .io import load_acoustic_field, sha256_file, write_acoustic_field_hdf5
from .phantom import build_parameterized_phantom_field
from .sampling import sample_acoustic_field
from .schema import AcousticField


class AcousticBuildBlockedError(RuntimeError):
    """Raised when required real-imaging or solver evidence is unavailable."""


def _load_config(value: Path | str | Mapping[str, Any]) -> tuple[dict[str, Any], Path | None]:
    if isinstance(value, Mapping):
        return dict(value), None
    path = Path(value)
    text = path.read_text(encoding="utf-8")
    payload = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    if not isinstance(payload, dict):
        raise ValueError(f"Configuration must be a mapping: {path}")
    return payload, path


def build_acoustic_field(
    anatomy_config: Path | str | Mapping[str, Any],
    transducer_config: Path | str | Mapping[str, Any],
    output: Path | str,
) -> dict[str, Any]:
    """Build or package one acoustic field while enforcing evidence boundaries.

    `build_mode=parameterized_phantom` is an engineering-only route. A real field
    requires verified anatomy/transducer configs plus a k-Wave solver NPZ containing
    `pressure_peak_pa` and optional `phase_rad`.
    """
    anatomy, anatomy_path = _load_config(anatomy_config)
    transducer, transducer_path = _load_config(transducer_config)
    output_path = Path(output)
    build_mode = str(anatomy.get("build_mode", "real_imaging_kwave"))
    if build_mode == "parameterized_phantom":
        phantom = anatomy.get("phantom")
        if not isinstance(phantom, dict):
            raise ValueError("parameterized_phantom mode requires anatomy_config.phantom")
        field = build_parameterized_phantom_field(**phantom)
        write_acoustic_field_hdf5(field, output_path)
        return {
            "status": "blocked_analytic_proxy",
            "eligible_for_dn_tus_candidate": False,
            "output": str(output_path),
            "sha256": sha256_file(output_path),
            "evidence_level": field.evidence_level,
        }
    if anatomy.get("status") != "real_imaging_verified":
        raise AcousticBuildBlockedError("anatomy_config status must be real_imaging_verified")
    if transducer.get("status") != "experimental_protocol_verified":
        raise AcousticBuildBlockedError("transducer_config status must be experimental_protocol_verified")
    solver_output = Path(str(transducer.get("solver_output_npz", "")))
    if not solver_output.is_file():
        raise AcousticBuildBlockedError("verified k-Wave solver_output_npz is required")
    required_anatomy = ("coordinate_system", "coordinate_unit", "origin_xyz", "spacing_xyz", "scaffold_to_field_affine")
    required_transducer = ("carrier_freq_hz", "kwave_commit", "temperature_rise_c", "mechanical_index", "isppa_w_cm2", "ispta_w_cm2", "reference_max_isppa_w_cm2", "reference_max_ispta_w_cm2")
    missing = [key for key in required_anatomy if anatomy.get(key) is None]
    missing += [key for key in required_transducer if transducer.get(key) is None]
    if missing:
        raise AcousticBuildBlockedError("verified build metadata missing: " + ", ".join(missing))
    with np.load(solver_output, allow_pickle=False) as archive:
        if "pressure_peak_pa" not in archive:
            raise ValueError("k-Wave solver output missing pressure_peak_pa")
        pressure = np.asarray(archive["pressure_peak_pa"], dtype=float) / 1000.0
        phase = np.asarray(archive["phase_rad"], dtype=float) if "phase_rad" in archive else None
    field = AcousticField(
        pressure_peak_kpa=pressure,
        phase_rad=phase,
        origin_xyz=np.asarray(anatomy["origin_xyz"], dtype=float),
        spacing_xyz=np.asarray(anatomy["spacing_xyz"], dtype=float),
        coordinate_unit=str(anatomy["coordinate_unit"]),
        coordinate_system=str(anatomy["coordinate_system"]),
        axis_order=str(anatomy.get("axis_order", "xyz")),
        carrier_freq_hz=float(transducer["carrier_freq_hz"]),
        scaffold_to_field_affine=np.asarray(anatomy["scaffold_to_field_affine"], dtype=float),
        evidence_level="real_imaging_kwave",
        metadata={
            **{key: transducer[key] for key in required_transducer if key != "carrier_freq_hz"},
            "anatomy_config_sha256": sha256_file(anatomy_path) if anatomy_path else None,
            "transducer_config_sha256": sha256_file(transducer_path) if transducer_path else None,
            "solver_output_sha256": sha256_file(solver_output),
        },
    )
    write_acoustic_field_hdf5(field, output_path)
    return {
        "status": "built_real_imaging_kwave",
        "eligible_for_dn_tus_candidate": False,
        "output": str(output_path),
        "sha256": sha256_file(output_path),
        "evidence_level": field.evidence_level,
    }


def _placement_positions(scaffold: Path, cell_type: str) -> np.ndarray:
    rows: list[np.ndarray] = []
    with h5py.File(scaffold, "r") as handle:
        if "placement" not in handle or cell_type not in handle["placement"]:
            raise ValueError(f"Scaffold missing placement/{cell_type}")
        group = handle["placement"][cell_type]
        for chunk_name in sorted(group, key=lambda value: (not str(value).isdigit(), int(value) if str(value).isdigit() else str(value))):
            chunk = group[chunk_name]
            if "position" not in chunk:
                raise ValueError(f"Scaffold placement/{cell_type}/{chunk_name} missing position")
            rows.append(np.asarray(chunk["position"][...], dtype=float))
    if not rows:
        raise ValueError(f"Scaffold has no positions for {cell_type}")
    return np.concatenate(rows)


def validate_acoustic_field_asset(
    field: Path | str | AcousticField,
    scaffold: Path | str,
) -> dict[str, Any]:
    """Validate schema, field/scaffold overlap, PC off-target exposure, and safety gates."""
    acoustic_field = load_acoustic_field(Path(field)) if not isinstance(field, AcousticField) else field
    report = acoustic_field.validate()
    report.require_valid()
    scaffold_path = Path(scaffold)
    samples = {
        cell_type: sample_acoustic_field(
            acoustic_field,
            _placement_positions(scaffold_path, cell_type),
            position_unit=str(acoustic_field.metadata.get("scaffold_coordinate_unit", "um")),
        )
        for cell_type in (*DN_CELL_TYPES, PC_CELL_TYPE)
    }
    ranges = acoustic_field.metadata.get("response_pressure_ranges_kpa")
    normalized_ranges = None
    if isinstance(ranges, dict):
        normalized_ranges = {key: tuple(value) for key, value in ranges.items()}
    audit = audit_acoustic_exposure(acoustic_field, samples, normalized_ranges)
    return {
        "asset_valid": True,
        "candidate_gate_passed": bool(audit["passed"]),
        "field_sha256": acoustic_field.source_sha256,
        "field_validation": {"warnings": list(report.warnings), "summary": report.summary},
        "population_samples": {cell_type: value.summary() for cell_type, value in samples.items()},
        "audit": audit,
    }
