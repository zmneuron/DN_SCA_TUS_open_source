from __future__ import annotations

"""Pre-registered model hierarchy for the lateral-nucleus calibration layer.

The hierarchy is deliberately small.  M0 is a zero-condition-effect null,
M1 is a conductance LIF cell, and M2 is the existing conductance AdEx cell.
The comparison code never treats a synthetic run as biological validation and
refuses to rank models when no observed target metrics are supplied.
"""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from .core import (
    AdExParameters,
    ConductanceInput,
    SimulationConfig,
    SimulationResult,
    compute_metrics,
    simulate_adex,
)


@dataclass(frozen=True)
class LIFParameters:
    """Conductance LIF parameters using pF, nS, mV and pA units."""

    capacitance_pf: float = 100.0
    leak_conductance_ns: float = 10.0
    resting_potential_mv: float = -65.0
    threshold_mv: float = -50.0
    reset_potential_mv: float = -58.0
    refractory_ms: float = 2.0
    spike_peak_mv: float = 30.0

    def validate(self) -> None:
        positive = {
            "capacitance_pf": self.capacitance_pf,
            "leak_conductance_ns": self.leak_conductance_ns,
            "refractory_ms": self.refractory_ms,
        }
        for name, value in positive.items():
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        for name in (
            "resting_potential_mv",
            "threshold_mv",
            "reset_potential_mv",
            "spike_peak_mv",
        ):
            if not np.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite")


def _event_indices(times_ms: Sequence[float], dt_ms: float, n_steps: int) -> np.ndarray:
    if not times_ms:
        return np.empty(0, dtype=int)
    indices = np.rint(np.sort(np.asarray(times_ms, dtype=float)) / dt_ms).astype(int)
    return indices[(indices >= 0) & (indices < n_steps)]


def simulate_lif(
    parameters: LIFParameters,
    conductances: ConductanceInput | None = None,
    config: SimulationConfig | None = None,
) -> SimulationResult:
    """Simulate a conductance LIF cell with the same event contract as AdEx."""

    parameters.validate()
    conductances = conductances or ConductanceInput()
    conductances.validate()
    config = config or SimulationConfig()
    config.validate()
    for name, values in (
        ("excitatory", conductances.excitatory_times_ms),
        ("inhibitory", conductances.inhibitory_times_ms),
    ):
        if any(float(value) >= config.duration_ms for value in values):
            raise ValueError(f"{name} event times must be strictly before duration_ms")

    n_steps = int(round(config.duration_ms / config.dt_ms)) + 1
    time = np.arange(n_steps, dtype=float) * config.dt_ms
    voltage = np.empty(n_steps, dtype=float)
    adaptation = np.zeros(n_steps, dtype=float)
    excitatory = np.zeros(n_steps, dtype=float)
    inhibitory = np.zeros(n_steps, dtype=float)
    voltage[0] = parameters.resting_potential_mv
    spikes: list[float] = []
    rng = np.random.default_rng(config.seed)
    e_indices = _event_indices(conductances.excitatory_times_ms, config.dt_ms, n_steps)
    i_indices = _event_indices(conductances.inhibitory_times_ms, config.dt_ms, n_steps)
    e_counts = np.bincount(e_indices, minlength=n_steps) if e_indices.size else np.zeros(n_steps, dtype=int)
    i_counts = np.bincount(i_indices, minlength=n_steps) if i_indices.size else np.zeros(n_steps, dtype=int)
    refractory_steps = max(1, int(np.ceil(parameters.refractory_ms / config.dt_ms)))
    refractory_until = -1

    for index in range(n_steps - 1):
        dt = config.dt_ms
        e = excitatory[index] + float(e_counts[index]) * conductances.excitatory_peak_ns
        i = inhibitory[index] + float(i_counts[index]) * conductances.inhibitory_peak_ns
        excitatory[index] = e
        inhibitory[index] = i
        v = voltage[index]
        if index < refractory_until:
            v = parameters.reset_potential_mv
        else:
            leak = parameters.leak_conductance_ns * (v - parameters.resting_potential_mv)
            synaptic = e * (conductances.excitatory_reversal_mv - v) + i * (
                conductances.inhibitory_reversal_mv - v
            )
            noise = config.noise_sd_pa * np.sqrt(dt) * float(rng.normal())
            dv = (-leak + synaptic + config.holding_current_pa + noise) / parameters.capacitance_pf
            v += dt * dv
            if v >= parameters.threshold_mv:
                spikes.append(float(time[index + 1]))
                v = parameters.reset_potential_mv
                refractory_until = index + 1 + refractory_steps
        excitatory[index + 1] = e * np.exp(-dt / conductances.excitatory_tau_ms)
        inhibitory[index + 1] = i * np.exp(-dt / conductances.inhibitory_tau_ms)
        voltage[index + 1] = v
    return SimulationResult(time, voltage, adaptation, excitatory, inhibitory, np.asarray(spikes, dtype=float))


