#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dn_sca_tus.config import RunSpec
from dn_sca_tus.simulation.runner import run_model
from scripts.research.audit_sca_state_against_open_cn_data import extract_run


DEFAULT_OUTPUT = ROOT / "results/sca_state_hypothesis_v1"
CONTRACT_PATH = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json"
MODELS = (
    "mainline.normal",
    "research.sca_state_regularized_ataxia_v1",
    "research.sca_state_pause_prone_sca1_v1",
)
STATE_BY_MODEL = {
    "research.sca_state_regularized_ataxia_v1": "regularized_rhythmic_ataxia",
    "research.sca_state_pause_prone_sca1_v1": "pause_prone_sca1",
}
METRICS = ("firing_rate_hz", "cv2", "skewness", "isi_25_percent")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def direction_pass(delta: float, requirement: str) -> bool:
    if requirement == "increase":
        return delta > 0
    if requirement == "decrease":
        return delta < 0
    if requirement == "increase_or_no_decrease":
        return delta >= 0
    if requirement == "decrease_or_no_increase":
        return delta <= 0
    raise ValueError(f"Unsupported direction requirement: {requirement}")


def run_matrix(output_root: Path, seed_base: int, n_runs: int) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    runs = []
    for model_id in MODELS:
        result = run_model(
            RunSpec(
                model_id=model_id,
                output_dir=output_root / model_id.replace(".", "_"),
                n_runs=n_runs,
                seed_base=seed_base,
                dry_run=False,
            )
        )
        runs.append(
            {
                "model_id": model_id,
                "run_dir": result["run_dir"],
                "status": result["status"],
                "seed_base": seed_base,
                "n_runs": n_runs,
            }
        )
    manifest = {
        "schema_version": 1,
        "status": "completed" if all(row["status"] == "completed" for row in runs) else "failed",
        "seed_base": seed_base,
        "n_runs": n_runs,
        "models": list(MODELS),
        "contract_path": str(CONTRACT_PATH.relative_to(ROOT)),
        "runs": runs,
    }
    (output_root / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def analyze(output_root: Path) -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest_path = output_root / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = []
    source_hashes = {
        str(CONTRACT_PATH.relative_to(ROOT)): sha256(CONTRACT_PATH),
        str(manifest_path.relative_to(ROOT)): sha256(manifest_path),
    }
    expected_runs = int(manifest["n_runs"])
    for run in manifest["runs"]:
        model_id = run["model_id"]
        files = sorted((Path(run["run_dir"]) / "data/repeats").glob("*.h5"))
        if len(files) != expected_runs:
            raise ValueError(f"Expected {expected_runs} repeat files for {model_id}, found {len(files)}")
        for run_index, path in enumerate(files, 1):
            rows.extend(extract_run(path, model_id, run_index))
            source_hashes[str(path.relative_to(ROOT))] = sha256(path)
    cells = pd.DataFrame(rows)
    cells.to_csv(output_root / "cell_metrics.csv", index=False)
    run_summary = (
        cells.groupby(["condition", "run_index"])[list(METRICS)]
        .median()
        .reset_index()
        .rename(columns={"condition": "model_id"})
    )
    run_summary.to_csv(output_root / "run_summary.csv", index=False)
    normal = run_summary[run_summary.model_id == "mainline.normal"].set_index("run_index")
    paired_rows = []
    state_results = {}
    for model_id, state_id in STATE_BY_MODEL.items():
        state = run_summary[run_summary.model_id == model_id].set_index("run_index")
        merged = normal.join(state, lsuffix="_normal", rsuffix="_state", how="inner")
        if len(merged) != expected_runs:
            raise ValueError(f"Incomplete paired seeds for {model_id}")
        deltas = {}
        for metric in METRICS:
            values = merged[f"{metric}_state"] - merged[f"{metric}_normal"]
            delta = float(values.median())
            deltas[metric] = delta
            paired_rows.append(
                {
                    "state_id": state_id,
                    "model_id": model_id,
                    "metric": metric,
                    "paired_seed_count": expected_runs,
                    "normal_median": float(merged[f"{metric}_normal"].median()),
                    "state_median": float(merged[f"{metric}_state"].median()),
                    "paired_delta_median": delta,
                    "positive_fraction": float((values > 0).mean()),
                    "negative_fraction": float((values < 0).mean()),
                }
            )
        required = contract["states"][state_id]["required_directions_vs_normal"]
        checks = {
            metric: {
                "requirement": requirement,
                "paired_delta_median": deltas[metric],
                "passed": direction_pass(deltas[metric], requirement),
            }
            for metric, requirement in required.items()
        }
        passed = all(check["passed"] for check in checks.values())
        state_results[state_id] = {
            "model_id": model_id,
            "direction_checks": checks,
            "mapping_status": "retained_as_trend_hypothesis" if passed else "rejected_preregistered_mapping",
            "adaptive_retuning_allowed": False,
        }
    pd.DataFrame(paired_rows).to_csv(output_root / "paired_state_deltas.csv", index=False)
    payload = {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "status": "hypothesis_only_state_stratification_audit",
        "paired_seed_count": expected_runs,
        "population": "dn_excitatory_glutamatergic",
        "analysis_window_ms": [200.0, 1500.0],
        "state_results": state_results,
        "formal_sca_model_use_allowed": False,
        "sca_tus_efficacy_testing_allowed": False,
        "dn_tus_parameter_optimization_allowed": False,
        "decision": (
            "Retain only preregistered mappings whose direction checks pass. Rejected mappings require a new independently justified "
            "mechanism and preregistration, not post hoc parameter search."
        ),
        "source_hashes": source_hashes,
    }
    (output_root / "state_hypothesis_audit.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("run", "analyze"), required=True)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed-base", type=int, default=26073000)
    parser.add_argument("--n-runs", type=int, default=5)
    args = parser.parse_args()
    output_root = args.output_root.resolve()
    if args.phase == "run":
        run_matrix(output_root, args.seed_base, args.n_runs)
    payload = analyze(output_root)
    print(json.dumps({"output": str(output_root), "state_results": payload["state_results"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
