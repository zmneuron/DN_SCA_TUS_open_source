from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np
from scipy.optimize import linprog


FEATURE_NAMES = (
    "dn_e_rate_hz",
    "dn_e_burst_fraction",
    "dn_e_locking_value",
    "dn_e_rebound_peak_hz",
)
OUTPUT_NAMES = ("event_probability", "amplitude", "latency_ms")
EVIDENCE_LEVELS = {"direct_open_data", "regional_open_data", "hypothesis_only"}
MODEL_STATUSES = {"validated", "candidate_ready", "research_only", "hypothesis_only"}


class EmgReadoutError(ValueError):
    pass


class FeatureOutOfDomainError(EmgReadoutError):
    pass


class OutputOutOfRangeError(EmgReadoutError):
    pass


@dataclass(frozen=True)
class DnMotorFeatures:
    dn_e_rate_hz: float
    dn_e_burst_fraction: float
    dn_e_locking_value: float
    dn_e_rebound_peak_hz: float

    def as_array(self) -> np.ndarray:
        values = np.asarray(
            [
                self.dn_e_rate_hz,
                self.dn_e_burst_fraction,
                self.dn_e_locking_value,
                self.dn_e_rebound_peak_hz,
            ],
            dtype=float,
        )
        if not np.all(np.isfinite(values)):
            raise EmgReadoutError("DN_E readout features must be finite")
        if self.dn_e_rate_hz < 0 or self.dn_e_rebound_peak_hz < 0:
            raise EmgReadoutError("DN_E rate and rebound features must be non-negative")
        for name, value in (
            ("dn_e_burst_fraction", self.dn_e_burst_fraction),
            ("dn_e_locking_value", self.dn_e_locking_value),
        ):
            if not 0.0 <= value <= 1.0:
                raise EmgReadoutError(f"{name} must be within [0, 1]")
        return values


@dataclass(frozen=True)
class EmgPrediction:
    event_probability: float
    amplitude: float
    latency_ms: float
    evidence_level: str
    model_id: str


@dataclass(frozen=True)
class FeatureDomain:
    lower: tuple[float, ...]
    upper: tuple[float, ...]
    hull_points: tuple[tuple[float, ...], ...] = ()
    require_convex_hull: bool = False
    tolerance: float = 1e-8

    def validate(self) -> None:
        lower = np.asarray(self.lower, dtype=float)
        upper = np.asarray(self.upper, dtype=float)
        if lower.shape != (len(FEATURE_NAMES),) or upper.shape != lower.shape:
            raise EmgReadoutError("Feature domain bounds must match the four DN_E features")
        if not np.all(np.isfinite(lower)) or not np.all(np.isfinite(upper)):
            raise EmgReadoutError("Feature domain bounds must be finite")
        if np.any(lower >= upper):
            raise EmgReadoutError("Feature domain lower bounds must be below upper bounds")
        if self.require_convex_hull and len(self.hull_points) < len(FEATURE_NAMES) + 1:
            raise EmgReadoutError("Convex-hull validation requires at least five training points")
        for point in self.hull_points:
            if len(point) != len(FEATURE_NAMES) or not np.all(np.isfinite(point)):
                raise EmgReadoutError("Invalid feature-domain hull point")

    def contains(self, values: np.ndarray) -> bool:
        self.validate()
        lower = np.asarray(self.lower, dtype=float)
        upper = np.asarray(self.upper, dtype=float)
        if np.any(values < lower - self.tolerance) or np.any(values > upper + self.tolerance):
            return False
        if not self.require_convex_hull:
            return True
        points = np.asarray(self.hull_points, dtype=float)
        if np.linalg.matrix_rank(points[1:] - points[0]) < len(FEATURE_NAMES):
            raise EmgReadoutError("Training feature points do not span a four-dimensional hull")
        result = linprog(
            np.zeros(points.shape[0], dtype=float),
            A_eq=np.vstack([points.T, np.ones(points.shape[0])]),
            b_eq=np.concatenate([values, [1.0]]),
            bounds=[(0.0, None)] * points.shape[0],
            method="highs",
        )
        return bool(result.success)