@dataclass(frozen=True)
class ModelComparison:
    """Outputs and selection status for one fixed input set."""

    metrics: Mapping[str, Mapping[str, Mapping[str, float]]]
    scores: Mapping[str, float]
    selected_model: str | None
    evidence_label: str
    selection_status: str
    notes: tuple[str, ...]


MODEL_COMPLEXITY = {"M0_null": 0, "M1_LIF": 7, "M2_AdEx": 11}


def _finite_target_pairs(
    predictions: Mapping[str, Mapping[str, float]],
    targets: Mapping[str, Mapping[str, float]],
) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for condition, target_metrics in targets.items():
        predicted = predictions.get(condition, {})
        for metric, target in target_metrics.items():
            value = predicted.get(metric, np.nan)
            if np.isfinite(value) and np.isfinite(target):
                pairs.append((float(value), float(target)))
    return pairs


def compare_model_hierarchy(
    inputs: Mapping[str, ConductanceInput],
    *,
    config: SimulationConfig | None = None,
    lif_parameters: LIFParameters | None = None,
    adex_parameters: AdExParameters | None = None,
    null_reference_metrics: Mapping[str, float] | None = None,
    observed_targets: Mapping[str, Mapping[str, float]] | None = None,
) -> ModelComparison:
    """Run M0/M1/M2 on identical condition inputs.

    ``observed_targets`` must be supplied independently of model fitting to
    obtain scores.  A missing target leaves the comparison descriptive and
    ``selected_model`` remains ``None``.  M0 repeats the supplied reference
    metric vector across conditions, which is a null prediction rather than a
    simulation.
    """

    if not inputs:
        raise ValueError("inputs cannot be empty")
    config = config or SimulationConfig()
    lif_parameters = lif_parameters or LIFParameters()
    adex_parameters = adex_parameters or AdExParameters()
    lif_parameters.validate()
    adex_parameters.validate()
    config.validate()
    condition_names = tuple(inputs)
    metrics: dict[str, dict[str, Mapping[str, float]]] = {
        "M0_null": {},
        "M1_LIF": {},
        "M2_AdEx": {},
    }
    if null_reference_metrics is not None:
        if not isinstance(null_reference_metrics, Mapping):
            raise ValueError("null_reference_metrics must be a mapping")
        reference = {}
        for key, value in null_reference_metrics.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("null reference metrics must be numeric")
            reference[str(key)] = float(value)
        if any(not np.isfinite(v) for v in reference.values()):
            raise ValueError("null reference metrics must be finite")
        for condition in condition_names:
            metrics["M0_null"][condition] = dict(reference)

    for condition, event_input in inputs.items():
        lif = simulate_lif(lif_parameters, event_input, config)
        adex = simulate_adex(adex_parameters, event_input, config)
        metrics["M1_LIF"][condition] = dict(compute_metrics(lif))
        metrics["M2_AdEx"][condition] = dict(compute_metrics(adex))

    scores: dict[str, float] = {}
    if observed_targets is not None:
        if not isinstance(observed_targets, Mapping):
            raise ValueError("observed_targets must be a mapping")
        for condition, target_metrics in observed_targets.items():
            if not isinstance(condition, str) or not isinstance(target_metrics, Mapping):
                raise ValueError("observed_targets must map condition names to metric mappings")
            for metric, target in target_metrics.items():
                if not isinstance(metric, str) or isinstance(target, bool) or not isinstance(target, (int, float)):
                    raise ValueError("observed target metrics must be numeric")
                if not np.isfinite(float(target)):
                    raise ValueError("observed target metrics must be finite")
        for model_name, model_predictions in metrics.items():
            pairs = _finite_target_pairs(model_predictions, observed_targets)
            if pairs:
                scores[model_name] = float(np.sqrt(np.mean([(p - t) ** 2 for p, t in pairs])))
        if scores:
            selected_model = min(scores, key=scores.get)
            selection_status = "engineering_screen_only"
        else:
            selected_model = None
            selection_status = "no_estimable_target_metric"
    else:
        selected_model = None
        selection_status = "descriptive_only_without_observed_targets"
    notes = (
        "M0 is a zero-condition-effect reference and requires an externally supplied reference metric vector.",
        "M1 and M2 use identical event times, conductance units, integration grid and random seed.",
        "Scores and selection are engineering screening only until independently held-out animal data exist.",
        "No model in this hierarchy is an SCA parameter estimate or a TUS dose-response model.",
    )
    return ModelComparison(metrics, scores, selected_model, "engineering", selection_status, notes)

