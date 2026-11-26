#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
RESULT_ROOT = ROOT / "results/sca_state_audit_v1"
CONSTRAINT_PATH = ROOT / "research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cell_metrics(times_ms: np.ndarray, start_ms: float, stop_ms: float) -> dict[str, float]:
    times = np.sort(np.asarray(times_ms, dtype=float))
    times = times[(times >= start_ms) & (times < stop_ms)]
    duration_s = (stop_ms - start_ms) / 1000.0
    isi = np.diff(times)
    if isi.size == 0:
        return {"firing_rate_hz": float(times.size / duration_s), "cv2": float("nan"), "skewness": float("nan"), "isi_25_percent": float("nan")}
    adjacent_sum = isi[1:] + isi[:-1]
    cv2_values = 2.0 * np.abs(isi[1:] - isi[:-1]) / adjacent_sum
    inverse = 1000.0 / isi
    centered = inverse - np.mean(inverse)
    std = np.std(inverse)
    skewness = float(np.mean(centered**3) / std**3) if std > 0 else 0.0
    return {
        "firing_rate_hz": float(times.size / duration_s),
        "cv2": float(np.mean(cv2_values)) if cv2_values.size else float("nan"),
        "skewness": skewness,
        "isi_25_percent": float(100.0 * np.mean(isi > 25.0)),
    }


def extract_run(path: Path, condition: str, run_index: int) -> list[dict[str, Any]]:
    with h5py.File(path, "r") as handle:
        candidates = [
            group
            for name, group in handle["recorders"].items()
            if "dn_excitatory_glutamatergic" in name.lower() and "spike_recorder" in name.lower()
        ]
        if len(candidates) != 1:
            raise ValueError(f"expected one DN_E spike recorder in {path}")
        group = candidates[0]
        times = np.asarray(group["times"], dtype=float)
        senders = np.asarray(group["senders"])
    rows = []
    for sender in np.unique(senders):
        rows.append(
            {
                "condition": condition,
                "run_index": run_index,
                "cell_id": int(sender),
                **cell_metrics(times[senders == sender], 200.0, 1500.0),
            }
        )
    return rows


def build_audit() -> dict[str, Any]:
    if not CONSTRAINT_PATH.is_file():
        raise FileNotFoundError(CONSTRAINT_PATH)
    constraints = json.loads(CONSTRAINT_PATH.read_text(encoding="utf-8"))
    rows = []
    source_hashes = {str(CONSTRAINT_PATH.relative_to(ROOT)): sha256(CONSTRAINT_PATH)}
    for condition, filename in (("normal", "normal__run*.h5"), ("sca", "sca__run*.h5")):
        run_dirs = sorted((RESULT_ROOT / condition).glob("*-mainline-*"))
        if len(run_dirs) != 1:
            raise ValueError(f"expected one run directory for {condition}")
        files = sorted((run_dirs[0] / "data/repeats").glob(filename))
        if len(files) != 5:
            raise ValueError(f"expected five paired files for {condition}")
        for index, path in enumerate(files, 1):
            rows.extend(extract_run(path, condition, index))
            source_hashes[str(path.relative_to(ROOT))] = sha256(path)
    cells = pd.DataFrame(rows)
    cells.to_csv(RESULT_ROOT / "sca_state_cell_metrics.csv", index=False)
    run_summary = (
        cells.groupby(["condition", "run_index"])[["firing_rate_hz", "cv2", "skewness", "isi_25_percent"]]
        .median()
        .reset_index()
    )
    run_summary.to_csv(RESULT_ROOT / "sca_state_run_summary.csv", index=False)
    paired = run_summary.pivot(index="run_index", columns="condition")
    paired_rows = []
    for metric in ("firing_rate_hz", "cv2", "skewness", "isi_25_percent"):
        differences = paired[metric]["sca"] - paired[metric]["normal"]
        paired_rows.append(
            {
                "metric": metric,
                "paired_seed_count": int(len(differences)),
                "normal_median": float(run_summary.loc[run_summary.condition == "normal", metric].median()),
                "sca_median": float(run_summary.loc[run_summary.condition == "sca", metric].median()),
                "paired_delta_median": float(differences.median()),
                "direction_consistency_fraction": float(max(np.mean(differences > 0), np.mean(differences < 0))),
            }
        )
    paired_frame = pd.DataFrame(paired_rows)
    paired_frame.to_csv(RESULT_ROOT / "sca_state_paired_deltas.csv", index=False)
    delta = {row["metric"]: row["paired_delta_median"] for row in paired_rows}

    matches_nondegenerative = delta["cv2"] < 0 and delta["skewness"] < 0
    matches_sca1_pause = delta["isi_25_percent"] > 0
    rate_only = abs(delta["firing_rate_hz"]) > 0 and not (matches_nondegenerative or matches_sca1_pause)
    if matches_nondegenerative and matches_sca1_pause:
        classification = "mixed_ataxia_signature_not_specific_to_one_open_disease_state"
    elif matches_nondegenerative:
        classification = "closer_to_nondegenerative_regularized_ataxia_signature"
    elif matches_sca1_pause:
        classification = "closer_to_sca1_pause_prone_signature"
    elif rate_only:
        classification = "rate_only_sca_abstraction_inconsistent_with_open_cn_signatures"
    else:
        classification = "no_clear_open_disease_signature_match"

    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "model_id": "mainline.sca",
        "status": "research_state_audit_not_formal_sca_validation",
        "paired_seed_count": 5,
        "analysis_window_ms": [200.0, 1500.0],
        "population": "dn_excitatory_glutamatergic",
        "paired_metric_summary": paired_rows,
        "open_data_signature_checks": {
            "nondegenerative_atxia_regularization_direction": matches_nondegenerative,
            "sca1_pause_prone_direction": matches_sca1_pause,
            "rate_only_abstraction": rate_only,
        },
        "classification": classification,
        "formal_sca_model_use_allowed": False,
        "sca_tus_efficacy_testing_allowed": False,
        "decision": (
            "Do not use the historical SCA scaffold for formal state-dependent TUS efficacy. "
            "Build separate frozen disease-state hypotheses for regularized/rhythmic ataxia and pause-prone SCA1, then validate each against animal-level data."
        ),
        "source_hashes": source_hashes,
    }


def main() -> int:
    payload = build_audit()
    output = RESULT_ROOT / "sca_state_open_data_audit.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "classification": payload["classification"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