@dataclass(frozen=True)
class GlmHead:
    link: str
    intercept: float
    coefficients: tuple[float, ...]
    output_range: tuple[float, float]

    def validate(self) -> None:
        if self.link not in {"logit", "log"}:
            raise EmgReadoutError(f"Unsupported GLM link: {self.link}")
        if len(self.coefficients) != len(FEATURE_NAMES):
            raise EmgReadoutError("GLM coefficients must match the four DN_E features")
        values = np.asarray((self.intercept, *self.coefficients, *self.output_range), dtype=float)
        if not np.all(np.isfinite(values)):
            raise EmgReadoutError("GLM parameters must be finite")
        if self.output_range[0] >= self.output_range[1]:
            raise EmgReadoutError("GLM output range is invalid")

    def evaluate(self, standardized_features: np.ndarray) -> float:
        self.validate()
        linear = float(self.intercept + np.dot(np.asarray(self.coefficients), standardized_features))
        if self.link == "logit":
            linear = float(np.clip(linear, -700.0, 700.0))
            value = 1.0 / (1.0 + math.exp(-linear))
        else:
            value = math.exp(float(np.clip(linear, -700.0, 700.0)))
        lower, upper = self.output_range
        if not lower <= value <= upper:
            raise OutputOutOfRangeError(
                f"GLM output {value:.6g} is outside [{lower:.6g}, {upper:.6g}]"
            )
        return value


@dataclass(frozen=True)
class EmgReadoutModel:
    model_id: str
    status: str
    evidence_level: str
    source_data_sha256: str
    feature_mean: tuple[float, ...]
    feature_scale: tuple[float, ...]
    feature_domain: FeatureDomain
    event_head: GlmHead
    amplitude_head: GlmHead
    latency_head: GlmHead
    source_ids: tuple[str, ...] = ()
    metadata: Mapping[str, Any] | None = None

    def validate(self) -> None:
        if not self.model_id.strip():
            raise EmgReadoutError("model_id is required")
        if self.status not in MODEL_STATUSES:
            raise EmgReadoutError(f"Unsupported EMG readout status: {self.status}")
        if self.evidence_level not in EVIDENCE_LEVELS:
            raise EmgReadoutError(f"Unsupported EMG evidence level: {self.evidence_level}")
        if self.evidence_level == "hypothesis_only" and self.status != "hypothesis_only":
            raise EmgReadoutError("Hypothesis-only evidence cannot create a formal readout status")
        if self.evidence_level == "regional_open_data" and self.status != "research_only":
            raise EmgReadoutError("Regional open data must remain research_only")
        if self.evidence_level == "direct_open_data" and self.status == "hypothesis_only":
            raise EmgReadoutError("Direct open data cannot be labelled hypothesis_only")
        if len(self.source_data_sha256) != 64:
            raise EmgReadoutError("source_data_sha256 must be a SHA-256 digest")
        means = np.asarray(self.feature_mean, dtype=float)
        scales = np.asarray(self.feature_scale, dtype=float)
        if means.shape != (len(FEATURE_NAMES),) or scales.shape != means.shape:
            raise EmgReadoutError("Feature normalization must match the four DN_E features")
        if not np.all(np.isfinite(means)) or not np.all(np.isfinite(scales)) or np.any(scales <= 0):
            raise EmgReadoutError("Feature normalization contains invalid values")
        self.feature_domain.validate()
        self.event_head.validate()
        self.amplitude_head.validate()
        self.latency_head.validate()
        if self.event_head.link != "logit":
            raise EmgReadoutError("EMG event probability requires a logit link")
        if self.amplitude_head.link != "log" or self.latency_head.link != "log":
            raise EmgReadoutError("EMG amplitude and latency require log links")

    def predict(self, features: DnMotorFeatures) -> EmgPrediction:
        self.validate()
        values = features.as_array()
        if not self.feature_domain.contains(values):
            raise FeatureOutOfDomainError(
                "DN_E feature vector is outside the model training domain; extrapolation is forbidden"
            )
        standardized = (values - np.asarray(self.feature_mean)) / np.asarray(self.feature_scale)
        return EmgPrediction(
            event_probability=self.event_head.evaluate(standardized),
            amplitude=self.amplitude_head.evaluate(standardized),
            latency_ms=self.latency_head.evaluate(standardized),
            evidence_level=self.evidence_level,
            model_id=self.model_id,
        )

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "schema_version": 1,
            "model_type": "dn_e_to_emg_nonfeedback_glm",
            "model_id": self.model_id,
            "status": self.status,
            "evidence_level": self.evidence_level,
            "source_data_sha256": self.source_data_sha256,
            "source_ids": list(self.source_ids),
            "feature_names": list(FEATURE_NAMES),
            "feature_mean": list(self.feature_mean),
            "feature_scale": list(self.feature_scale),
            "feature_domain": {
                "lower": list(self.feature_domain.lower),
                "upper": list(self.feature_domain.upper),
                "hull_points": [list(point) for point in self.feature_domain.hull_points],
                "require_convex_hull": self.feature_domain.require_convex_hull,
                "tolerance": self.feature_domain.tolerance,
            },
            "heads": {
                "event_probability": _head_to_dict(self.event_head),
                "amplitude": _head_to_dict(self.amplitude_head),
                "latency_ms": _head_to_dict(self.latency_head),
            },
            "metadata": dict(self.metadata or {}),
        }


