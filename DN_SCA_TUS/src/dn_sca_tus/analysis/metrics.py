from __future__ import annotations

from typing import Mapping


def require_rate_denominator(spike_count: int, population_count: int, duration_ms: float) -> float:
    if population_count <= 0 or duration_ms <= 0:
        raise ValueError("population count and duration must be positive")
    return float(spike_count) / population_count / (duration_ms / 1000.0)


def four_condition_contrasts(results: Mapping[str, Mapping[str, Mapping[str, float]]], population: str) -> dict[str, float]:
    h0 = float(results["Healthy_sham"]["mean_rate_hz"][population])
    h1 = float(results["Healthy_TUS"]["mean_rate_hz"][population])
    s0 = float(results["SCA_sham"]["mean_rate_hz"][population])
    s1 = float(results["SCA_TUS"]["mean_rate_hz"][population])
    return {
        "disease_effect_sham_hz": s0 - h0,
        "healthy_tus_effect_hz": h1 - h0,
        "sca_tus_effect_hz": s1 - s0,
        "state_dependent_delta_delta_hz": (s1 - s0) - (h1 - h0),
    }
