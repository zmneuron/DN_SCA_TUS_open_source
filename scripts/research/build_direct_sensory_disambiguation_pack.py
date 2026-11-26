#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.io import loadmat


ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = ROOT / "research/open_data_v4_disambiguation"
RAW_ROOT = DATA_ROOT / "raw"
DERIVED_ROOT = DATA_ROOT / "derived"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def bootstrap_ci(values: np.ndarray, seed: int = 26072901) -> tuple[float, float]:
    values = values[np.isfinite(values)]
    if values.size < 2:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(10000, values.size), replace=True).mean(axis=1)
    return float(np.quantile(samples, 0.025)), float(np.quantile(samples, 0.975))


def extract_trpc6_direct() -> tuple[pd.DataFrame, dict[str, Any]]:
    source = RAW_ROOT / "zenodo-trpc6-direct/Dataset S1.xlsx"
    raw = pd.read_excel(source, sheet_name="Fig. 4D", header=None)
    headers = [str(value).strip() for value in raw.iloc[2, 1:4]]
    rows = []
    for column_index, condition in enumerate(headers, start=1):
        values = pd.to_numeric(raw.iloc[3:, column_index], errors="coerce").dropna()
        for replicate_index, value in enumerate(values, start=1):
            rows.append(
                {
                    "dataset_id": "zenodo-14004997-trpc6",
                    "route": "direct_cellular",
                    "assay": "ultrasound_evoked_calcium_response",
                    "condition": condition,
                    "replicate_index": replicate_index,
                    "response_value": float(value),
                    "dn_transfer_allowed": False,
                }
            )
    frame = pd.DataFrame(rows)
    means = frame.groupby("condition")["response_value"].mean().to_dict()
    wt = float(means["WT"])
    ko = float(means["KO"])
    oe = float(means["OE"])
    attenuation = 1.0 - ko / wt if wt else float("nan")
    rescue = (oe - ko) / (wt - ko) if wt != ko else float("nan")
    summary = {
        "source_sha256": sha256_file(source),
        "wt_mean": wt,
        "trpc6_ko_mean": ko,
        "trpc6_rescue_mean": oe,
        "ko_attenuation_fraction": attenuation,
        "rescue_fraction_of_wt_gap": rescue,
        "direct_mechanism_supported": bool(np.isfinite(attenuation) and attenuation >= 0.5),
        "claim_boundary": "Cellular direct-mechanism evidence from non-DN preparations; no DN subtype amplitude transfer.",
    }
    return frame, summary


def _radboud_outcome(frame: pd.DataFrame) -> str:
    for candidate in (
        "p2p_sqrt_baseCor",
        "p2p_sqrt_condBaseCor",
        "p2p_sqrt",
        "p2p_APB_sqrt_condBaseCor",
        "p2p_APB_sqrt",
    ):
        if candidate in frame:
            return candidate
    raise ValueError("No supported MEP outcome column")


