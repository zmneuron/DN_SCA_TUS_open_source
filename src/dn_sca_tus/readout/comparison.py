from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .schema import EmgPrediction, EmgReadoutError


@dataclass(frozen=True)
class ConditionComparison:
    metric: str
    focus_mean: float
    sham_mean: float
    off_focus_mean: float
    focus_minus_sham: float
    off_focus_minus_sham: float
    focus_minus_off_focus: float
    direction_consistency: float
    specificity_passed: bool


def compare_sham_off_focus(
    focus: Sequence[EmgPrediction],
    sham: Sequence[EmgPrediction],
    off_focus: Sequence[EmgPrediction],
    *,
    metric: str = "event_probability",
    expected_direction: str = "increase",
    minimum_specificity_ratio: float = 2.0,
) -> ConditionComparison:
    if metric not in {"event_probability", "amplitude", "latency_ms"}:
        raise EmgReadoutError(f"Unsupported EMG comparison metric: {metric}")
    if expected_direction not in {"increase", "decrease"}:
        raise EmgReadoutError("expected_direction must be increase or decrease")
    if minimum_specificity_ratio <= 0:
        raise EmgReadoutError("minimum_specificity_ratio must be positive")
    if not focus or len(focus) != len(sham) or len(focus) != len(off_focus):
        raise EmgReadoutError("Focus, sham, and off-focus predictions must be non-empty paired sequences")
    focus_values = _values(focus, metric)
    sham_values = _values(sham, metric)
    off_focus_values = _values(off_focus, metric)
    focus_effect = focus_values - sham_values
    off_focus_effect = off_focus_values - sham_values
    direction = 1.0 if expected_direction == "increase" else -1.0
    consistency = float(np.mean(direction * focus_effect > 0.0))
    focus_magnitude = abs(float(np.mean(focus_effect)))
    off_focus_magnitude = abs(float(np.mean(off_focus_effect)))
    specificity = focus_magnitude > 0.0 and focus_magnitude >= minimum_specificity_ratio * off_focus_magnitude
    return ConditionComparison(
        metric=metric,
        focus_mean=float(np.mean(focus_values)),
        sham_mean=float(np.mean(sham_values)),
        off_focus_mean=float(np.mean(off_focus_values)),
        focus_minus_sham=float(np.mean(focus_effect)),
        off_focus_minus_sham=float(np.mean(off_focus_effect)),
        focus_minus_off_focus=float(np.mean(focus_values - off_focus_values)),
        direction_consistency=consistency,
        specificity_passed=bool(specificity and consistency >= 0.9),
    )


def _values(predictions: Sequence[EmgPrediction], metric: str) -> np.ndarray:
    values = np.asarray([getattr(row, metric) for row in predictions], dtype=float)
    if not np.all(np.isfinite(values)):
        raise EmgReadoutError("EMG comparison values must be finite")
    return values
