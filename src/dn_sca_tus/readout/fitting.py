from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Mapping

import numpy as np
from scipy.optimize import minimize

from ..assets import sha256_file
from .schema import (
    EVIDENCE_LEVELS,
    FEATURE_NAMES,
    DnMotorFeatures,
    EmgReadoutModel,
    FeatureDomain,
    GlmHead,
)


DATASET_COLUMNS = (
    "sample_id",
    "source_id",
    "source_url",
    "license_id",
    "species",
    "anatomical_region",
    "evidence_level",
    *FEATURE_NAMES,
    "emg_event",
    "emg_amplitude",
    "emg_latency_ms",
)
DEFAULT_OUTPUT_RANGES = {
    "event_probability": (1e-6, 1.0 - 1e-6),
    "amplitude": (1e-6, 1000.0),
    "latency_ms": (0.1, 5000.0),
}


class EmgDatasetError(ValueError):
    pass


def fit_open_emg_dataset(
    dataset_path: Path | str,
    *,
    model_id: str,
    output_ranges: Mapping[str, tuple[float, float]] | None = None,
    l2_penalty: float = 1e-4,
) -> EmgReadoutModel:
    path = Path(dataset_path).expanduser().resolve()
    rows = _load_rows(path)
    if len(rows) < len(FEATURE_NAMES) + 1:
        raise EmgDatasetError("At least five open-data rows are required")
    features = np.asarray([[float(row[name]) for name in FEATURE_NAMES] for row in rows], dtype=float)
    if not np.all(np.isfinite(features)):
        raise EmgDatasetError("DN_E feature columns must be finite")
    for values in features:
        DnMotorFeatures(*values).as_array()
    if np.linalg.matrix_rank(features[1:] - features[0]) < len(FEATURE_NAMES):
        raise EmgDatasetError("Open-data features must span a four-dimensional convex hull")
    events = np.asarray([float(row["emg_event"]) for row in rows], dtype=float)
    if not np.all(np.isin(events, [0.0, 1.0])) or np.unique(events).size != 2:
        raise EmgDatasetError("emg_event must contain both 0 and 1 outcomes")
    amplitudes = np.asarray([float(row["emg_amplitude"]) for row in rows], dtype=float)
    latencies = np.asarray([float(row["emg_latency_ms"]) for row in rows], dtype=float)
    event_rows = events == 1.0
    if np.count_nonzero(event_rows) < 2:
        raise EmgDatasetError("At least two EMG-event rows are required for amplitude and latency fits")
    if np.any(amplitudes[event_rows] <= 0) or np.any(latencies[event_rows] <= 0):
        raise EmgDatasetError("Event-row amplitude and latency values must be positive")
    evidence_values = {str(row["evidence_level"]) for row in rows}
    if not evidence_values <= EVIDENCE_LEVELS or len(evidence_values) != 1:
        raise EmgDatasetError("Dataset must contain one supported evidence_level")
    evidence_level = evidence_values.pop()
    status = {
        "hypothesis_only": "hypothesis_only",
        "regional_open_data": "research_only",
        "direct_open_data": "candidate_ready",
    }[evidence_level]
    mean = features.mean(axis=0)
    scale = features.std(axis=0)
    if np.any(scale <= 0):
        raise EmgDatasetError("Every DN_E feature must vary across the dataset")
    standardized = (features - mean) / scale
    event_parameters = _fit_logistic(standardized, events, l2_penalty)
    amplitude_parameters = np.linalg.lstsq(
        np.column_stack([np.ones(np.count_nonzero(event_rows)), standardized[event_rows]]),
        np.log(amplitudes[event_rows]),
        rcond=None,
    )[0]
    latency_parameters = np.linalg.lstsq(
        np.column_stack([np.ones(np.count_nonzero(event_rows)), standardized[event_rows]]),
        np.log(latencies[event_rows]),
        rcond=None,
    )[0]
    ranges = {**DEFAULT_OUTPUT_RANGES, **dict(output_ranges or {})}
    for name, bounds in ranges.items():
        if len(bounds) != 2 or not np.all(np.isfinite(bounds)) or bounds[0] >= bounds[1]:
            raise EmgDatasetError(f"Invalid output range for {name}")
    source_ids = tuple(sorted({str(row["source_id"]) for row in rows}))
    model = EmgReadoutModel(
        model_id=model_id,
        status=status,
        evidence_level=evidence_level,
        source_data_sha256=sha256_file(path),
        feature_mean=tuple(float(value) for value in mean),
        feature_scale=tuple(float(value) for value in scale),
        feature_domain=FeatureDomain(
            lower=tuple(float(value) for value in features.min(axis=0)),
            upper=tuple(float(value) for value in features.max(axis=0)),
            hull_points=tuple(tuple(float(value) for value in row) for row in features),
            require_convex_hull=True,
        ),
        event_head=_head("logit", event_parameters, ranges["event_probability"]),
        amplitude_head=_head("log", amplitude_parameters, ranges["amplitude"]),
        latency_head=_head("log", latency_parameters, ranges["latency_ms"]),
        source_ids=source_ids,
        metadata={
            "dataset_path": str(path),
            "sample_count": len(rows),
            "event_count": int(np.count_nonzero(event_rows)),
            "license_ids": sorted({str(row["license_id"]) for row in rows}),
            "species": sorted({str(row["species"]) for row in rows}),
            "anatomical_regions": sorted({str(row["anatomical_region"]) for row in rows}),
            "fit_method": "binomial_logit_plus_log_linear_conditional_heads",
            "feedback_to_network": False,
            "formal_candidate_eligible": evidence_level == "direct_open_data",
        },
    )
    model.validate()
    return model


