from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np

from .schema import AcousticField


REQUIRED_METADATA = (
    "schema_version",
    "coordinate_unit",
    "coordinate_system",
    "axis_order",
    "carrier_freq_hz",
    "origin_xyz",
    "spacing_xyz",
    "scaffold_to_field_affine",
    "evidence_level",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decode(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    return value


def _parse_json_like(value: Any) -> Any:
    value = _decode(value)
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("[") or stripped.startswith("{") or stripped in {"null", "true", "false"}:
            return json.loads(stripped)
    return value


def _require_metadata(metadata: dict[str, Any]) -> None:
    missing = [key for key in REQUIRED_METADATA if key not in metadata]
    if missing:
        raise ValueError("Acoustic field metadata missing: " + ", ".join(missing))
    if int(metadata["schema_version"]) != 1:
        raise ValueError(f"Unsupported acoustic field schema_version: {metadata['schema_version']}")


def _field_from_parts(
    pressure: np.ndarray,
    phase: np.ndarray | None,
    metadata: dict[str, Any],
    path: Path,
) -> AcousticField:
    _require_metadata(metadata)
    reserved = set(REQUIRED_METADATA) | {"phase_available"}
    field = AcousticField(
        pressure_peak_kpa=np.asarray(pressure, dtype=float),
        phase_rad=None if phase is None else np.asarray(phase, dtype=float),
        origin_xyz=np.asarray(_parse_json_like(metadata["origin_xyz"]), dtype=float),
        spacing_xyz=np.asarray(_parse_json_like(metadata["spacing_xyz"]), dtype=float),
        coordinate_unit=str(_decode(metadata["coordinate_unit"])),
        coordinate_system=str(_decode(metadata["coordinate_system"])),
        axis_order=str(_decode(metadata["axis_order"])),
        carrier_freq_hz=float(metadata["carrier_freq_hz"]),
        scaffold_to_field_affine=np.asarray(
            _parse_json_like(metadata["scaffold_to_field_affine"]), dtype=float
        ),
        evidence_level=str(_decode(metadata["evidence_level"])),
        source_path=path.resolve(),
        source_sha256=sha256_file(path),
        metadata={key: _parse_json_like(value) for key, value in metadata.items() if key not in reserved},
    )
    field.validate().require_valid()
    expected_hash = field.metadata.get("expected_file_sha256")
    if expected_hash is not None and str(expected_hash).lower() != field.source_sha256:
        raise ValueError("Acoustic field SHA-256 does not match expected_file_sha256")
    return field


def load_acoustic_field(path: Path, expected_sha256: str | None = None) -> AcousticField:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    observed_hash = sha256_file(path)
    if expected_sha256 is not None and observed_hash != str(expected_sha256).lower():
        raise ValueError("Acoustic field SHA-256 mismatch")
    suffix = path.suffix.lower()
    if suffix in {".h5", ".hdf5"}:
        with h5py.File(path, "r") as handle:
            if "pressure_peak_kpa" not in handle:
                raise ValueError("HDF5 acoustic field missing pressure_peak_kpa")
            pressure = handle["pressure_peak_kpa"][...]
            phase = handle["phase_rad"][...] if "phase_rad" in handle else None
            metadata = {key: _decode(value) for key, value in handle.attrs.items()}
    elif suffix == ".npz":
        with np.load(path, allow_pickle=False) as archive:
            if "pressure_peak_kpa" not in archive or "metadata_json" not in archive:
                raise ValueError("NPZ acoustic field requires pressure_peak_kpa and metadata_json")
            pressure = archive["pressure_peak_kpa"]
            phase = archive["phase_rad"] if "phase_rad" in archive else None
            metadata_text = archive["metadata_json"].item()
            metadata = json.loads(str(_decode(metadata_text)))
    else:
        raise ValueError(f"Unsupported acoustic field format: {suffix}")
    field = _field_from_parts(pressure, phase, metadata, path)
    if expected_sha256 is not None and field.source_sha256 != str(expected_sha256).lower():
        raise ValueError("Acoustic field SHA-256 mismatch")
    return field


def _serialization_metadata(field: AcousticField) -> dict[str, Any]:
    metadata = dict(field.metadata)
    metadata.update(
        {
            "schema_version": 1,
            "coordinate_unit": field.coordinate_unit,
            "coordinate_system": field.coordinate_system,
            "axis_order": field.axis_order,
            "carrier_freq_hz": float(field.carrier_freq_hz),
            "origin_xyz": np.asarray(field.origin_xyz, dtype=float).tolist(),
            "spacing_xyz": np.asarray(field.spacing_xyz, dtype=float).tolist(),
            "scaffold_to_field_affine": np.asarray(field.scaffold_to_field_affine, dtype=float).tolist(),
            "evidence_level": field.evidence_level,
            "phase_available": field.phase_rad is not None,
        }
    )
    return metadata


def write_acoustic_field_hdf5(field: AcousticField, path: Path) -> Path:
    field.validate().require_valid()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = _serialization_metadata(field)
    with h5py.File(path, "w") as handle:
        handle.create_dataset("pressure_peak_kpa", data=field.pressure_peak_kpa, compression="gzip")
        if field.phase_rad is not None:
            handle.create_dataset("phase_rad", data=field.phase_rad, compression="gzip")
        for key, value in metadata.items():
            if value is None or isinstance(value, (dict, list, tuple)):
                handle.attrs[key] = json.dumps(value)
            else:
                handle.attrs[key] = value
    return path


def write_acoustic_field_npz(field: AcousticField, path: Path) -> Path:
    field.validate().require_valid()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "pressure_peak_kpa": np.asarray(field.pressure_peak_kpa),
        "metadata_json": json.dumps(_serialization_metadata(field), sort_keys=True),
    }
    if field.phase_rad is not None:
        payload["phase_rad"] = np.asarray(field.phase_rad)
    np.savez_compressed(path, **payload)
    return path
