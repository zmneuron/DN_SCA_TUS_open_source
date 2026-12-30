"""Synthetic truth-recovery checks for the LCN calibration interfaces.

The functions in this module deliberately operate on labelled synthetic
observations.  They test whether a declared waveform and a short-term
Purkinje-to-nucleus depression model can be recovered without using the
held-out animal rows.  They do not estimate an SCA subtype, a TUS transfer, or
an animal effect.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt
from typing import Iterable, Mapping, Sequence

import numpy as np
from scipy.optimize import least_squares

from .current_math import PS_PER_MS, charge
from .synaptic_replay import CommonSynapticTimeAxis
from .synaptic_timing import ShortTermDepression, effective_event_weights


@dataclass(frozen=True)
class TimingObservation:
    """One animal-level PC train and its measured effective peaks."""

    animal_id: str
    split: str
    event_times_ms: tuple[float, ...]
    baseline_peak_nS: float
    effective_peak_nS: tuple[float, ...]

    def validate(self) -> None:
        if not self.animal_id or not self.animal_id.strip():
            raise ValueError("animal_id is required")
        if self.split not in {"train", "calibration", "held_out"}:
            raise ValueError("unknown timing observation split")
        if not isfinite(float(self.baseline_peak_nS)) or self.baseline_peak_nS <= 0:
            raise ValueError("baseline_peak_nS must be finite and positive")
        times = tuple(float(value) for value in self.event_times_ms)
        peaks = tuple(float(value) for value in self.effective_peak_nS)
        if len(times) != len(peaks) or not times:
            raise ValueError("event times and effective peaks must have equal nonzero length")
        if any(not isfinite(value) or value < 0 for value in times):
            raise ValueError("event times must be finite and non-negative")
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("event times must be strictly increasing")
        if any(not isfinite(value) or value < 0 for value in peaks):
            raise ValueError("effective peaks must be finite and non-negative")


@dataclass(frozen=True)
class TimingFit:
    release_probability: float
    recovery_tau_ms: float
    train_animal_ids: tuple[str, ...]
    residual_rmse_nS: float

    def params(self) -> ShortTermDepression:
        return ShortTermDepression(
            release_probability=self.release_probability,
            recovery_tau_ms=self.recovery_tau_ms,
        )


def _checked_observations(observations: Sequence[TimingObservation]) -> tuple[TimingObservation, ...]:
    rows = tuple(observations)
    if not rows:
        raise ValueError("at least one timing observation is required")
    seen: set[str] = set()
    for row in rows:
        row.validate()
        if row.animal_id in seen:
            raise ValueError(f"duplicate animal_id: {row.animal_id}")
        seen.add(row.animal_id)
    return rows


def split_timing_observations(
    observations: Sequence[TimingObservation], *, split: str = "train"
) -> tuple[TimingObservation, ...]:
    """Return one partition while rejecting duplicate animal identities."""

    rows = _checked_observations(observations)
    selected = tuple(row for row in rows if row.split == split)
    if not selected:
        raise ValueError(f"no observations in split {split!r}")
    return selected


def fit_short_term_depression(
    observations: Sequence[TimingObservation],
    *,
    train_split: str = "train",
    initial: tuple[float, float] = (0.5, 50.0),
    bounds: tuple[tuple[float, float], tuple[float, float]] = ((1e-4, 1e-3), (1.0, 10000.0)),
) -> TimingFit:
    """Fit release probability and recovery time to one animal partition.

    The objective uses only the observations in ``train_split``.  Event times
    and baselines remain animal-specific, so a regular train and a burst/pause
    train contribute different information.  The optimizer is deterministic
    and its result is a calibration artifact, never a disease estimate.
    """

    rows = split_timing_observations(observations, split=train_split)
    if len({row.animal_id for row in rows}) != len(rows):
        raise ValueError("train observations must contain one row per animal")
    x0 = np.asarray(initial, dtype=float)
    lower = np.asarray(bounds[0], dtype=float)
    upper = np.asarray(bounds[1], dtype=float)
    if x0.shape != (2,) or lower.shape != (2,) or upper.shape != (2,):
        raise ValueError("initial and bounds must each contain two values")
    if not np.all(np.isfinite(x0)) or np.any(x0 < lower) or np.any(x0 > upper) or np.any(lower >= upper):
        raise ValueError("invalid fit bounds or initial values")

    def residual(vector: np.ndarray) -> np.ndarray:
        params = ShortTermDepression(float(vector[0]), float(vector[1]))
        values: list[float] = []
        for row in rows:
            predicted = effective_event_weights(row.event_times_ms, row.baseline_peak_nS, params)
            values.extend(float(a - b) for a, b in zip(predicted, row.effective_peak_nS))
        return np.asarray(values, dtype=float)

    result = least_squares(residual, x0=x0, bounds=(lower, upper), method="trf")
    if not result.success or result.x.shape != (2,) or not np.all(np.isfinite(result.x)):
        raise RuntimeError("short-term depression fit did not converge")
    error = residual(result.x)
    return TimingFit(
        release_probability=float(result.x[0]),
        recovery_tau_ms=float(result.x[1]),
        train_animal_ids=tuple(row.animal_id for row in rows),
        residual_rmse_nS=float(sqrt(float(np.mean(error * error)))),
    )


def evaluate_timing_fit(
    observations: Sequence[TimingObservation], fit: TimingFit, *, split: str = "held_out"
) -> Mapping[str, object]:
    """Evaluate a frozen fit on an animal-level partition."""

    rows = split_timing_observations(observations, split=split)
    if set(row.animal_id for row in rows) & set(fit.train_animal_ids):
        raise ValueError("evaluation animals overlap the fit animals")
    params = fit.params()
    errors: list[float] = []
    by_animal: dict[str, float] = {}
    for row in rows:
        predicted = np.asarray(effective_event_weights(row.event_times_ms, row.baseline_peak_nS, params))
        observed = np.asarray(row.effective_peak_nS)
        rmse = float(np.sqrt(np.mean((predicted - observed) ** 2)))
        by_animal[row.animal_id] = rmse
        errors.append(rmse)
    return {
        "split": split,
        "n_animals": len(rows),
        "animal_ids": [row.animal_id for row in rows],
        "rmse_nS": float(np.mean(errors)),
        "rmse_by_animal_nS": by_animal,
        "train_animal_ids": list(fit.train_animal_ids),
    }


def waveform_charge_audit(axis: CommonSynapticTimeAxis) -> Mapping[str, object]:
    """Check component charges from the exact declared common clock."""

    axis.validate()
    dt_ps = int(round(float(axis.dt_ms) * PS_PER_MS))
    if not np.isclose(dt_ps / PS_PER_MS, axis.dt_ms, rtol=0.0, atol=1e-12):
        raise ValueError("dt_ms cannot be represented on the integer-picosecond audit clock")
    epsc = float(charge(axis.epsc_outward_pA, dt_ps))
    ipsc = float(charge(axis.ipsc_outward_pA, dt_ps))
    total = float(charge(axis.superpose(), dt_ps))
    residual = total - epsc - ipsc
    if abs(residual) > 1e-9:
        raise ArithmeticError("component charge does not close on the common clock")
    return {
        "dt_ps": dt_ps,
        "epsc_charge_pA_ms": epsc,
        "ipsc_charge_pA_ms": ipsc,
        "superposed_charge_pA_ms": total,
        "closure_residual_pA_ms": residual,
        "epsc_array_sha256": axis.epsc_array_sha256,
        "ipsc_array_sha256": axis.ipsc_array_sha256,
        "pass": True,
    }


def timing_recovery_summary(
    observations: Sequence[TimingObservation], *, train_split: str = "train", held_out_split: str = "held_out"
) -> Mapping[str, object]:
    """Fit and evaluate a frozen train-only timing model."""

    fit = fit_short_term_depression(observations, train_split=train_split)
    held_out = evaluate_timing_fit(observations, fit, split=held_out_split)
    return {
        "fit": {
            "release_probability": fit.release_probability,
            "recovery_tau_ms": fit.recovery_tau_ms,
            "train_animal_ids": list(fit.train_animal_ids),
            "residual_rmse_nS": fit.residual_rmse_nS,
        },
        "held_out": held_out,
        "evidence_label": "engineering_truth_recovery",
        "biological_validation": False,
        "animal_count": 0,
        "real_samples": 0,
    }
