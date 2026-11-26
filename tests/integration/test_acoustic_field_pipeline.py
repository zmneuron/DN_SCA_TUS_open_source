from pathlib import Path

import h5py
import numpy as np

from dn_sca_tus.acoustics import (
    load_acoustic_field,
    sample_acoustic_field,
    validate_acoustic_field_asset,
    write_acoustic_field_hdf5,
)
from dn_sca_tus.acoustics.phantom import build_parameterized_phantom_field


def _load_positions(scaffold: Path, cell_type: str) -> np.ndarray:
    rows = []
    with h5py.File(scaffold, "r") as handle:
        placement = handle["placement"][cell_type]
        for chunk_name in sorted(placement, key=lambda value: int(value)):
            rows.append(placement[chunk_name]["position"][...])
    return np.concatenate(rows)


def test_parameterized_phantom_pipeline_samples_normal_v2_scaffold(tmp_path: Path):
    scaffold = Path("assets/scaffolds/dentate_nucleus_normal_v2.hdf5")
    populations = (
        "dn_excitatory_glutamatergic",
        "dn_inhibitory_local",
        "dn_inhibitory_nucleo_olivary",
        "purkinje_cell",
    )
    positions = {cell_type: _load_positions(scaffold, cell_type) for cell_type in populations}
    all_positions = np.concatenate(list(positions.values()))
    minimum = np.min(all_positions, axis=0)
    maximum = np.max(all_positions, axis=0)
    spacing = np.maximum((maximum - minimum) / 20.0, 1.0)
    origin = minimum - spacing
    shape = tuple(np.ceil((maximum - origin) / spacing).astype(int) + 2)
    focus = np.median(np.concatenate([positions[cell_type] for cell_type in populations[:3]]), axis=0)
    field = build_parameterized_phantom_field(
        shape_xyz=shape,
        spacing_mm=tuple(spacing / 1000.0),
        origin_mm=tuple(origin / 1000.0),
        focus_mm=tuple(focus / 1000.0),
        fwhm_lateral_mm=2.0,
        fwhm_axial_mm=6.0,
    )
    path = write_acoustic_field_hdf5(field, tmp_path / "phantom.h5")
    loaded = load_acoustic_field(path)
    for cell_type, cell_positions in positions.items():
        samples = sample_acoustic_field(loaded, cell_positions, position_unit="um")
        assert len(samples.pressure_peak_kpa) == len(cell_positions)
        assert np.all(samples.in_bounds)
        assert np.all(np.isfinite(samples.pressure_peak_kpa))
    assert loaded.evidence_level == "analytic_proxy"
    assert loaded.metadata["gate_status"] == "blocked_analytic_proxy"
    validation = validate_acoustic_field_asset(loaded, scaffold)
    assert validation["asset_valid"]
    assert not validation["candidate_gate_passed"]
