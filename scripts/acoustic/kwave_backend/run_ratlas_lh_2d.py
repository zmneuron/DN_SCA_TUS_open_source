from __future__ import annotations

import hashlib
import json
import os
import platform
import time
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy import ndimage


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resample(array: np.ndarray, factor: int, order: int) -> np.ndarray:
    return ndimage.zoom(array, zoom=(1.0 / factor, 1.0 / factor), order=order, prefilter=order > 1)


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    anatomy_dir = root / "research/open_rodent_anatomy/downloads"
    output_dir = root / "research/kwave_runtime/ratlas_lh_2d"
    output_dir.mkdir(parents=True, exist_ok=True)

    from kwave import __version__ as kwave_version
    from kwave.data import Vector
    from kwave.kgrid import kWaveGrid
    from kwave.kmedium import kWaveMedium
    from kwave.ksensor import kSensor
    from kwave.ksource import kSource
    from kwave.kspaceFirstOrder import kspaceFirstOrder
    from kwave.utils.signals import tone_burst

    head_path = anatomy_dir / "Ratlas-LH.nii.gz"
    brain_path = anatomy_dir / "Ratlas-LH_Brain.nii.gz"
    head_image = nib.load(str(head_path))
    brain_image = nib.load(str(brain_path))
    head = np.asarray(head_image.dataobj, dtype=np.float32)
    brain = np.asarray(brain_image.dataobj, dtype=np.float32)
    inverse_affine = np.linalg.inv(head_image.affine)

    target_world_mm = np.array([-1.6, -6.1, -2.5, 1.0])
    target_native = inverse_affine @ target_world_mm
    coronal_index = int(round(float(target_native[1])))
    downsample_factor = int(os.environ.get("RATLAS_DOWNSAMPLE", "3"))
    native_spacing_mm = float(head_image.header.get_zooms()[0])
    spacing_m = native_spacing_mm * downsample_factor / 1000.0

    head_slice = head[:, coronal_index, :]
    brain_slice = brain[:, coronal_index, :]
    residual = np.clip(head_slice - brain_slice, 0.0, None)
    brain_mask_native = brain_slice > 0
    residual_positive = residual[residual > 0]
    skull_threshold = float(np.percentile(residual_positive, 65.0))
    skull_mask_native = residual >= skull_threshold
    skull_mask_native &= ndimage.binary_dilation(brain_mask_native, iterations=18)

    brain_mask = _resample(brain_mask_native.astype(float), downsample_factor, 0) > 0.5
    skull_mask = _resample(skull_mask_native.astype(float), downsample_factor, 0) > 0.5
    skull_mask &= ~brain_mask
    head_mask = _resample((head_slice > 0).astype(float), downsample_factor, 0) > 0.5
    soft_mask = head_mask & ~brain_mask & ~skull_mask

    pad_dorsal_mm = 10.0
    pad_points = int(round(pad_dorsal_mm / (spacing_m * 1000.0)))
    base_shape = brain_mask.shape
    shape = (base_shape[0], base_shape[1] + pad_points)
    brain_padded = np.zeros(shape, dtype=bool)
    skull_padded = np.zeros(shape, dtype=bool)
    soft_padded = np.zeros(shape, dtype=bool)
    brain_padded[:, : base_shape[1]] = brain_mask
    skull_padded[:, : base_shape[1]] = skull_mask
    soft_padded[:, : base_shape[1]] = soft_mask

    sound_speed = np.full(shape, 1500.0, dtype=np.float64)
    density = np.full(shape, 1000.0, dtype=np.float64)
    sound_speed[soft_padded] = 1540.0
    density[soft_padded] = 1030.0
    sound_speed[brain_padded] = 1540.0
    density[brain_padded] = 1040.0
    sound_speed[skull_padded] = 2800.0
    density[skull_padded] = 1900.0

    grid = kWaveGrid(Vector(shape), Vector([spacing_m, spacing_m]))
    grid.makeTime(sound_speed, cfl=0.25, t_end=30e-6)
    medium = kWaveMedium(sound_speed=sound_speed, density=density)

    target_index = np.rint(target_native[[0, 2]] / downsample_factor).astype(int)
    target_index = np.clip(target_index, [0, 0], np.array(base_shape) - 1)
    source_z = shape[1] - 5
    aperture_points = int(round(20.0 / (spacing_m * 1000.0)))
    source_x = np.arange(max(2, target_index[0] - aperture_points // 2), min(shape[0] - 2, target_index[0] + aperture_points // 2 + 1))
    source_mask = np.zeros(shape, dtype=bool)
    source_mask[source_x, source_z] = True

    source_pressure_pa = float(os.environ.get("RATLAS_SOURCE_PRESSURE_PA", "350000"))
    carrier_freq_hz = 1_000_000.0
    cycles = 8
    source_to_target_m = np.sqrt(((source_x - target_index[0]) * spacing_m) ** 2 + ((source_z - target_index[1]) * spacing_m) ** 2)
    relative_delay_s = source_to_target_m.max() / 1500.0 - source_to_target_m / 1500.0
    offsets = np.rint(20 + relative_delay_s / grid.dt).astype(int)
    signals = tone_burst(1.0 / grid.dt, carrier_freq_hz, cycles, signal_offset=offsets)

    source = kSource()
    source.p_mask = source_mask
    source.p = source_pressure_pa * signals
    sensor_mask = np.ones(shape, dtype=bool)
    sensor = kSensor(mask=sensor_mask)
    sensor.record = ["p_max"]

    started = time.perf_counter()
    result = kspaceFirstOrder(
        grid,
        medium,
        source,
        sensor,
        backend="python",
        device="cpu",
        pml_size=10,
        quiet=True,
    )
    elapsed = time.perf_counter() - started
    pressure_peak_pa = np.asarray(result["p_max"], dtype=np.float64).reshape(shape, order="F")
    if not np.isfinite(pressure_peak_pa).all() or float(pressure_peak_pa.max()) <= 0:
        raise RuntimeError("Invalid k-Wave pressure field")

    output_path = output_dir / f"ratlas_lh_2d_factor{downsample_factor}_pressure.npz"
    np.savez_compressed(
        output_path,
        pressure_peak_pa=pressure_peak_pa,
        sound_speed_m_s=sound_speed,
        density_kg_m3=density,
        brain_mask=brain_padded,
        skull_mask=skull_padded,
        soft_tissue_mask=soft_padded,
        source_mask=source_mask,
        target_index=target_index,
        spacing_m=spacing_m,
        coronal_world_ap_mm=target_world_mm[1],
        target_world_mm=target_world_mm[:3],
    )
    target_pressure_pa = float(pressure_peak_pa[tuple(target_index)])
    brain_pressure = pressure_peak_pa[brain_padded]
    report = {
        "schema_version": 1,
        "status": "passed_research_only_real_anatomy_2d",
        "eligible_for_formal_dn_candidate": False,
        "date": "2026-07-16",
        "reason_not_formal": [
            "two_dimensional_coronal_demonstrator_not_three_dimensional_field",
            "target_is_stereotactic_proxy_without_registered_dn_mask",
            "dataset_file_license_not_verified_as_explicit_spdx_or_equivalent",
            "single_resolution_run_not_three_level_convergence",
        ],
        "platform": platform.platform(),
        "kwave_version": kwave_version,
        "kwave_commit": "8e738e140b3002a2d97d76c1681490462089f64c",
        "backend": "python_cpu",
        "anatomy": "Ratlas-LH MRI-microCT fusion",
        "anatomy_sha256": _sha256(head_path),
        "brain_sha256": _sha256(brain_path),
        "coronal_index": coronal_index,
        "target_world_mm": target_world_mm[:3].tolist(),
        "grid_shape": list(shape),
        "spacing_mm": spacing_m * 1000.0,
        "time_steps": int(grid.Nt),
        "time_step_s": float(grid.dt),
        "carrier_freq_hz": carrier_freq_hz,
        "source_pressure_pa": source_pressure_pa,
        "aperture_mm": 20.0,
        "nominal_focal_length_mm": 14.0,
        "protocol_source_doi": "10.1088/1361-6560/ac08b1",
        "elapsed_seconds": elapsed,
        "target_pressure_kpa": target_pressure_pa / 1000.0,
        "brain_pressure_p50_kpa": float(np.percentile(brain_pressure, 50)) / 1000.0,
        "brain_pressure_p95_kpa": float(np.percentile(brain_pressure, 95)) / 1000.0,
        "output": str(output_path.relative_to(root)),
        "output_sha256": _sha256(output_path),
    }
    report_path = output_dir / f"ratlas_lh_2d_factor{downsample_factor}_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
