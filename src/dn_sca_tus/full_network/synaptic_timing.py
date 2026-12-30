"""Event-time short-term depression for PC→LCN mechanism probes.

This small, deterministic module makes the missing mechanism explicit.  The
PC→CN synapse is not represented only by a static weight.  Telgkamp & Raman
(2002, DOI 10.1523/JNEUROSCI.22-19-08447.2002) measured frequency-dependent
depression and recovery on approximately 0.1 s and 10 s scales.  The function
below therefore accepts an event train and returns release fractions.  It is a
calibration layer until the event train and parameters are measured in the
chosen age/subtype.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import exp, isfinite
from typing import Iterable


@dataclass(frozen=True)
class ShortTermDepression:
    release_probability: float
    recovery_tau_ms: float
    facilitation_tau_ms: float = 0.0
    initial_resources: float = 1.0
    initial_utilization: float | None = None

    def validate(self) -> None:
        values = (self.release_probability, self.recovery_tau_ms,
                  self.facilitation_tau_ms, self.initial_resources)
        if not all(isfinite(float(v)) for v in values):
            raise ValueError("short-term parameters must be finite")
        if not 0 < self.release_probability <= 1 or self.recovery_tau_ms <= 0 or self.facilitation_tau_ms < 0 or not 0 <= self.initial_resources <= 1:
            raise ValueError("invalid short-term depression parameters")
        if self.initial_utilization is not None and not 0 <= self.initial_utilization <= 1:
            raise ValueError("initial utilization must be in [0,1]")


def release_fractions(event_times_ms: Iterable[float], params: ShortTermDepression) -> tuple[float, ...]:
    """Return one released-resource fraction per presynaptic event.

    Events are represented on a common physical time axis.  No interpolation
    or event reordering is performed.  A repeated timestamp is rejected so
    that an artificial zero interval cannot manufacture a depression effect.
    """

    params.validate()
    times = tuple(float(t) for t in event_times_ms)
    if any(not isfinite(t) or t < 0 for t in times) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("event times must be finite, non-negative and strictly increasing")
    x = float(params.initial_resources)
    u = float(params.initial_utilization if params.initial_utilization is not None else params.release_probability)
    last = None
    out: list[float] = []
    for time in times:
        if last is not None:
            dt = time - last
            x = 1.0 - (1.0 - x) * exp(-dt / params.recovery_tau_ms)
            if params.facilitation_tau_ms > 0:
                u = params.release_probability + (u - params.release_probability) * exp(-dt / params.facilitation_tau_ms)
            else:
                u = params.release_probability
        released = u * x
        out.append(released)
        x -= released
        last = time
    return tuple(out)


def effective_event_weights(
    event_times_ms: Iterable[float], baseline_peak_nS: float, params: ShortTermDepression
) -> tuple[float, ...]:
    if isinstance(baseline_peak_nS, bool) or not isfinite(float(baseline_peak_nS)) or baseline_peak_nS < 0:
        raise ValueError("baseline peak conductance must be finite and non-negative")
    return tuple(float(baseline_peak_nS) * value for value in release_fractions(event_times_ms, params))


def timing_receipt(event_times_ms: Iterable[float], baseline_peak_nS: float, params: ShortTermDepression) -> dict[str, object]:
    times = tuple(float(t) for t in event_times_ms)
    weights = effective_event_weights(times, baseline_peak_nS, params)
    return {
        "schema": "pc-lcn-short-term-depression/1",
        "parameters": asdict(params),
        "event_count": len(times),
        "event_times_ms": list(times),
        "effective_peak_nS": list(weights),
        "mean_effective_peak_nS": sum(weights) / len(weights) if weights else None,
        "event_time_source": "explicit_common_time_axis_required",
        "evidence_label": "engineering_until_age_subtype_matched_IPSC_fit",
        "biological_validation": False,
    }

