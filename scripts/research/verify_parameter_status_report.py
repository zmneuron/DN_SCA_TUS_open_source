"""Independent consistency check for the parameter-status report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def verify(folder: Path) -> dict[str, object]:
    payload = json.loads((folder / "parameter_status.json").read_text(encoding="utf-8"))
    rows = payload["parameter_rows"]
    names = [row["parameter"] for row in rows]
    expected = [
        "pc_effective_inhibition_factor", "lat_e_intrinsic_bias_factor",
        "local_inhibition_weight_factor", "pc_short_term_depression", "tus_signed_current_pa",
    ]
    checks = {
        "row_names": names == expected,
        "pc_factor": rows[0]["candidate"] == 0.80 and rows[0]["predeclared_domain"] == "0–1",
        "intrinsic_factor": rows[1]["candidate"] == 0.90,
        "local_factor": rows[2]["candidate"] == 1.10,
        "short_term": rows[3]["candidate"]["release_probability"] == 0.5
        and rows[3]["candidate"]["recovery_tau_ms"] == 50.0,
        "tus_signed": rows[4]["candidate"] == {"Lat_E_L": -10.0, "Lat_I_local_L": 4.0, "Lat_I_NO_L": 2.0},
        "tus_signed_domain_is_explicit": (
            rows[4]["predeclared_domain"]
            == "signed pA rows; magnitude >=0, sign explicit per cell type; synthetic-only"
        ),
        "passing_candidate": payload["range_probe_passing_candidates"] == ["anchor_080_090_110"],
        "boundary": payload["real_samples"] == 0 and payload["animal_count"] == 0
        and payload["biological_validation"] is False,
    }
    if not all(checks.values()):
        raise SystemExit(json.dumps(checks, ensure_ascii=False))
    result = {
        "schema": "pc-lcn-parameter-status-independent-recheck/1",
        "source": "parameter_status.json",
        "checks": checks,
        "passed": all(checks.values()),
        "claim_boundary": "Consistency recheck only; no biological evidence.",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    (folder / "independent_recheck.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    verify(parser.parse_args().folder)

