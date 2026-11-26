from __future__ import annotations

import hashlib
import json
from pathlib import Path

import h5py
import numpy as np

from dn_sca_tus.acoustics3d.navigation import REQUIRED_DIRECTIONS, REQUIRED_OFFSETS_MM, sha256_file


def build_shifted_field_fixture(
    root: Path,
    *,
    nominal_field_sha256: str = "a" * 64,
    navigation_evidence_sha256: str = "b" * 64,
    protocol_id: str = "dn-enhancement-v1",
    coordinate_frame: str = "ratlas-mm",
    anatomy_sha256: str = "c" * 64,
    material_map_sha256: str = "d" * 64,
    transducer_sha256: str = "e" * 64,
    response_pressure_hull_kpa: tuple[float, float] = (80.0, 120.0),
) -> tuple[Path, dict[str, object]]:
    root.mkdir(parents=True, exist_ok=True)
    dn_mask = np.zeros((4, 4, 4), dtype=bool)
    dn_mask[1:3, 1:3, 1:3] = True
    pc_mask = np.zeros((4, 4, 4), dtype=bool)
    pc_mask[0, 0, :] = True
    entries = []
    failed_three_mm = []
    for offset_mm in REQUIRED_OFFSETS_MM:
        for direction, unit_vector in REQUIRED_DIRECTIONS.items():
            pressure = np.zeros((4, 4, 4), dtype=float)
            dn_pressure = 100.0 if offset_mm == 1.0 else 50.0
            pressure[dn_mask] = dn_pressure
            pressure[pc_mask] = 10.0
            field_name = f"shift_{offset_mm:g}mm_{direction}.h5"
            solver_name = f"solver_{offset_mm:g}mm_{direction}.json"
            solver_path = root / solver_name
            solver_path.write_text(
                json.dumps({"direction": direction, "offset_mm": offset_mm, "solver": "kwave"}, sort_keys=True),
                encoding="utf-8",
            )
            solver_hash = sha256_file(solver_path)
            field_path = root / field_name
            with h5py.File(field_path, "w") as handle:
                handle.create_dataset("pressure_peak_kpa", data=pressure)
                handle.create_dataset("masks/dn", data=dn_mask)
                handle.create_dataset("masks/pc", data=pc_mask)
                handle.attrs["affine_mm_json"] = json.dumps(np.eye(4).tolist())
                handle.attrs["carrier_freq_hz"] = 500_000.0
                handle.attrs["temperature_rise_c"] = 0.4
                handle.attrs["formal_use_allowed"] = True
                handle.attrs["field_grade"] = "formal"
                handle.attrs["solver_execution_mode"] = "full_physics_resimulation"
                handle.attrs["solver_run_manifest_sha256"] = solver_hash
                handle.attrs["nominal_field_sha256"] = nominal_field_sha256
                handle.attrs["navigation_evidence_sha256"] = navigation_evidence_sha256
                handle.attrs["protocol_id"] = protocol_id
                handle.attrs["coordinate_frame"] = coordinate_frame
                handle.attrs["anatomy_sha256"] = anatomy_sha256
                handle.attrs["material_map_sha256"] = material_map_sha256
                handle.attrs["transducer_sha256"] = transducer_sha256
                handle.attrs["navigation_direction"] = direction
                handle.attrs["navigation_offset_mm"] = offset_mm
                handle.attrs["navigation_offset_vector_mm_json"] = json.dumps(
                    [component * offset_mm for component in unit_vector]
                )
            ratio = 10.0 / dn_pressure
            coverage = float(response_pressure_hull_kpa[0] <= dn_pressure <= response_pressure_hull_kpa[1])
            entry = {
                "offset_mm": offset_mm,
                "direction": direction,
                "offset_vector_mm": [component * offset_mm for component in unit_vector],
                "path": field_name,
                "sha256": sha256_file(field_path),
                "solver_run_manifest_path": solver_name,
                "metrics": {
                    "dn_coverage_fraction": coverage,
                    "dn_p50_kpa": dn_pressure,
                    "pc_p95_kpa": 10.0,
                    "pc_p95_to_dn_p50_ratio": ratio,
                    "focus_centroid_mm": [1.0, 1.0, 1.0],
                    "temperature_rise_c": 0.4,
                    "mechanical_index": float(np.max(pressure)) / 1000.0 / np.sqrt(0.5),
                },
            }
            entries.append(entry)
            if offset_mm == 3.0:
                failed_three_mm.append(direction)
    manifest = {
        "schema_version": 1,
        "protocol_id": protocol_id,
        "nominal_field_sha256": nominal_field_sha256,
        "navigation_evidence_sha256": navigation_evidence_sha256,
        "coordinate_frame": coordinate_frame,
        "registration_method": "image_guided_stereotaxy",
        "measured_navigation_error_mm": 0.8,
        "anatomy_sha256": anatomy_sha256,
        "material_map_sha256": material_map_sha256,
        "transducer_sha256": transducer_sha256,
        "shifted_fields": entries,
        "three_mm_failure_mode_characterized": True,
        "three_mm_failed_directions": sorted(failed_three_mm),
        "three_mm_stop_or_reposition_rule": "Stop sonication and repeat image-guided registration before repositioning.",
    }
    manifest_path = root / "navigation_shifted_fields.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    arguments = {
        "expected_manifest_sha256": sha256_file(manifest_path),
        "nominal_field_sha256": nominal_field_sha256,
        "navigation_evidence_sha256": navigation_evidence_sha256,
        "protocol_id": protocol_id,
        "coordinate_frame": coordinate_frame,
        "anatomy_sha256": anatomy_sha256,
        "material_map_sha256": material_map_sha256,
        "transducer_sha256": transducer_sha256,
        "response_pressure_hull_kpa": response_pressure_hull_kpa,
    }
    return manifest_path, arguments


def rewrite_manifest(path: Path, payload: dict[str, object]) -> str:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()
