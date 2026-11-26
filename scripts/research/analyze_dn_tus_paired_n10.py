from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
RESULT_ROOT = ROOT / "research/dn_tus_mechanistic_results_20260717"
PAIRS = {
    "enhancement_direct": (
        "results/mechanistic_enhancement_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "during",
        1,
    ),
    "sensory_only": (
        "results/mechanistic_sensory_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "during",
        1,
    ),
    "enhancement_combined": (
        "results/mechanistic_combined_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "during",
        1,
    ),
    "suppression_tonic_gaba_direct": (
        "results/mechanistic_tonic_burnin_n10_20260717",
        "results/mechanistic_allofflong_burnin_n10_20260717",
        "during",
        -1,
    ),
    "biphasic_direct_during": (
        "results/mechanistic_biphasic_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "during",
        1,
    ),
    "biphasic_direct_post": (
        "results/mechanistic_biphasic_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "post",
        -1,
    ),
}


def load_rates(directory: Path) -> dict[str, dict[str, float]]:
    path = next(directory.glob("*/metrics/dn_tus_effects.csv"))
    output = {}
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["population"] != "dn_excitatory_glutamatergic":
            continue
        output[row["file"]] = {
            "during": float(row["during_rate_hz"]),
            "post": float(row["post_rate_hz"]),
            "pre": float(row["pre_rate_hz"]),
        }
    return output


def bootstrap_ci(values: np.ndarray, seed: int = 26071700) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(20000, len(values)), replace=True).mean(axis=1)
    return tuple(np.quantile(samples, [0.025, 0.975]).tolist())


def main() -> int:
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    seed_rows = []
    summary_rows = []
    for condition, (run_rel, control_rel, window, direction) in PAIRS.items():
        run = load_rates(ROOT / run_rel)
        control = load_rates(ROOT / control_rel)
        run_keys = sorted(run)
        control_keys = sorted(control)
        if len(run_keys) != 10 or len(control_keys) != 10:
            raise RuntimeError(f"{condition} does not contain paired n=10")
        effects = []
        for index, (run_key, control_key) in enumerate(zip(run_keys, control_keys, strict=True), 1):
            effect = run[run_key][window] - control[control_key][window]
            effects.append(effect)
            seed_rows.append(
                {
                    "condition": condition,
                    "seed_index": index,
                    "window": window,
                    "run_file": run_key,
                    "control_file": control_key,
                    "paired_effect_hz": effect,
                    "expected_sign": direction,
                    "direction_pass": direction * effect > 0,
                }
            )
        values = np.asarray(effects)
        lower, upper = bootstrap_ci(values)
        consistent = int(np.sum(direction * values > 0))
        summary_rows.append(
            {
                "condition": condition,
                "window": window,
                "run_count": len(values),
                "mean_effect_hz": float(np.mean(values)),
                "median_effect_hz": float(np.median(values)),
                "ci95_lower_hz": lower,
                "ci95_upper_hz": upper,
                "direction_consistent_runs": consistent,
                "direction_consistency_fraction": consistent / len(values),
                "direction_gate_pass": consistent >= 9,
                "ci_gate_pass": lower > 0 if direction > 0 else upper < 0,
            }
        )
    for path, rows in (
        (RESULT_ROOT / "paired_n10_seed_effects.csv", seed_rows),
        (RESULT_ROOT / "paired_n10_summary.csv", summary_rows),
    ):
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    all_pass = all(row["direction_gate_pass"] and row["ci_gate_pass"] for row in summary_rows)
    payload = {
        "schema_version": 1,
        "as_of_date": "2026-07-17",
        "status": "passed" if all_pass else "failed",
        "passed": all_pass,
        "paired_n10_complete": True,
        "burn_in_ms": 1000.0,
        "baseline_sources_extended_to_protocol_end": True,
        "recording_mode": "spike_only",
        "conditions": summary_rows,
    }
    (RESULT_ROOT / "paired_n10_report.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    gate = {
        "schema_version": 1,
        "status": payload["status"],
        "passed": payload["passed"],
        "source_report": str(RESULT_ROOT / "paired_n10_report.json"),
    }
    gate_path = ROOT / "research/dn_tus_mechanistic_validation/paired_n10_gate.json"
    gate_path.write_text(json.dumps(gate, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
