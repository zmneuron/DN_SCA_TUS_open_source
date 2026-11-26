#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dn_sca_tus.analysis import analyze_run
from dn_sca_tus.config import RunSpec
from dn_sca_tus.simulation import run_model


CONTRACT = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_contract.json"
DEFAULT_OUTPUT = ROOT / "results/pc_dn_source_silencing_v1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_and_verify_contract() -> dict[str, Any]:
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if payload.get("status") != "frozen_before_intervention_execution":
        raise ValueError("source-silencing contract is not frozen")
    for relative_path, expected_hash in payload["source_hashes"].items():
        path = ROOT / relative_path
        if sha256(path) != expected_hash:
            raise ValueError(f"frozen source hash mismatch: {relative_path}")
    return payload


def run(output_root: Path) -> dict[str, Any]:
    contract = load_and_verify_contract()
    execution = contract["execution"]
    condition = contract["paired_conditions"]["source_silenced"]
    result = run_model(
        RunSpec(
            model_id=condition["model_id"],
            output_dir=output_root,
            n_runs=int(execution["paired_seed_count"]),
            seed_base=int(execution["seed_base"]),
            stimulation_config=ROOT / execution["stimulation_config"],
        )
    )
    run_dir = Path(result["run_dir"])
    analyze_run(run_dir)
    worker = json.loads((run_dir / "worker_config.json").read_text(encoding="utf-8"))
    override = worker.get("sim_param_overrides", {})
    expected_override = {
        condition["only_allowed_sim_param_override"]: float(condition["pc_to_dn_e_weight"])
    }
    checks = {
        "model_id_matches": worker.get("module_name") == condition["model_id"],
        "seed_base_matches": int(worker.get("seed_base")) == int(execution["seed_base"]),
        "run_count_matches": int(worker.get("n_runs")) == int(execution["paired_seed_count"]),
        "duration_matches": float(worker.get("sim_duration")) == float(execution["simulation_duration_ms"]),
        "protocol_matches": Path(worker.get("dn_tus_protocol_path", "")).resolve() == (ROOT / execution["stimulation_config"]).resolve(),
        "only_expected_override": override == expected_override,
        "tus_all_off": not worker.get("mechanistic_network_ablation_overrides") and "all-off" in worker.get("dn_tus_protocol_id", ""),
    }
    manifest = {
        "schema_version": 1,
        "status": "completed_and_readback_verified" if all(checks.values()) else "completed_readback_failed",
        "contract": str(CONTRACT.relative_to(ROOT)),
        "contract_sha256": sha256(CONTRACT),
        "run_dir": str(run_dir),
        "checks": checks,
        "sim_param_overrides": override,
        "worker_config_sha256": sha256(run_dir / "worker_config.json"),
        "repeat_files": [
            {"path": str(path), "sha256": sha256(path)}
            for path in sorted((run_dir / "data/repeats").glob("*.h5"))
        ],
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "source_silencing_run_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = run(args.output_root.resolve())
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["status"] == "completed_and_readback_verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
