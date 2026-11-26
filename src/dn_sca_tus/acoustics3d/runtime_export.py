from __future__ import annotations

import json
from pathlib import Path

import h5py
import numpy as np

from ..acoustics.io import sha256_file, write_acoustic_field_hdf5
from ..acoustics.schema import AcousticField


DN_CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)


def _json_attr(handle: h5py.File, name: str):
    if name not in handle.attrs:
        raise ValueError(f"Research field is missing {name}")
    return json.loads(str(handle.attrs[name]))


def _placement_positions(scaffold: Path, cell_types: tuple[str, ...]) -> np.ndarray:
    rows: list[np.ndarray] = []
    with h5py.File(scaffold, "r") as handle:
        for cell_type in cell_types:
            if "placement" not in handle or cell_type not in handle["placement"]:
                raise ValueError(f"Scaffold missing placement/{cell_type}")
            for chunk in handle["placement"][cell_type].values():
                if isinstance(chunk, h5py.Group) and "position" in chunk:
                    rows.append(np.asarray(chunk["position"][...], dtype=float))
    if not rows:
        raise ValueError("Scaffold contains no DN placement positions")
    positions = np.concatenate(rows, axis=0)
    if positions.ndim != 2 or positions.shape[1] != 3 or not np.all(np.isfinite(positions)):
        raise ValueError("Invalid DN placement positions")
    return positions


def scaffold_dn_to_anatomy_affine(
    scaffold: Path | str,
    target_center_mm: np.ndarray,
    target_radii_mm: np.ndarray,
    *,
    extent_fraction: float = 0.5,
) -> np.ndarray:
    if not 0.0 < extent_fraction <= 1.0:
        raise ValueError("extent_fraction must be in (0, 1]")
    positions_um = _placement_positions(Path(scaffold), DN_CELL_TYPES)
    lower_um = np.min(positions_um, axis=0)
    upper_um = np.max(positions_um, axis=0)
    span_um = upper_um - lower_um
    if np.any(span_um <= 0):
        raise ValueError("DN placement extent must be positive on every axis")
    center_um = 0.5 * (lower_um + upper_um)
    scale_per_mm = 2.0 * extent_fraction * np.asarray(target_radii_mm, dtype=float) / (span_um * 1e-3)
    affine = np.eye(4, dtype=float)
    affine[:3, :3] = np.diag(scale_per_mm)
    affine[:3, 3] = np.asarray(target_center_mm, dtype=float) - scale_per_mm * (center_um * 1e-3)
    return affine


def export_research_field_for_runtime(
    source: Path | str,
    scaffold: Path | str,
    output: Path | str,
    *,
    extent_fraction: float = 0.5,
) -> Path:
    source_path = Path(source).expanduser().resolve()
    scaffold_path = Path(scaffold).expanduser().resolve()
    output_path = Path(output).expanduser().resolve()
    with h5py.File(source_path, "r") as handle:
        pressure = np.asarray(handle["pressure_peak_kpa"][...], dtype=float)
        phase = np.asarray(handle["phase_rad"][...], dtype=float) if "phase_rad" in handle else None
        grid_affine = np.asarray(_json_attr(handle, "affine_mm_json"), dtype=float)
        spacing = np.asarray(_json_attr(handle, "spacing_mm_json"), dtype=float)
        anatomy_metadata = dict(_json_attr(handle, "anatomy_metadata_json"))
        simulation_metadata = dict(_json_attr(handle, "simulation_metadata_json"))
        audit = dict(_json_attr(handle, "audit_json"))
        evidence_level = str(handle.attrs["evidence_level"])
        carrier_freq_hz = float(handle.attrs["carrier_freq_hz"])
        simulation_kind = str(handle.attrs["simulation_kind"])
        source_pressure_kpa = float(handle.attrs["source_pressure_kpa"])
    target_center = np.asarray(anatomy_metadata["dn_proxy_center_mm"], dtype=float)
    target_radii = np.asarray(anatomy_metadata["dn_proxy_radii_mm"], dtype=float)
    scaffold_affine = scaffold_dn_to_anatomy_affine(
        scaffold_path,
        target_center,
        target_radii,
        extent_fraction=extent_fraction,
    )
    metrics = dict(audit.get("metrics", {}))
    field = AcousticField(
        pressure_peak_kpa=pressure,
        phase_rad=phase,
        origin_xyz=grid_affine[:3, 3],
        spacing_xyz=spacing,
        coordinate_unit="mm",
        coordinate_system="Ratlas-LH world coordinates",
        axis_order="xyz",
        carrier_freq_hz=carrier_freq_hz,
        scaffold_to_field_affine=scaffold_affine,
        evidence_level=evidence_level,
        metadata={
            "source_research_field": str(source_path),
            "source_research_field_sha256": sha256_file(source_path),
            "source_scaffold": str(scaffold_path),
            "source_scaffold_sha256": sha256_file(scaffold_path),
            "simulation_kind": simulation_kind,
            "exposure_reference": {
                "pressure_role": "source_peak_pressure_kpa",
                "source_pressure_kpa": source_pressure_kpa,
                "source_definition": (
                    "analytic fixture amplitude before attenuation; not measured transducer pressure"
                    if simulation_kind == "deterministic_fixture"
                    else "pressure boundary amplitude in the source simulation"
                ),
            },
            "formal_use_allowed": False,
            "claim_boundary": "hypothesis-only runtime export; not formal DN dosimetry",
            "scaffold_coordinate_unit": "um",
            "dn_mapping_extent_fraction": float(extent_fraction),
            "dn_proxy_center_mm": target_center.tolist(),
            "dn_proxy_radii_mm": target_radii.tolist(),
            "temperature_rise_c": metrics.get("temperature_rise_c_screening"),
            "mechanical_index": metrics.get("mechanical_index_screening"),
            "isppa_w_cm2": metrics.get("isppa_w_cm2_screening"),
            "ispta_w_cm2": metrics.get("ispta_w_cm2_screening"),
            "reference_max_isppa_w_cm2": metrics.get("isppa_w_cm2_screening"),
            "reference_max_ispta_w_cm2": metrics.get("ispta_w_cm2_screening"),
            "response_pressure_ranges_kpa": {
                cell_type: [100.0, 300.0] for cell_type in DN_CELL_TYPES
            },
            "research_audit": audit,
            "anatomy_metadata": anatomy_metadata,
            "simulation_metadata": simulation_metadata,
        },
    )
    field.validate().require_valid()
    return write_acoustic_field_hdf5(field, output_path)