def extract_auditory_masking() -> tuple[pd.DataFrame, dict[str, Any]]:
    root = RAW_ROOT / "radboud-auditory-masking"
    files = {
        "I": root / "Experiment_I/data/Experiment_I_Dataset.xlsx",
        "II": root / "Experiment_II/data/Experiment_II_Dataset.xlsx",
        "IV": root / "Experiment_IV/data/Experiment_IV_Dataset.xlsx",
    }
    rows = []
    for experiment, path in files.items():
        frame = pd.read_excel(path, sheet_name=0)
        frame.columns = [str(column) for column in frame.columns]
        outcome = _radboud_outcome(frame)
        participant = "ParticipantCode"
        procedure = "procedure" if "procedure" in frame else "Procedure"
        masking = "masking" if "masking" in frame else "Masking"
        intensity = "intensity" if "intensity" in frame else "Intensity"
        frame[outcome] = pd.to_numeric(frame[outcome], errors="coerce")
        for participant_id, subject in frame.groupby(participant):
            baseline = subject[subject[procedure].astype(str).str.lower() == "baseline"][outcome].median()
            for (procedure_value, masking_value, intensity_value), group in subject.groupby(
                [procedure, masking, intensity], dropna=False
            ):
                median = float(group[outcome].median())
                route = {
                    "ac": "auditory_only",
                    "sham": "sham",
                    "baseline": "baseline",
                    "tus": "direct_enriched" if str(masking_value).lower() == "masked" else "mixed_direct_auditory",
                    "wm": "direct_enriched" if str(masking_value).lower() == "masked" else "mixed_direct_auditory",
                }.get(str(procedure_value).lower(), "unknown")
                rows.append(
                    {
                        "dataset_id": "radboud-jh6z-yh31",
                        "experiment": experiment,
                        "participant_id": str(participant_id),
                        "procedure": str(procedure_value),
                        "masking": str(masking_value),
                        "intensity": str(intensity_value),
                        "route": route,
                        "median_outcome": median,
                        "baseline_median": float(baseline) if np.isfinite(baseline) else float("nan"),
                        "baseline_centered_effect": median - baseline if np.isfinite(baseline) else float("nan"),
                        "dn_transfer_allowed": False,
                    }
                )
    result = pd.DataFrame(rows)
    tus = result[result["procedure"].str.lower().isin(["tus", "wm"])].copy()
    paired_rows = []
    for keys, group in tus.groupby(["experiment", "participant_id", "intensity"]):
        masked = group[group["masking"].str.lower() == "masked"]["baseline_centered_effect"]
        unmasked = group[group["masking"].str.lower() == "unmasked"]["baseline_centered_effect"]
        if masked.empty or unmasked.empty:
            continue
        paired_rows.append(float(unmasked.median() - masked.median()))
    auditory_components = np.asarray(paired_rows, dtype=float)
    ci = bootstrap_ci(auditory_components)
    summary = {
        "source_files": {str(path.relative_to(ROOT)): sha256_file(path) for path in files.values()},
        "participant_condition_rows": int(len(result)),
        "paired_unmasked_minus_masked_count": int(auditory_components.size),
        "mean_unmasked_minus_masked_effect": float(np.mean(auditory_components)),
        "ci95_unmasked_minus_masked": list(ci),
        "auditory_component_nonzero": bool(ci[0] > 0 or ci[1] < 0),
        "claim_boundary": "Human motor-cortex outcome and auditory controls; no DN or animal direct-mechanism transfer.",
    }
    return result, summary


def _baseline_correct(signal: np.ndarray) -> np.ndarray:
    signal = np.asarray(signal, dtype=float)
    return signal - np.mean(signal[..., :100], axis=-1, keepdims=True)


def auditory_projection_fraction(fep: np.ndarray, auditory_templates: np.ndarray) -> tuple[float, float, int]:
    target = np.asarray(fep, dtype=float).reshape(-1)
    target_norm_sq = float(np.dot(target, target))
    if target_norm_sq <= 0.0:
        return 0.0, 0.0, -1
    best_fraction = 0.0
    best_index = -1
    for index, template in enumerate(np.asarray(auditory_templates, dtype=float)):
        vector = template.reshape(-1)
        norm_sq = float(np.dot(vector, vector))
        if norm_sq <= 0.0:
            continue
        projection = float(np.dot(target, vector)) / norm_sq * vector
        fraction = float(np.dot(projection, projection)) / target_norm_sq
        if fraction > best_fraction:
            best_fraction = fraction
            best_index = index
    best_fraction = min(1.0, max(0.0, best_fraction))
    return best_fraction, 1.0 - best_fraction, best_index


