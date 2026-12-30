from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from ..circuit import ReferenceNetwork
from ..config import load_yaml, resolve_relative


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_one(
    healthy: dict[str, Any],
    sca: dict[str, Any],
    tus: dict[str, Any],
    *,
    condition: str,
    seed: int,
    dt_ms: float,
    duration_ms: float,
    channel_mode: str = "both",
    tus_targets: tuple[str, ...] = ("DN_E", "DN_I_local", "DN_I_NO"),
) -> dict[str, Any]:
    network = ReferenceNetwork(
        healthy,
        sca,
        tus,
        condition=condition,
        seed=seed,
        dt_ms=dt_ms,
        duration_ms=duration_ms,
        tus_enabled=condition.endswith("TUS"),
        channel_mode=channel_mode,
        tus_targets=tus_targets,
    )
    result = network.run()
    return {
        "condition": result.condition,
        "seed": result.seed,
        "dt_ms": result.dt_ms,
        "duration_ms": result.duration_ms,
        "spike_counts": dict(result.spike_counts),
        "mean_rate_hz": dict(result.mean_rate_hz),
        "mean_voltage_mv": dict(result.mean_voltage_mv),
        "mean_tus_current_pa": dict(result.mean_tus_current_pa),
        "total_tus_cat_charge_pa_ms": dict(result.total_tus_cat_charge_pa_ms),
        "total_tus_k_charge_pa_ms": dict(result.total_tus_k_charge_pa_ms),
    }


def run_four_conditions(config_path: str | Path, output_path: str | Path | None = None) -> dict[str, Any]:
    experiment_path = Path(config_path).expanduser().resolve()
    experiment = load_yaml(experiment_path)
    healthy_path = resolve_relative(experiment_path, experiment["healthy_config"])
    sca_path = resolve_relative(experiment_path, experiment["sca_config"])
    tus_path = resolve_relative(experiment_path, experiment["tus_config"])
    healthy = load_yaml(healthy_path)
    sca = load_yaml(sca_path)
    tus = load_yaml(tus_path)
    conditions = list(experiment.get("conditions", []))
    expected = ["Healthy_sham", "Healthy_TUS", "SCA_sham", "SCA_TUS"]
    if conditions != expected:
        raise ValueError(f"four-condition order must be {expected}")
    seed = int(experiment["seed"])
    dt_ms = float(experiment["dt_ms"])
    duration_ms = float(experiment["duration_ms"])
    results = {
        condition: _run_one(
            healthy,
            sca,
            tus,
            condition=condition,
            seed=seed,
            dt_ms=dt_ms,
            duration_ms=duration_ms,
        )
        for condition in conditions
    }
    def delta(metric: str, state: str, population: str) -> float:
        return float(results[state][metric][population])
    populations = list(healthy["populations"])
    contrasts: dict[str, dict[str, float]] = {}
    for population in populations:
        h_sham = delta("mean_rate_hz", "Healthy_sham", population)
        h_tus = delta("mean_rate_hz", "Healthy_TUS", population)
        s_sham = delta("mean_rate_hz", "SCA_sham", population)
        s_tus = delta("mean_rate_hz", "SCA_TUS", population)
        contrasts[population] = {
            "disease_effect_sham_hz": s_sham - h_sham,
            "healthy_tus_effect_hz": h_tus - h_sham,
            "sca_tus_effect_hz": s_tus - s_sham,
            "state_dependent_delta_delta_hz": (s_tus - s_sham) - (h_tus - h_sham),
        }
    try:
        git_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=experiment_path.parents[2],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        git_commit = "unknown"
    try:
        isolated_git_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=experiment_path.parents[1],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        isolated_git_commit = "unknown"
    payload: dict[str, Any] = {
        "project": "DN_SCA_TUS",
        "run_type": "four_condition_reference_backend",
        "software_version": "0.1.0",
        "source_git_commit": git_commit,
        "isolated_git_commit": isolated_git_commit,
        "data_version": "data_manifest_v0.1_no_target_recordings",
        "units": {"voltage": "mV", "current": "pA", "conductance": "nS", "capacitance": "pF", "time": "ms", "pressure": "Pa"},
        "model_state": "engineering_reference_hypothesis_only",
        "config": {
            "experiments": str(experiment_path),
            "healthy": str(healthy_path),
            "sca": str(sca_path),
            "tus": str(tus_path),
            "sha256": {str(path.name): _sha256(path) for path in (experiment_path, healthy_path, sca_path, tus_path)},
            "snapshots": {
                "experiments": {key: value for key, value in experiment.items() if key != "_path"},
                "healthy": {key: value for key, value in healthy.items() if key != "_path"},
                "sca": {key: value for key, value in sca.items() if key != "_path"},
                "tus": {key: value for key, value in tus.items() if key != "_path"},
            },
        },
        "seed": seed,
        "matched_input_replay": bool(experiment.get("matched_input_replay", True)),
        "synthetic_opt_in": bool(experiment.get("synthetic_opt_in", False)),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "evidence_status": "engineering_only_hypothesis_only",
        "missing_evidence": [
            "target DN cell-type TUS voltage-clamp current-voltage data",
            "target DN multi-dose on/off recordings",
            "local in-situ acoustic pressure calibration",
            "held-out animal-level SCA and TUS recordings",
        ],
        "conditions": results,
        "contrasts": contrasts,
        "limitations": [
            "No direct DN-TUS target-cell calibration is available",
            "D-grade conductances are engineering placeholders and were not fitted to an outcome",
            "The reference backend does not claim action-potential waveform or animal-level validity",
        ],
    }
    if output_path is not None:
        out = Path(output_path).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return payload
