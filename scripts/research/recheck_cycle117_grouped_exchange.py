"""Independent recheck for the current grouped DD/UD/DU/UU audit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
METRICS = ("firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction")
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    folder = args.folder if args.folder.is_absolute() else ROOT / args.folder
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    source = receipt["source_sha256"]
    source_checks = {path: digest(ROOT / path) == expected for path, expected in source.items()}
    rows = receipt["readouts"]
    checks = {
        "receipt_checks": all(receipt["checks"].values()),
        "source_hashes_current": all(source_checks.values()),
        "all_metrics_present": set(rows) == set(METRICS),
        "all_population_states_present": all(
            set(rows[m]["population_readouts"]) == {"DD", "UD", "DU", "UU"}
            and all(set(rows[m]["population_readouts"][s]) == set(POPS) for s in ("DD", "UD", "DU", "UU"))
            for m in METRICS
        ),
        "undefined_flags_explicit": all(
            isinstance(cell["undefined"], bool)
            for m in METRICS
            for state in ("DD", "UD", "DU", "UU")
            for cell in rows[m]["population_readouts"][state].values()
        ),
        "input_axis_distinct_but_delta_input_zero": all(
            rows[m]["input_comparison"]["identical_replay"] is False
            and float(rows[m]["delta_input"]) == 0.0
            for m in METRICS
        ),
        "global_boundary": receipt["global_boundary"] == {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        },
    }
    result = {
        "schema": "cycle117-grouped-exchange-independent-recheck/1",
        "source_checks": source_checks,
        "checks": checks,
        "passed": all(checks.values()),
        "evidence_level": "engineering",
        "interpretation": {
            "input_axis_is_distinct": True,
            "population_delta_input_is_zero_under_single_target_delivery": True,
            "mechanistic_attribution_allowed": False,
        },
        "claim_boundary": (
            "Synthetic grouped four-state recheck only. Distinct D/U replay metadata with zero population "
            "delta_input under the single-target fixture is a delivery-design limitation, not evidence that "
            "synaptic input has zero biological contribution."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    if not result["passed"]:
        raise RuntimeError(f"cycle-117 grouped exchange recheck failed: {checks}")
    (folder / "independent_recheck.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