def extract_somatosensory_auditory_projection() -> tuple[pd.DataFrame, dict[str, Any]]:
    root = RAW_ROOT / "harvard-somatosensory"
    aep_path = root / "all_AEP.mat"
    fep_path = root / "all_FEP.mat"
    aep = _baseline_correct(loadmat(aep_path)["all_sigs"])
    fep = _baseline_correct(loadmat(fep_path)["all_sigs"])
    rows = []
    pulse_labels = ["0.5_ms", "1.0_ms", "2.0_ms"]
    roi_labels = ["S1", "VPL"]
    for subject in range(8):
        auditory_delta = aep[subject, :, :3] - aep[subject, :, 3:4]
        for roi_index, roi in enumerate(roi_labels):
            for pulse_index, pulse in enumerate(pulse_labels):
                fep_delta = fep[subject, roi_index, pulse_index] - fep[subject, roi_index, 3]
                explained, residual, template_index = auditory_projection_fraction(
                    fep_delta,
                    auditory_delta[:, pulse_index],
                )
                rows.append(
                    {
                        "dataset_id": "harvard-dvn-380AEI",
                        "subject_id": subject + 1,
                        "target_roi": roi,
                        "pulse_duration": pulse,
                        "best_auditory_template": ["left", "right", "bilateral"][template_index],
                        "auditory_projection_fraction": explained,
                        "non_auditory_residual_fraction": residual,
                        "route": "somatosensory_target_with_auditory_template_control",
                        "dn_transfer_allowed": False,
                    }
                )
    frame = pd.DataFrame(rows)
    animal_like = frame.groupby(["subject_id", "target_roi"])[
        ["auditory_projection_fraction", "non_auditory_residual_fraction"]
    ].median().reset_index()
    residual = animal_like["non_auditory_residual_fraction"].to_numpy(dtype=float)
    ci = bootstrap_ci(residual)
    summary = {
        "source_files": {
            str(aep_path.relative_to(ROOT)): sha256_file(aep_path),
            str(fep_path.relative_to(ROOT)): sha256_file(fep_path),
        },
        "subject_roi_count": int(len(animal_like)),
        "median_auditory_projection_fraction": float(animal_like["auditory_projection_fraction"].median()),
        "median_non_auditory_residual_fraction": float(np.median(residual)),
        "ci95_non_auditory_residual_fraction": list(ci),
        "claim_boundary": "Human S1/VPL FEP residual after projection onto independent auditory evoked templates; not proof of peripheral somatosensory or DN-direct causality.",
    }
    return frame, summary


def main() -> int:
    DERIVED_ROOT.mkdir(parents=True, exist_ok=True)
    direct, direct_summary = extract_trpc6_direct()
    auditory, auditory_summary = extract_auditory_masking()
    projection, projection_summary = extract_somatosensory_auditory_projection()
    direct.to_csv(DERIVED_ROOT / "direct_trpc6_cellular_effects.csv", index=False)
    auditory.to_csv(DERIVED_ROOT / "auditory_masking_participant_effects.csv", index=False)
    projection.to_csv(DERIVED_ROOT / "somatosensory_auditory_projection.csv", index=False)
    gate = {
        "schema_version": 1,
        "status": "blocked_for_direct_dn_optimization",
        "direct_dn_optimization_allowed": False,
        "direct_cellular": direct_summary,
        "auditory_masking": auditory_summary,
        "somatosensory_auditory_projection": projection_summary,
        "formal_gaps": [
            "No DN_E, DN_I_local or DN_I_NO direct ultrasound recordings.",
            "No DN-focus versus auditory-matched versus somatosensory-matched animal matrix.",
            "No peripheral somatosensory-only control matched to the DN protocol.",
            "No skull-aware DN versus cochlea versus brainstem dose measurement.",
        ],
        "allowed_uses": [
            "Constrain qualitative mechanism ranking.",
            "Construct auditory and somatosensory competing-route priors.",
            "Design preregistered animal controls.",
        ],
        "forbidden_uses": [
            "Fit absolute DN subtype conductance amplitudes.",
            "Promote a direct-DN candidate.",
            "Treat human S1/VPL or non-DN cellular effects as DN subtype identity evidence.",
        ],
    }
    write_json(DERIVED_ROOT / "direct_sensory_disambiguation_gate.json", gate)
    write_json(
        DERIVED_ROOT / "source_registry.json",
        {
            "schema_version": 1,
            "sources": [
                {"id": "zenodo-14004997-trpc6", "doi": "10.5281/zenodo.14004997", "license": "CC-BY-4.0", "route": "direct_cellular"},
                {"id": "radboud-jh6z-yh31", "doi": "10.34973/jh6z-yh31", "license": "CC-BY-4.0", "route": "auditory_masking"},
                {"id": "harvard-dvn-380AEI", "doi": "10.7910/DVN/380AEI", "license": "CC0-1.0", "route": "somatosensory_target_and_auditory_control"},
            ],
            "unavailable_direct_sources": [
                {"id": "PMC13159160", "reason": "data available from corresponding author on reasonable request"},
                {"id": "OSF-4qsed", "reason": "public paper link found but API/download access returned HTTP 401 in this environment"},
            ],
        },
    )
    print(json.dumps(gate, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
