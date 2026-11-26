from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "research/dn_tus_mechanistic_results_20260717"
CONDITIONS = {
    "fast_enhancement": (
        "results/mechanistic_enhancement_burnin_n10_20260717",
        "results/mechanistic_fastoff_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "during",
    ),
    "tonic_gaba_suppression": (
        "results/mechanistic_tonic_burnin_n10_20260717",
        "results/mechanistic_gabaoff_burnin_n10_20260717",
        "results/mechanistic_allofflong_burnin_n10_20260717",
        "during",
    ),
    "biphasic_post_ahp": (
        "results/mechanistic_biphasic_burnin_n10_20260717",
        "results/mechanistic_ahpoff_burnin_n10_20260717",
        "results/mechanistic_allofflow_burnin_n10_20260717",
        "post",
    ),
}


def rates(relative: str, window: str) -> np.ndarray:
    path = next((ROOT / relative).glob("*/metrics/dn_tus_effects.csv"))
    output = []
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["population"] == "dn_excitatory_glutamatergic":
            output.append(float(row[f"{window}_rate_hz"]))
    if len(output) != 10:
        raise RuntimeError(f"Expected 10 DN_E rows in {path}")
    return np.asarray(output)


def main() -> int:
    rows = []
    for mechanism, (full_dir, ablation_dir, control_dir, window) in CONDITIONS.items():
        full = rates(full_dir, window)
        ablation = rates(ablation_dir, window)
        control = rates(control_dir, window)
        full_effect = full - control
        ablated_effect = ablation - control
        full_magnitude = abs(float(np.mean(full_effect)))
        ablated_magnitude = abs(float(np.mean(ablated_effect)))
        reduction = 1.0 - ablated_magnitude / full_magnitude if full_magnitude else 0.0
        rows.append(
            {
                "mechanism": mechanism,
                "window": window,
                "full_mean_effect_hz": float(np.mean(full_effect)),
                "ablated_mean_effect_hz": float(np.mean(ablated_effect)),
                "effect_reduction_fraction": reduction,
                "reduction_gate_pass": reduction >= 0.5,
                "paired_seed_count": 10,
            }
        )
    table = OUT / "mechanism_ablation_summary.csv"
    with table.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    passed = all(row["reduction_gate_pass"] for row in rows)
    payload = {"schema_version": 1, "status": "passed" if passed else "failed", "passed": passed, "conditions": rows}
    (OUT / "mechanism_ablation_report.json").write_text(json.dumps(payload, indent=2) + "\n")
    gate = {"schema_version": 1, "status": payload["status"], "passed": passed, "source_report": str(OUT / "mechanism_ablation_report.json")}
    (ROOT / "research/dn_tus_mechanistic_validation/mechanism_ablations_gate.json").write_text(json.dumps(gate, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
