from __future__ import annotations

import json
import platform
import time

import numpy as np


def main() -> int:
    started = time.time()
    from kwave.kgrid import kWaveGrid
    from kwave.kmedium import kWaveMedium
    from kwave.ksensor import kSensor
    from kwave.ksource import kSource
    from kwave.kspaceFirstOrder import kspaceFirstOrder

    grid = kWaveGrid([16, 16], [0.25e-3, 0.25e-3])
    grid.makeTime(1500)
    medium = kWaveMedium(sound_speed=1500, density=1000)
    source = kSource()
    source.p0 = np.zeros((16, 16))
    source.p0[8, 8] = 1.0
    sensor = kSensor(mask=np.ones((16, 16), dtype=bool))
    result = kspaceFirstOrder(grid, medium, source, sensor, backend="python", device="cpu", pml_size=4)
    payload = {
        "status": "passed",
        "backend": "python",
        "device": "cpu",
        "platform": platform.platform(),
        "elapsed_seconds": time.time() - started,
        "p_final_shape": list(np.asarray(result["p_final"]).shape),
        "finite": bool(np.all(np.isfinite(result["p_final"]))),
    }
    print(json.dumps(payload, indent=2))
    return 0 if payload["finite"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
