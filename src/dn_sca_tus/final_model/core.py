from __future__ import annotations

"""Conductance based adaptive exponential integrate-and-fire model.

Units are explicit and intentionally small in scope.  Time is milliseconds,
voltage is mV, capacitance is pF, conductance is nS and current is pA.  The
implementation is deterministic when ``noise_sd_pa`` is zero or a seed is
provided.  It is a simulator, not a claim that any parameter is yet a
validated SCA parameter.
"""

from dataclasses import dataclass
from typing import Mapping

import numpy as np


@dataclass(frozen=True)
class AdExParameters:
    """Membrane and adaptation parameters for one cell or mouse draw."""

    capacitance_pf: float = 100.0
    leak_conductance_ns: float = 10.0
    resting_potential_mv: float = -65.0
    slope_factor_mv: float = 2.0
    exponential_threshold_mv: float = -50.0
    reset_potential_mv: float = -58.0
    adaptation_tau_ms: float = 100.0
    subthreshold_adaptation_ns: float = 0.0
    spike_adaptation_pa: float = 20.0
    refractory_ms: float = 2.0
    spike_peak_mv: float = 30.0

    def validate(self) -> None:
        positive = {
            "capacitance_pf": self.capacitance_pf,
            "leak_conductance_ns": self.leak_conductance_ns,
            "slope_factor_mv": self.slope_factor_mv,
            "adaptation_tau_ms": self.adaptation_tau_ms,
            "refractory_ms": self.refractory_ms,
        }
        for name, value in positive.items():
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        for name in ("resting_potential_mv", "exponential_threshold_mv", "reset_potential_mv", "spike_peak_mv", "subthreshold_adaptation_ns", "spike_adaptation_pa"):
            if not np.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite")
        if self.spike_adaptation_pa < 0:
            raise ValueError("spike_adaptation_pa must be non-negative")


@dataclass(frozen=True)
class ConductanceInput:
    """Event-driven excitatory and inhibitory conductances.

    ``event_times_ms`` are relative to the simulation start.  Each event
    contributes ``peak_conductance_ns`` to a first-order conductance kernel.
    Event times are mapped to the nearest simulation grid point by the
    simulator.  The mapping is deterministic and the original records are
    never modified.
    """

    excitatory_times_ms: tuple[float, ...] = ()
    inhibitory_times_ms: tuple[float, ...] = ()
    excitatory_peak_ns: float = 0.0
    inhibitory_peak_ns: float = 0.0
    excitatory_tau_ms: float = 5.0
    inhibitory_tau_ms: float = 10.0
    excitatory_reversal_mv: float = 0.0
    inhibitory_reversal_mv: float = -75.0

    def validate(self) -> None:
        if not np.isfinite(self.excitatory_peak_ns) or not np.isfinite(self.inhibitory_peak_ns):
            raise ValueError("event conductances must be finite")
        if self.excitatory_peak_ns < 0 or self.inhibitory_peak_ns < 0:
            raise ValueError("event conductances must be non-negative")
        if not np.isfinite(self.excitatory_tau_ms) or not np.isfinite(self.inhibitory_tau_ms):
            raise ValueError("synaptic time constants must be finite")
        if self.excitatory_tau_ms <= 0 or self.inhibitory_tau_ms <= 0:
            raise ValueError("synaptic time constants must be positive")
        if not np.isfinite(self.excitatory_reversal_mv) or not np.isfinite(self.inhibitory_reversal_mv):
            raise ValueError("synaptic reversal potentials must be finite")
        for name, values in (("excitatory", self.excitatory_times_ms), ("inhibitory", self.inhibitory_times_ms)):
            values_array = np.asarray(values, dtype=float)
            if values_array.ndim != 1 or not np.all(np.isfinite(values_array)):
                raise ValueError(f"{name}_times_ms must be a finite one-dimensional sequence")
            if np.any(values_array < 0):
                raise ValueError(f"{name}_times_ms cannot contain negative times")


@dataclass(frozen=True)
class SimulationConfig:
    duration_ms: float = 1000.0
    dt_ms: float = 0.05
    noise_sd_pa: float = 0.0
    holding_current_pa: float = 0.0
    seed: int = 0

    def validate(self) -> None:
        if not np.isfinite(self.duration_ms) or self.duration_ms <= 0:
            raise ValueError("duration_ms must be finite and positive")
        if not np.isfinite(self.dt_ms) or self.dt_ms <= 0:
            raise ValueError("dt_ms must be finite and positive")
        if self.dt_ms > self.duration_ms:
            raise ValueError("dt_ms cannot exceed duration_ms")
        if not np.isfinite(self.noise_sd_pa) or self.noise_sd_pa < 0:
            raise ValueError("noise_sd_pa must be finite and non-negative")
        if not np.isfinite(self.holding_current_pa):
            raise ValueError("holding_current_pa must be finite")
        intervals = self.duration_ms / self.dt_ms
        if not np.isclose(intervals, round(intervals), rtol=0.0, atol=1e-9):
            raise ValueError("duration_ms must be an integer multiple of dt_ms")


@dataclass(frozen=True)
class SimulationResult:
    time_ms: np.ndarray
    voltage_mv: np.ndarray
    adaptation_pa: np.ndarray
    excitatory_conductance_ns: np.ndarray
    inhibitory_conductance_ns: np.ndarray
    spike_times_ms: np.ndarray