def _head_to_dict(head: GlmHead) -> dict[str, Any]:
    return {
        "link": head.link,
        "intercept": head.intercept,
        "coefficients": list(head.coefficients),
        "output_range": list(head.output_range),
    }


def model_from_dict(payload: Mapping[str, Any]) -> EmgReadoutModel:
    if int(payload.get("schema_version", -1)) != 1:
        raise EmgReadoutError("Unsupported EMG readout schema_version")
    if payload.get("model_type") != "dn_e_to_emg_nonfeedback_glm":
        raise EmgReadoutError("Unsupported EMG readout model_type")
    if tuple(payload.get("feature_names", ())) != FEATURE_NAMES:
        raise EmgReadoutError("EMG readout feature order does not match the canonical schema")
    domain_payload = payload.get("feature_domain", {})
    heads = payload.get("heads", {})
    model = EmgReadoutModel(
        model_id=str(payload["model_id"]),
        status=str(payload["status"]),
        evidence_level=str(payload["evidence_level"]),
        source_data_sha256=str(payload["source_data_sha256"]),
        feature_mean=tuple(float(value) for value in payload["feature_mean"]),
        feature_scale=tuple(float(value) for value in payload["feature_scale"]),
        feature_domain=FeatureDomain(
            lower=tuple(float(value) for value in domain_payload["lower"]),
            upper=tuple(float(value) for value in domain_payload["upper"]),
            hull_points=tuple(
                tuple(float(value) for value in point)
                for point in domain_payload.get("hull_points", ())
            ),
            require_convex_hull=bool(domain_payload.get("require_convex_hull", False)),
            tolerance=float(domain_payload.get("tolerance", 1e-8)),
        ),
        event_head=_head_from_dict(heads["event_probability"]),
        amplitude_head=_head_from_dict(heads["amplitude"]),
        latency_head=_head_from_dict(heads["latency_ms"]),
        source_ids=tuple(str(value) for value in payload.get("source_ids", ())),
        metadata=payload.get("metadata", {}),
    )
    model.validate()
    return model


def _head_from_dict(payload: Mapping[str, Any]) -> GlmHead:
    return GlmHead(
        link=str(payload["link"]),
        intercept=float(payload["intercept"]),
        coefficients=tuple(float(value) for value in payload["coefficients"]),
        output_range=tuple(float(value) for value in payload["output_range"]),
    )


def feature_rows(features: Sequence[DnMotorFeatures]) -> np.ndarray:
    if not features:
        raise EmgReadoutError("At least one DN_E feature row is required")
    return np.vstack([row.as_array() for row in features])
