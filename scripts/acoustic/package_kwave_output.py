from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.acoustics.io import write_acoustic_field_hdf5
from dn_sca_tus.acoustics.schema import AcousticField


def main() -> int:
    parser = argparse.ArgumentParser(description="Package verified k-Wave arrays into the DN acoustic HDF5 contract.")
    parser.add_argument("--solver-output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("anatomy_gate_status") != "real_imaging_verified":
        raise SystemExit("Blocked: anatomy manifest is not real_imaging_verified")
    required = {
        "coordinate_unit", "coordinate_system", "axis_order", "carrier_freq_hz", "origin_xyz",
        "spacing_xyz", "scaffold_to_field_affine", "temperature_rise_c", "mechanical_index",
        "isppa_w_cm2", "ispta_w_cm2", "reference_max_isppa_w_cm2", "reference_max_ispta_w_cm2",
        "kwave_commit", "anatomy_sha256", "segmentation_sha256", "material_map_sha256",
    }
    missing = sorted(required - manifest.keys())
    if missing:
        raise SystemExit("Blocked: manifest missing " + ", ".join(missing))
    with np.load(args.solver_output, allow_pickle=False) as archive:
        if "pressure_peak_pa" not in archive:
            raise SystemExit("Blocked: solver output missing pressure_peak_pa")
        pressure = np.asarray(archive["pressure_peak_pa"], dtype=float) / 1000.0
        phase = np.asarray(archive["phase_rad"], dtype=float) if "phase_rad" in archive else None
    field = AcousticField(
        pressure_peak_kpa=pressure,
        phase_rad=phase,
        origin_xyz=np.asarray(manifest["origin_xyz"], dtype=float),
        spacing_xyz=np.asarray(manifest["spacing_xyz"], dtype=float),
        coordinate_unit=manifest["coordinate_unit"],
        coordinate_system=manifest["coordinate_system"],
        axis_order=manifest["axis_order"],
        carrier_freq_hz=float(manifest["carrier_freq_hz"]),
        scaffold_to_field_affine=np.asarray(manifest["scaffold_to_field_affine"], dtype=float),
        evidence_level="real_imaging_kwave",
        metadata={key: value for key, value in manifest.items() if key not in required},
    )
    field.metadata.update({key: manifest[key] for key in required if key not in {"coordinate_unit", "coordinate_system", "axis_order", "carrier_freq_hz", "origin_xyz", "spacing_xyz", "scaffold_to_field_affine"}})
    write_acoustic_field_hdf5(field, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
