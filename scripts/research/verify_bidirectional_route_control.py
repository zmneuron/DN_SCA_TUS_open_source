"""Independent recheck for the synthetic bidirectional route receipt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


TARGETS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")


def verify(folder: Path) -> dict[str, object]:
    payload = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    probes = payload["probes"]
    excite = probes["excite"]
    inhibit = probes["inhibit"]
    e_req = excite["request"]
    i_req = inhibit["request"]
    e_active = excite["receipts"]["direct_lcn"]
    i_active = inhibit["receipts"]["direct_lcn"]
    e_sham = excite["receipts"]["sham"]
    i_sham = inhibit["receipts"]["sham"]
    checks = {
        "schema": payload["schema"] == "bidirectional-route-control-audit/1",
        "directions": e_req["request"]["mode"] == "excite" and i_req["request"]["mode"] == "inhibit",
        "targets": tuple(e_req["request"]["targets"]) == TARGETS == tuple(i_req["request"]["targets"]),
        "opposite": all(
            e_req["signed_current_pa"][target] == -i_req["signed_current_pa"][target]
            for target in TARGETS
        ),
        "same_clock": e_active["tus_active_time_fraction"] == i_active["tus_active_time_fraction"] == 0.5,
        "sham_zero": e_sham["tus_active_blocks"] == i_sham["tus_active_blocks"] == 0,
        "boundary": payload["real_samples"] == 0
        and payload["animal_count"] == 0
        and payload["biological_validation"] is False,
    }
    if not all(checks.values()):
        raise SystemExit(json.dumps(checks, ensure_ascii=False))
    result = {
        "schema": "bidirectional-route-control-independent-recheck/1",
        "source": "receipt.json",
        "checks": checks,
        "claim_boundary": "Signed-current and route-clock arithmetic only. No biological or acoustic calibration evidence.",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    (folder / "independent_recheck.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    verify(parser.parse_args().folder)
