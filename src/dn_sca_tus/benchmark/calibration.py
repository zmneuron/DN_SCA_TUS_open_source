from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path
from typing import Callable, Mapping

import numpy as np
import yaml
from scipy.optimize import differential_evolution, least_squares

from ..paths import package_root
from .metrics import interval_loss
from ..assets import sha256_file


def calibrate_observed_protocol(
    *, stage: str, output_dir: Path, parameter_bounds: Mapping[str, tuple[float, float]],
    target_asset: Path, evaluate: Callable[[Mapping[str, float]], dict],
    max_evaluations: int = 64, seed: int = 26050800,
) -> dict:
    """Bounded search whose objective must contain hash-verified raw responses.

    Targets must be frozen training observations. A returned candidate still
    requires independent validation; target membership is not a physiology gate.
    """
    target = json.loads(target_asset.read_text())
    if target.get("validation_role") != "training" or not target.get("source_ids") or not target.get("observables"):
        raise ValueError("Source-qualified training observables are required")
    if max_evaluations < 1 or not parameter_bounds:
        raise ValueError("A positive evaluation budget and named parameter bounds are required")
    for bounds in [*parameter_bounds.values(), *target["observables"].values()]:
        if len(bounds) != 2 or not np.isfinite(bounds).all() or bounds[0] >= bounds[1]:
            raise ValueError("Finite increasing bounds are required")
    names=list(parameter_bounds); cache={}; failures=[]; failed_keys=set()
    class BudgetReached(Exception): pass
    def objective(vector):
        key=tuple(float(x) for x in vector)
        if key in cache: return cache[key]["loss"]
        if key in failed_keys: return float("inf")
        if len(cache)+len(failures) >= max_evaluations: raise BudgetReached()
        parameters=dict(zip(names,key))
        try:
            observed=evaluate(parameters)
            raw=Path(observed["raw_response"])
            if not raw.is_file() or sha256_file(raw)!=observed["raw_sha256"]:
                raise ValueError("Evaluator did not provide a matching raw response asset")
            if observed.get("response_origin") != "simulated_postsynaptic_or_intrinsic_response":
                raise ValueError("A synthetic parameter-vector objective is not an observed response")
            metrics={key:float(observed["metrics"][key]) for key in target["observables"]}
            if not all(np.isfinite(value) for value in metrics.values()):
                raise ValueError("Non-finite observed metric")
            loss=sum(interval_loss(metrics[name],*bounds) for name,bounds in target["observables"].items())
            archived=output_dir/"raw"/(observed["raw_sha256"]+raw.suffix)
            archived.parent.mkdir(parents=True,exist_ok=True)
            if not archived.exists(): shutil.copy2(raw,archived)
            cache[key]={"parameters":parameters,"loss":loss,"metrics":metrics,
                        "raw_response":str(archived.resolve()),"raw_sha256":observed["raw_sha256"]}
            return loss
        except Exception as exc:
            failed_keys.add(key)
            failures.append({"parameters":parameters,"error":str(exc)})
            return float("inf")
    output_dir=output_dir.expanduser().resolve();output_dir.mkdir(parents=True,exist_ok=True)
    budget_exhausted=False
    try:
        differential_evolution(objective,list(parameter_bounds.values()),seed=seed,
                               maxiter=max_evaluations,popsize=4,polish=False)
    except BudgetReached:
        budget_exhausted=True
    candidates=sorted(cache.values(),key=lambda row:row["loss"])
    payload={"stage":stage,"status":"candidate_only" if candidates else "failed_no_observed_candidate",
             "objective_kind":"observed_protocol_outputs","target_asset":str(target_asset.resolve()),
             "target_sha256":sha256_file(target_asset),"candidates":candidates,"failures":failures,
             "evaluation_count":len(cache)+len(failures),"maximum_evaluations":max_evaluations,
             "budget_exhausted":budget_exhausted,"physiology_validation":"not_evaluated"}
    (output_dir/f"{stage}_observed_calibration.json").write_text(json.dumps(payload,indent=2)+'\n')
    return payload


def calibrate_normal_v2(stage: str, output_dir: Path, *, seed: int = 26050800, maxiter: int = 5) -> dict:
    if stage not in {"intrinsic", "synapse", "network"}:
        raise ValueError(f"Unknown normal-v2 calibration stage: {stage}")
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if stage in {"synapse", "network"}:
        payload={"stage":stage,"status":"blocked_missing_observed_objective",
                 "boundary":"Use calibrate_observed_protocol with a real simulation evaluator and source-qualified training targets; parameter positions are not observations."}
        (output_dir/f"normal_v2_{stage}_calibration_manifest.json").write_text(json.dumps(payload,indent=2)+'\n')
        return payload
    root = package_root()
    parameter_payload = json.loads((root / "models/mainline/normal_v2_parameters.json").read_text(encoding="utf-8"))
    benchmark = yaml.safe_load((root / "models/mainline/normal_v2_benchmarks.yaml").read_text(encoding="utf-8"))
    if stage == "intrinsic":
        names = ["I_e__io", "cell__io__V_th", "cell__io__lambda_0"]
        bounds = [(350.0, 700.0), (-45.0, -36.0), (0.05, 1.2)]
        targets = [(0.1, 3.0), (0.0, 0.0), (0.0, 0.0)]

        def evaluate_io(vector):
            from .protocols import _single_cell

            baseline = _single_cell("io", 0.0, 3000.0, 500.0, overrides={"I_e": float(vector[0]), "V_th": float(vector[1]), "lambda_0": float(vector[2])})
            high = _single_cell("io", 50.0, 3000.0, 500.0, overrides={"I_e": float(vector[0]), "V_th": float(vector[1]), "lambda_0": float(vector[2])})
            return baseline["rate_hz"], high["rate_hz"]

        def io_loss(vector):
            baseline, high = evaluate_io(vector)
            return interval_loss(baseline, 0.1, 3.0) + interval_loss(high, 5.0, 40.0)

        result = differential_evolution(io_loss, bounds, seed=seed, maxiter=maxiter, popsize=4, polish=False)
        local = least_squares(
            lambda x: [evaluate_io(x)[0] - 1.5, max(0.0, 10.0 - evaluate_io(x)[1]) / 10.0],
            result.x,
            bounds=np.asarray(bounds).T,
        )
        rng = np.random.default_rng(seed)
        candidates = []
        for rank in range(20):
            vector = np.clip(local.x + rng.normal(0.0, [5.0, 0.1, 0.03], 3), np.asarray(bounds)[:, 0], np.asarray(bounds)[:, 1])
            baseline, high = evaluate_io(vector)
            candidates.append({"rank": rank + 1, "loss": io_loss(vector), "baseline_rate_hz": baseline, "high_drive_rate_hz": high, **dict(zip(names, vector))})
        candidates.sort(key=lambda row: row["loss"])
    path = output_dir / f"normal_v2_{stage}_calibration_candidates.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(candidates[0]))
        writer.writeheader()
        writer.writerows(candidates)
    manifest = {
        "model_id": "mainline.normal_v2_candidate",
        "stage": stage,
        "cell_types": ["io"],
        "target_kind": "legacy_engineering_guardrails",
        "physiology_validation": "not_evaluated",
        "optimizer": ["scipy.differential_evolution", "scipy.least_squares"],
        "status": "candidate_only",
        "output": str(path),
        "boundary": "Candidates require the corresponding biological protocol before network use.",
    }
    manifest_path = output_dir / f"normal_v2_{stage}_calibration_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**manifest, "manifest": str(manifest_path)}
