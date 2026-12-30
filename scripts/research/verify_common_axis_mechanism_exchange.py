"""Independently recheck the four-state closure in a mechanism receipt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def verify(folder: Path) -> dict[str, object]:
    payload = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    result = payload["result"]
    readouts = result["readouts"]
    checks = {
        "states": set(readouts) == {"DD", "UD", "DU", "UU"},
        "input_axis": readouts["DD"] == readouts["UD"],
        "intrinsic_axis": readouts["DD"] != readouts["DU"],
        "closure": result["delta_total"] == result["delta_input"] + result["delta_intrinsic"] + result["interaction"],
        "paired_receptors": payload["paired_axis"]["receptors"] == ["EPSC", "IPSC"],
        "boundary": payload["real_samples"] == 0 and payload["animal_count"] == 0,
    }
    if not all(checks.values()):
        raise SystemExit(json.dumps(checks, ensure_ascii=False))
    output = {
        "schema": "common-axis-mechanism-exchange-independent-recheck/1",
        "source": "receipt.json",
        "checks": checks,
        "claim_boundary": "Arithmetic and input-axis consistency only; no biological evidence.",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    (folder / "independent_recheck.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(output, ensure_ascii=False))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    verify(parser.parse_args().folder)