def save_emg_readout_model(
    model: EmgReadoutModel,
    model_path: Path | str,
    manifest_path: Path | str,
) -> tuple[Path, Path]:
    output = Path(model_path).expanduser().resolve()
    manifest_output = Path(manifest_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(model.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "asset_type": "dn_e_to_emg_nonfeedback_glm",
        "model_id": model.model_id,
        "status": model.status,
        "evidence_level": model.evidence_level,
        "source_data_sha256": model.source_data_sha256,
        "sha256": sha256_file(output),
        "source_ids": list(model.source_ids),
        "formal_candidate_eligible": model.evidence_level == "direct_open_data",
    }
    manifest_output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output, manifest_output


def _load_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise EmgDatasetError(f"Open EMG dataset does not exist: {path}")
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = sorted(set(DATASET_COLUMNS) - set(reader.fieldnames or ()))
            if missing:
                raise EmgDatasetError("Open EMG dataset is missing columns: " + ", ".join(missing))
            rows = list(reader)
    except OSError as exc:
        raise EmgDatasetError(f"Cannot read open EMG dataset: {path}") from exc
    if not rows:
        raise EmgDatasetError("Open EMG dataset is empty")
    if any(not row["sample_id"].strip() or not row["source_id"].strip() for row in rows):
        raise EmgDatasetError("Every open-data row requires sample_id and source_id")
    required_text = ("source_url", "license_id", "species", "anatomical_region")
    if any(not row[name].strip() for row in rows for name in required_text):
        raise EmgDatasetError("Every open-data row requires URL, license, species, and anatomical region")
    forbidden_licenses = {"unknown", "none", "proprietary", "noassertion", "all rights reserved"}
    if any(row["license_id"].strip().lower() in forbidden_licenses for row in rows):
        raise EmgDatasetError("Open-data fitting requires an explicit reusable license")
    if len({row["sample_id"] for row in rows}) != len(rows):
        raise EmgDatasetError("Open EMG dataset sample_id values must be unique")
    return rows


def _fit_logistic(features: np.ndarray, outcomes: np.ndarray, l2_penalty: float) -> np.ndarray:
    design = np.column_stack([np.ones(features.shape[0]), features])

    def objective(parameters: np.ndarray) -> float:
        logits = design @ parameters
        likelihood = np.logaddexp(0.0, logits) - outcomes * logits
        return float(likelihood.sum() + l2_penalty * np.dot(parameters[1:], parameters[1:]))

    result = minimize(objective, np.zeros(design.shape[1]), method="BFGS")
    if not result.success and not np.isfinite(result.fun):
        raise EmgDatasetError(f"Binomial GLM fit failed: {result.message}")
    return np.asarray(result.x, dtype=float)


def _head(link: str, parameters: np.ndarray, output_range: tuple[float, float]) -> GlmHead:
    return GlmHead(
        link=link,
        intercept=float(parameters[0]),
        coefficients=tuple(float(value) for value in parameters[1:]),
        output_range=tuple(float(value) for value in output_range),
    )
