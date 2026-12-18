from __future__ import annotations

"""Engineering and synthetic validation helpers.

Every result emitted here is explicitly labelled ``synthetic``.  These tools
exercise the data path, deterministic replay, missingness handling and
mouse-level holdout logic.  They cannot establish an SCA phenotype, treatment
effect or acoustic targeting.
"""

from dataclasses import dataclass
from typing import Mapping, Sequence, Tuple

import numpy as np

from .core import AdExParameters, ConductanceInput, SimulationConfig, compute_metrics, simulate_adex
from .data import CellObservation, MouseRecord, MouseSummary, summarize_dataset


@dataclass(frozen=True)
class SyntheticValidationResult:
    evidence_label: str
    n_mice: int
    n_estimable: int
    metrics: Mapping[str, float]
    notes: Tuple[str, ...]


def _scenario_parameters(condition: str, cell_index: int) -> AdExParameters:
    # Explicit scenario perturbations are stress tests, not inferred disease
    # parameters.  The condition names match the final four-group design.
    if condition.startswith("D-"):
        return AdExParameters(
            reset_potential_mv=-56.0,
            spike_adaptation_pa=18.0 + 0.5 * cell_index,
            adaptation_tau_ms=120.0,
        )
    return AdExParameters(
        reset_potential_mv=-58.0,
        spike_adaptation_pa=6.0 + 0.25 * cell_index,
        adaptation_tau_ms=100.0,
    )


def _scenario_input(condition: str, seed: int) -> ConductanceInput:
    rng = np.random.default_rng(seed)
    rate = 16.0 if condition.endswith("sham") else 13.0
    n_events = max(1, int(rate * 0.5))
    times = np.sort(rng.uniform(5.0, 495.0, n_events))
    peak = 0.7 if condition.startswith("H-") else 0.85
    if condition.endswith("US"):
        peak *= 1.08
    inhibitory = np.sort(rng.uniform(2.0, 495.0, max(1, n_events // 2)))
    return ConductanceInput(
        excitatory_times_ms=tuple(float(value) for value in times),
        inhibitory_times_ms=tuple(float(value) for value in inhibitory),
        excitatory_peak_ns=peak,
        inhibitory_peak_ns=0.35,
    )


def generate_synthetic_records(
    *,
    n_mice_per_group: int = 3,
    cells_per_mouse: int = 4,
    seed: int = 20261218,
) -> Tuple[MouseRecord, ...]:
    """Generate a deterministic four-group dataset for pipeline validation."""

    if n_mice_per_group <= 0 or cells_per_mouse <= 0:
        raise ValueError("n_mice_per_group and cells_per_mouse must be positive")
    groups = ("H-sham", "H-US", "D-sham", "D-US")
    records = []
    mouse_index = 0
    for group_index, condition in enumerate(groups):
        for local_index in range(n_mice_per_group):
            mouse_id = f"synthetic-{condition}-{local_index:03d}"
            split = ("train", "calibration", "held_out")[mouse_index % 3]
            cells = []
            for cell_index in range(cells_per_mouse):
                params = _scenario_parameters(condition, cell_index)
                input_events = _scenario_input(condition, seed + group_index * 1000 + mouse_index * 10 + cell_index)
                result = simulate_adex(
                    params,
                    input_events,
                    SimulationConfig(duration_ms=500.0, dt_ms=0.1, holding_current_pa=330.0, seed=seed + mouse_index * 10 + cell_index),
                )
                metric = compute_metrics(result)
                cv = metric["isi_cv"]
                active = bool(np.isfinite(cv))
                cells.append(
                    CellObservation(
                        mouse_id=mouse_id,
                        cell_id=f"{mouse_id}-cell-{cell_index:02d}",
                        condition=condition,
                        identity_status="confirmed",
                        activity_status="active" if active else "silent",
                        isi_cv=float(cv) if active else None,
                        evidence_label="synthetic",
                    )
                )
            records.append(MouseRecord(mouse_id, split, tuple(cells), evidence_label="synthetic"))
            mouse_index += 1
    return tuple(records)


def run_synthetic_validation(*, seed: int = 20261218) -> SyntheticValidationResult:
    records = generate_synthetic_records(seed=seed)
    summaries = summarize_dataset(records)
    estimable = [summary for summary in summaries if summary.primary_isi_cv_median is not None]
    return SyntheticValidationResult(
        evidence_label="synthetic",
        n_mice=len(summaries),
        n_estimable=len(estimable),
        metrics={"estimable_fraction": len(estimable) / len(summaries)},
        notes=(
            "Synthetic parameters are scenario values and are not SCA estimates.",
            "Synthetic records test mouse-level aggregation and partition handling only.",
        ),
    )


def parameter_recovery_error(true_parameters: Mapping[str, float], estimated_parameters: Mapping[str, float]) -> Mapping[str, float]:
    """Return absolute errors for an independently supplied recovery result."""

    missing = sorted(set(true_parameters) - set(estimated_parameters))
    if missing:
        raise ValueError("estimated_parameters missing: " + ", ".join(missing))
    errors = {}
    for name, value in true_parameters.items():
        if not np.isfinite(value) or not np.isfinite(estimated_parameters[name]):
            raise ValueError("parameter recovery values must be finite")
        errors[name] = abs(float(estimated_parameters[name]) - float(value))
    return errors


def evaluate_holdout(summaries: Sequence[MouseSummary], predictions: Mapping[str, float]) -> SyntheticValidationResult:
    """Evaluate predictions on held-out mouse summaries without filling missing data."""

    held_out = [summary for summary in summaries if summary.split == "held_out" and summary.primary_isi_cv_median is not None]
    if not held_out:
        raise ValueError("no estimable held-out mouse summaries")
    errors = []
    for summary in held_out:
        if summary.mouse_id not in predictions:
            raise ValueError(f"missing held-out prediction: {summary.mouse_id}")
        prediction = float(predictions[summary.mouse_id])
        if not np.isfinite(prediction):
            raise ValueError("held-out predictions must be finite")
        errors.append(abs(prediction - float(summary.primary_isi_cv_median)))
    return SyntheticValidationResult(
        evidence_label="synthetic",
        n_mice=len(held_out),
        n_estimable=len(held_out),
        metrics={"mae_isi_cv": float(np.mean(errors))},
        notes=("Holdout evaluation is mouse-level and does not impute missing primary endpoints.",),
    )
