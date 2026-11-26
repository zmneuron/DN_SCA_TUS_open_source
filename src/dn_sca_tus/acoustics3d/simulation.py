from __future__ import annotations

import numpy as np

from .schema import Anatomy3D, ResearchField3D


def _mask_centroid_world(mask: np.ndarray, affine_mm: np.ndarray) -> np.ndarray:
    centroid_index = np.argwhere(mask).mean(axis=0)
    return (affine_mm @ np.append(centroid_index, 1.0))[:3]


def generate_deterministic_fixture(
    anatomy: Anatomy3D,
    carrier_freq_hz: float,
    source_pressure_kpa: float,
    duty_cycle: float,
    lateral_fwhm_mm: float = 1.5,
    axial_fwhm_mm: float = 4.0,
    skull_attenuation: float = 0.72,
) -> ResearchField3D:
    """Generate a deterministic 3D research fixture, not a k-Wave solution."""
    anatomy.validate()
    target = _mask_centroid_world(anatomy.dn_proxy_mask, anatomy.affine_mm)
    indices = np.indices(anatomy.head.shape, dtype=np.float32)
    world = np.einsum("ij,jxyz->ixyz", anatomy.affine_mm[:3, :3], indices)
    world += anatomy.affine_mm[:3, 3, None, None, None]
    delta = world - target[:, None, None, None]
    lateral_sigma = lateral_fwhm_mm / 2.354820045
    axial_sigma = axial_fwhm_mm / 2.354820045
    envelope = np.exp(
        -0.5 * ((delta[0] / lateral_sigma) ** 2 + (delta[1] / lateral_sigma) ** 2 + (delta[2] / axial_sigma) ** 2)
    )
    tissue_factor = np.ones(anatomy.head.shape, dtype=np.float32)
    tissue_factor[anatomy.skull_mask] = skull_attenuation
    tissue_factor[anatomy.air_mask] = 0.0
    pressure = (source_pressure_kpa * envelope * tissue_factor).astype(np.float32)
    phase = np.mod(2.0 * np.pi * delta[2] / 1.54, 2.0 * np.pi).astype(np.float32)
    field = ResearchField3D(
        pressure_peak_kpa=pressure,
        phase_rad=phase,
        anatomy=anatomy,
        carrier_freq_hz=carrier_freq_hz,
        source_pressure_kpa=source_pressure_kpa,
        duty_cycle=duty_cycle,
        evidence_level="hypothesis_only",
        simulation_kind="deterministic_fixture",
        metadata={
            "fixture_notice": "Analytic deterministic fixture for pipeline validation; not a k-Wave pressure solution",
            "lateral_fwhm_mm": lateral_fwhm_mm,
            "axial_fwhm_mm": axial_fwhm_mm,
            "skull_attenuation_factor": skull_attenuation,
        },
    )
    field.validate()
    return field


def run_kwave_python_cpu(
    anatomy: Anatomy3D,
    carrier_freq_hz: float,
    source_pressure_kpa: float,
    duty_cycle: float,
    cycles: int = 4,
    cfl: float = 0.2,
    t_end_s: float = 25e-6,
    aperture_mm: float = 4.0,
    coupling_pad_mm: float = 10.0,
) -> ResearchField3D:
    """Run a reduced Ratlas-LH 3D k-Wave study on the Python CPU backend."""
    anatomy.validate()
    from kwave import __version__ as kwave_version
    from kwave.data import Vector
    from kwave.kgrid import kWaveGrid
    from kwave.kmedium import kWaveMedium
    from kwave.ksensor import kSensor
    from kwave.ksource import kSource
    from kwave.kspaceFirstOrder import kspaceFirstOrder
    from kwave.utils.signals import tone_burst

    anatomy_shape = anatomy.head.shape
    spacing_m = anatomy.spacing_mm / 1000.0
    pad_points = max(1, int(round(coupling_pad_mm / float(anatomy.spacing_mm[2]))))
    shape = (anatomy_shape[0], anatomy_shape[1], anatomy_shape[2] + pad_points)
    sound_speed = np.full(shape, 1500.0, dtype=np.float64)
    density = np.full(shape, 1000.0, dtype=np.float64)
    anatomy_region = (slice(None), slice(None), slice(0, anatomy_shape[2]))
    sound_speed[anatomy_region][anatomy.soft_tissue_mask] = 1540.0
    density[anatomy_region][anatomy.soft_tissue_mask] = 1030.0
    sound_speed[anatomy_region][anatomy.brain_mask] = 1540.0
    density[anatomy_region][anatomy.brain_mask] = 1040.0
    sound_speed[anatomy_region][anatomy.skull_mask] = 2800.0
    density[anatomy_region][anatomy.skull_mask] = 1900.0

    grid = kWaveGrid(Vector(shape), Vector(spacing_m.tolist()))
    grid.makeTime(sound_speed, cfl=cfl, t_end=t_end_s)
    target_index = np.rint(np.argwhere(anatomy.dn_proxy_mask).mean(axis=0)).astype(int)
    source_z = shape[2] - 2
    x_index, y_index = np.indices(shape[:2])
    radius_index = aperture_mm / (2.0 * float(np.mean(anatomy.spacing_mm[:2])))
    aperture = (x_index - target_index[0]) ** 2 + (y_index - target_index[1]) ** 2 <= radius_index**2
    source_mask = np.zeros(shape, dtype=bool)
    source_mask[:, :, source_z] = aperture
    source_linear = np.flatnonzero(source_mask.ravel(order="F"))
    source_points = np.column_stack(np.unravel_index(source_linear, shape, order="F"))
    distance_m = np.linalg.norm((source_points - target_index) * spacing_m, axis=1)
    relative_delay_s = distance_m.max() / 1500.0 - distance_m / 1500.0
    offsets = np.rint(20 + relative_delay_s / grid.dt).astype(int)
    signals = tone_burst(1.0 / grid.dt, carrier_freq_hz, cycles, signal_offset=offsets)

    source = kSource()
    source.p_mask = source_mask
    source.p = source_pressure_kpa * 1000.0 * signals
    sensor = kSensor(mask=np.ones(shape, dtype=bool))
    sensor.record = ["p_max"]
    result = kspaceFirstOrder(
        grid,
        kWaveMedium(sound_speed=sound_speed, density=density),
        source,
        sensor,
        backend="python",
        device="cpu",
        pml_size=2,
        quiet=True,
    )
    pressure_padded = np.asarray(result["p_max"]).reshape(shape, order="F") / 1000.0
    pressure = pressure_padded[anatomy_region]
    field = ResearchField3D(
        pressure_peak_kpa=pressure.astype(np.float32),
        phase_rad=None,
        anatomy=anatomy,
        carrier_freq_hz=carrier_freq_hz,
        source_pressure_kpa=source_pressure_kpa,
        duty_cycle=duty_cycle,
        evidence_level="research_only",
        simulation_kind="kwave_python_cpu",
        metadata={
            "research_notice": "Reduced 3D Ratlas-LH k-Wave study using proxy masks; not formal dosimetry",
            "kwave_version": kwave_version,
            "kwave_commit": "8e738e140b3002a2d97d76c1681490462089f64c",
            "backend": "python",
            "device": "cpu",
            "cycles": cycles,
            "cfl": cfl,
            "t_end_s": t_end_s,
            "aperture_mm": aperture_mm,
            "coupling_pad_mm": coupling_pad_mm,
            "time_steps": int(grid.Nt),
            "time_step_s": float(grid.dt),
        },
    )
    field.validate()
    return field
