from __future__ import annotations

import itertools
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "assets/calibration/dn_tus/mechanistic"
OUTPUT = ROOT / "assets/calibration/dn_tus/mechanistic_v3"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    points = [
        {
            "pressure_kpa": pressure,
            "carrier_frequency_hz": 500000.0,
            "prf_hz": prf,
            "duty_cycle_fraction": duty,
            "pulse_width_ms": pulse,
            "train_duration_ms": duration,
        }
        for pressure, prf, duty, pulse, duration in itertools.product(
            (100.0, 300.0),
            (500.0, 1000.0),
            (0.1, 0.3),
            (0.1, 0.3),
            (250.0, 1500.0),
        )
    ]
    for source in sorted(SOURCE.glob("dn_*_channels.json")):
        payload = json.loads(source.read_text(encoding="utf-8"))
        payload["asset_id"] = payload["asset_id"].replace("-v1", "-v2-refined")
        payload["parameter_family_id"] = payload["parameter_family_id"].replace(
            "-v1", "-v2-refined"
        )
        payload["source_ids"] = [*payload["source_ids"], "TIER_C_PARAMETER_GRID_20260719"]
        payload["evidence_hull"]["points"] = points
        payload["claim_boundary"] = (
            "Hypothesis-only Cartesian parameter-support grid for spatial execution; "
            "not experimental evidence and forbidden for formal candidate calibration."
        )
        (OUTPUT / source.name).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
