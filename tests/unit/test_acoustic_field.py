from pathlib import Path

import numpy as np
import pytest

from dn_sca_tus.acoustics import (
    AcousticField,
    AcousticBuildBlockedError,
    audit_acoustic_exposure,
    build_acoustic_field,
    load_acoustic_field,
    sample_acoustic_field,
    sample_analytic_ellipsoid,
    write_acoustic_field_hdf5,
    write_acoustic_field_npz,
)
from dn_sca_tus.acoustics.schema import PressureSamples


def linear_field(axis_order: str = "xyz", affine: np.ndarray | None = None) -> AcousticField:
    x, y, z = np.meshgrid(np.arange(3.0), np.arange(4.0), np.arange(5.0), indexing="ij")
    pressure_xyz = x + 10.0 * y + 100.0 * z
    permutation = tuple("xyz".index(axis) for axis in axis_order)
    pressure = np.transpose(pressure_xyz, permutation)
    return AcousticField(
        pressure_peak_kpa=pressure,
        phase_rad=pressure * 0.01,
        origin_xyz=np.zeros(3),
        spacing_xyz=np.ones(3),
        coordinate_unit="mm",
        coordinate_system="unit_test",
        axis_order=axis_order,
        carrier_freq_hz=500_000.0,
        scaffold_to_field_affine=np.eye(4) if affine is None else affine,
        evidence_level="synthetic_test",
        metadata={
            "temperature_rise_c": 0.2,
            "mechanical_index": 0.5,
            "isppa_w_cm2": 1.0,
            "ispta_w_cm2": 0.1,
            "reference_max_isppa_w_cm2": 2.0,
            "reference_max_ispta_w_cm2": 0.2,
        },
    )


@pytest.mark.parametrize("axis_order", ["xyz", "zyx", "xzy", "yzx"])
def test_trilinear_sampling_respects_axis_order(axis_order: str):
    samples = sample_acoustic_field(linear_field(axis_order), np.array([[0.5, 1.5, 2.5]]), position_unit="mm")
    assert samples.pressure_peak_kpa[0] == pytest.approx(265.5)
    assert samples.phase_rad[0] == pytest.approx(2.655)


def test_sampling_converts_units_and_applies_affine():
    affine = np.eye(4)
    affine[:3, 3] = [0.5, 0.5, 0.5]
    samples = sample_acoustic_field(linear_field(affine=affine), np.array([[500.0, 1000.0, 2000.0]]), position_unit="um")
    assert samples.transformed_coordinates_xyz[0].tolist() == pytest.approx([1.0, 1.5, 2.5])
    assert samples.pressure_peak_kpa[0] == pytest.approx(266.0)


def test_out_of_bounds_fails_closed():
    with pytest.raises(ValueError, match="outside the field grid"):
        sample_acoustic_field(linear_field(), np.array([[3.1, 0.0, 0.0]]), position_unit="mm")


def test_invalid_unit_and_noninvertible_affine_are_rejected():
    invalid_unit = linear_field()
    object.__setattr__(invalid_unit, "coordinate_unit", "voxel")
    with pytest.raises(ValueError, match="Unsupported coordinate unit"):
        invalid_unit.validate().require_valid()
    singular = linear_field(affine=np.zeros((4, 4)))
    with pytest.raises(ValueError, match="invertible"):
        singular.validate().require_valid()


def test_hdf5_and_npz_roundtrip_and_hash(tmp_path: Path):
    field = linear_field()
    h5_path = write_acoustic_field_hdf5(field, tmp_path / "field.h5")
    npz_path = write_acoustic_field_npz(field, tmp_path / "field.npz")
    loaded_h5 = load_acoustic_field(h5_path)
    loaded_npz = load_acoustic_field(npz_path)
    assert np.array_equal(loaded_h5.pressure_peak_kpa, field.pressure_peak_kpa)
    assert np.array_equal(loaded_npz.phase_rad, field.phase_rad)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_acoustic_field(h5_path, expected_sha256="0" * 64)


def _samples(values: list[float], provider: str = "external_field") -> PressureSamples:
    values_array = np.asarray(values, dtype=float)
    return PressureSamples(
        pressure_peak_kpa=values_array,
        phase_rad=None,
        in_bounds=np.ones(len(values_array), dtype=bool),
        transformed_coordinates_xyz=np.zeros((len(values_array), 3)),
        interpolation_distance=np.zeros(len(values_array)),
        coordinate_unit="mm",
        field_sha256="a" * 64,
        provider=provider,
    )


def test_pc_off_target_and_safety_audit_pass_and_block():
    field = linear_field()
    object.__setattr__(field, "evidence_level", "real_imaging_kwave")
    samples = {
        "dn_excitatory_glutamatergic": _samples([100.0, 110.0]),
        "dn_inhibitory_local": _samples([100.0]),
        "dn_inhibitory_nucleo_olivary": _samples([90.0]),
        "purkinje_cell": _samples([10.0, 20.0]),
    }
    ranges = {cell_type: (80.0, 120.0) for cell_type in samples if cell_type != "purkinje_cell"}
    passed = audit_acoustic_exposure(field, samples, ranges)
    assert passed["passed"]
    samples["purkinje_cell"] = _samples([50.0, 60.0])
    blocked = audit_acoustic_exposure(field, samples, ranges)
    assert not blocked["passed"]
    assert not blocked["checks"]["dn_selective"]


def test_analytic_ellipsoid_matches_legacy_equation():
    positions = np.array([[0.0, 0.0, 0.0], [1.0, 2.0, 3.0]])
    observed = sample_analytic_ellipsoid(positions, np.zeros(3), 500.0, 100.0, 500.0)
    sigma_lat = 100.0 / 2.355
    sigma_ax = 500.0 / 2.355
    expected = 500.0 * np.exp(-((1.0**2 + 3.0**2) / (2 * sigma_lat**2) + 2.0**2 / (2 * sigma_ax**2)))
    assert observed.pressure_peak_kpa.tolist() == pytest.approx([500.0, expected])
    assert observed.metadata["evidence_level"] == "analytic_proxy"


def test_public_build_signature_supports_proxy_and_blocks_unverified_real(tmp_path: Path):
    proxy = build_acoustic_field(
        {"build_mode": "parameterized_phantom", "phantom": {"shape_xyz": (5, 5, 5)}},
        {"status": "not_used_for_proxy"},
        tmp_path / "proxy.h5",
    )
    assert proxy["status"] == "blocked_analytic_proxy"
    with pytest.raises(AcousticBuildBlockedError, match="real_imaging_verified"):
        build_acoustic_field({"status": "blocked"}, {"status": "blocked"}, tmp_path / "real.h5")
