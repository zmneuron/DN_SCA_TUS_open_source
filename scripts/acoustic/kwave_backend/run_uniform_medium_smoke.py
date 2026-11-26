#!/usr/bin/env python3
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    output_dir = root / "research/kwave_runtime/outputs"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("stage=import_kwave", flush=True)
    from kwave import __version__ as kwave_version
    from kwave.data import Vector
    from kwave.kgrid import kWaveGrid
    from kwave.kmedium import kWaveMedium
    from kwave.ksensor import kSensor
    from kwave.ksource import kSource
    from kwave.kspaceFirstOrder import kspaceFirstOrder

    print("stage=configure", flush=True)
    grid_shape = (16, 16)
    spacing_m = 0.1e-3
    time_steps = 12
    time_step_s = 1e-8

    grid = kWaveGrid(Vector(grid_shape), Vector([spacing_m, spacing_m]))
    grid.setTime(time_steps, time_step_s)
    medium = kWaveMedium(sound_speed=1500.0, density=1000.0)
    source = kSource()
    source.p0 = np.zeros(grid_shape, dtype=np.float64)
    source.p0[grid_shape[0] // 2, grid_shape[1] // 2] = 1.0
    sensor_mask = np.ones(grid_shape, dtype=bool)
    sensor = kSensor(mask=sensor_mask)

    print("stage=solve", flush=True)
    started = time.perf_counter()
    result = kspaceFirstOrder(
        grid,
        medium,
        source,
        sensor,
        backend="python",
        device="cpu",
        pml_size=2,
        quiet=True,
    )
    elapsed = time.perf_counter() - started
    print(f"stage=solve_complete elapsed_seconds={elapsed:.6f}", flush=True)

    pressure_timeseries = np.asarray(result["p"], dtype=np.float64)
    if pressure_timeseries.shape != (int(sensor_mask.sum()), time_steps):
        raise RuntimeError(f"Unexpected pressure shape: {pressure_timeseries.shape}")
    if not np.isfinite(pressure_timeseries).all():
        raise RuntimeError("Pressure output contains non-finite values")
    peak_pressure = np.max(np.abs(pressure_timeseries), axis=1).reshape(grid_shape)
    if float(peak_pressure.max()) <= 0.0:
        raise RuntimeError("Pressure output is identically zero")

    output_path = output_dir / "uniform_medium_python_cpu_pressure.npz"
    np.savez_compressed(
        output_path,
        pressure_timeseries=pressure_timeseries,
        pressure_peak=peak_pressure,
        sensor_mask=sensor_mask,
        grid_shape=np.asarray(grid_shape),
        spacing_m=spacing_m,
        time_step_s=time_step_s,
        time_steps=time_steps,
        sound_speed_m_s=1500.0,
        density_kg_m3=1000.0,
    )

    report = {
        "schema_version": 1,
        "status": "passed",
        "date": "2026-07-16",
        "backend": "python",
        "device": "cpu",
        "architecture": platform.machine(),
        "python": sys.version.split()[0],
        "kwave_version": kwave_version,
        "kwave_commit": "8e738e140b3002a2d97d76c1681490462089f64c",
        "grid_shape": list(grid_shape),
        "spacing_m": spacing_m,
        "time_steps": time_steps,
        "time_step_s": time_step_s,
        "elapsed_seconds": elapsed,
        "pressure_shape": list(pressure_timeseries.shape),
        "pressure_peak_max": float(peak_pressure.max()),
        "pressure_peak_mean": float(peak_pressure.mean()),
        "output": str(output_path.relative_to(root)),
        "output_sha256": sha256(output_path),
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
    }
    report_path = output_dir / "uniform_medium_python_cpu_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