def _event_indices(times_ms: tuple[float, ...], dt_ms: float, n_steps: int) -> np.ndarray:
    if len(times_ms) == 0:
        return np.empty(0, dtype=int)
    # Sorting makes the canonicalization explicit even though bincount below
    # is order invariant.  Events that are not on the grid are rounded to the
    # nearest grid point, with the rule documented in ConductanceInput.
    indices = np.rint(np.sort(np.asarray(times_ms, dtype=float)) / dt_ms).astype(int)
    return indices[(indices >= 0) & (indices < n_steps)]


def simulate_adex(
    parameters: AdExParameters,
    conductances: ConductanceInput | None = None,
    config: SimulationConfig | None = None,
) -> SimulationResult:
    """Simulate one conductance based AdEx cell with event kernels."""

    parameters.validate()
    conductances = conductances or ConductanceInput()
    conductances.validate()
    config = config or SimulationConfig()
    config.validate()
    for name, values in (("excitatory", conductances.excitatory_times_ms), ("inhibitory", conductances.inhibitory_times_ms)):
        if any(float(value) >= config.duration_ms for value in values):
            raise ValueError(f"{name} event times must be strictly before duration_ms")

    n_steps = int(round(config.duration_ms / config.dt_ms)) + 1
    time = np.arange(n_steps, dtype=float) * config.dt_ms
    voltage = np.empty(n_steps, dtype=float)
    adaptation = np.empty(n_steps, dtype=float)
    excitatory = np.empty(n_steps, dtype=float)
    inhibitory = np.empty(n_steps, dtype=float)
    voltage[0] = parameters.resting_potential_mv
    adaptation[0] = 0.0
    excitatory[0] = 0.0
    inhibitory[0] = 0.0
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
        # Apply events at the beginning of the current grid interval.  The
        # conductance trace therefore records an event at its canonical time
        # index, and the resulting current drives the interval that follows.
        e = excitatory[index] + float(e_counts[index]) * conductances.excitatory_peak_ns
        i = inhibitory[index] + float(i_counts[index]) * conductances.inhibitory_peak_ns
        excitatory[index] = e
        inhibitory[index] = i
        v = voltage[index]
        w = adaptation[index]
        if index < refractory_until:
            v = parameters.reset_potential_mv
            # Adaptation continues to relax during the refractory interval.
            # Holding w constant would create an unintended discontinuity in
            # the AdEx state equation.
            dw = (parameters.subthreshold_adaptation_ns * (v - parameters.resting_potential_mv) - w) / parameters.adaptation_tau_ms
            w += dt * dw
        else:
            exp_term = parameters.leak_conductance_ns * parameters.slope_factor_mv * np.exp(
                np.clip((v - parameters.exponential_threshold_mv) / parameters.slope_factor_mv, -50.0, 20.0)
            )
            leak = parameters.leak_conductance_ns * (v - parameters.resting_potential_mv)
            synaptic = e * (conductances.excitatory_reversal_mv - v) + i * (conductances.inhibitory_reversal_mv - v)
            noise = config.noise_sd_pa * np.sqrt(dt) * float(rng.normal())
            # In the AdEx equations, subthreshold adaptation enters the
            # adaptation-state equation below.  It must not be subtracted
            # a second time as a direct voltage current.
            dv = (-leak + exp_term - w + synaptic + config.holding_current_pa + noise) / parameters.capacitance_pf
            v += dt * dv
            dw = (parameters.subthreshold_adaptation_ns * (v - parameters.resting_potential_mv) - w) / parameters.adaptation_tau_ms
            w += dt * dw
            if v >= parameters.spike_peak_mv:
                spikes.append(float(time[index + 1]))
                v = parameters.reset_potential_mv
                w += parameters.spike_adaptation_pa
                # The spike is written at index + 1.  Keep the following
                # refractory_steps integration intervals refractory.
                refractory_until = index + 1 + refractory_steps
        excitatory[index + 1] = e * np.exp(-dt / conductances.excitatory_tau_ms)
        inhibitory[index + 1] = i * np.exp(-dt / conductances.inhibitory_tau_ms)
        voltage[index + 1] = v
        adaptation[index + 1] = w
    return SimulationResult(time, voltage, adaptation, excitatory, inhibitory, np.asarray(spikes, dtype=float))


def compute_metrics(result: SimulationResult, *, min_spikes: int = 3, long_pause_ms: float = 100.0) -> Mapping[str, float]:
    """Compute predefined output metrics without imputing silent cells."""

    spikes = np.asarray(result.spike_times_ms, dtype=float)
    if spikes.size < min_spikes:
        return {"spike_count": float(spikes.size), "rate_hz": float(spikes.size / (result.time_ms[-1] / 1000.0)), "isi_cv": float("nan"), "cv2": float("nan"), "long_pause_fraction": float("nan")}
    isi = np.diff(spikes)
    mean_isi = float(np.mean(isi))
    cv = float(np.std(isi, ddof=1) / mean_isi) if mean_isi > 0 and isi.size > 1 else float("nan")
    cv2 = float(np.mean(2.0 * np.abs(np.diff(isi)) / (isi[1:] + isi[:-1]))) if isi.size > 2 else float("nan")
    return {"spike_count": float(spikes.size), "rate_hz": float(spikes.size / (result.time_ms[-1] / 1000.0)), "isi_cv": cv, "cv2": cv2, "long_pause_fraction": float(np.mean(isi >= long_pause_ms))}
