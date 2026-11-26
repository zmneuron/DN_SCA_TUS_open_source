from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping


MAX_OPTIMIZATION_ROUNDS = 3


class OptimizationContractError(ValueError):
    pass


class OptimizationLayer(str, Enum):
    FIELD = "field"
    RESPONSE = "response"
    PROTOCOL = "protocol"
    NETWORK = "network"


FIELD_PARAMETER_WHITELIST = frozenset(
    {
        "transducer_x_mm",
        "transducer_y_mm",
        "transducer_z_mm",
        "incidence_azimuth_deg",
        "incidence_elevation_deg",
        "coupling_distance_mm",
        "carrier_frequency_hz",
        "source_pressure_kpa",
    }
)

RESPONSE_PARAMETER_WHITELIST = frozenset(
    {
        f"{cell_type}__{parameter}"
        for cell_type in ("dn_e", "dn_i_local", "dn_i_no")
        for parameter in (
            "during_current_pa",
            "post_current_pa",
            "post_decay_tau_ms",
            "locking_scale",
            "adaptation_scale",
        )
    }
)

PROTOCOL_PARAMETER_WHITELIST = frozenset(
    {
        "pressure_kpa",
        "carrier_frequency_hz",
        "prf_hz",
        "duty_cycle_fraction",
        "pulse_width_ms",
        "train_duration_ms",
        "inter_train_interval_ms",
    }
)

NETWORK_PARAMETER_WHITELIST = frozenset(
    {
        f"{cell_type}__{parameter}"
        for cell_type in ("dn_e", "dn_i_local", "dn_i_no")
        for parameter in ("adapter_scale", "post_effect_tau_ms")
    }
)

PARAMETER_WHITELISTS = MappingProxyType(
    {
        OptimizationLayer.FIELD: FIELD_PARAMETER_WHITELIST,
        OptimizationLayer.RESPONSE: RESPONSE_PARAMETER_WHITELIST,
        OptimizationLayer.PROTOCOL: PROTOCOL_PARAMETER_WHITELIST,
        OptimizationLayer.NETWORK: NETWORK_PARAMETER_WHITELIST,
    }
)


@dataclass(frozen=True)
class ParameterBound:
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if self.lower >= self.upper:
            raise OptimizationContractError("Parameter lower bound must be less than upper bound")

    def contains(self, value: float) -> bool:
        return self.lower <= float(value) <= self.upper


@dataclass(frozen=True)
class LayerOptimizationContract:
    layer: OptimizationLayer
    parameter_bounds: Mapping[str, ParameterBound]
    max_rounds: int = MAX_OPTIMIZATION_ROUNDS
    evidence_mode: str = "formal"

    def __post_init__(self) -> None:
        bounds = dict(self.parameter_bounds)
        if not bounds:
            raise OptimizationContractError("At least one optimization parameter is required")
        unknown = sorted(set(bounds) - PARAMETER_WHITELISTS[self.layer])
        if unknown:
            raise OptimizationContractError(
                f"Parameters are not allowed for {self.layer.value}: {', '.join(unknown)}"
            )
        if not 1 <= int(self.max_rounds) <= MAX_OPTIMIZATION_ROUNDS:
            raise OptimizationContractError(
                f"max_rounds must be between 1 and {MAX_OPTIMIZATION_ROUNDS}"
            )
        if self.evidence_mode not in {"formal", "hypothesis_only"}:
            raise OptimizationContractError("evidence_mode must be formal or hypothesis_only")
        object.__setattr__(self, "parameter_bounds", MappingProxyType(bounds))

    @property
    def parameter_names(self) -> tuple[str, ...]:
        return tuple(sorted(self.parameter_bounds))

    def validate_parameters(self, parameters: Mapping[str, float]) -> dict[str, float]:
        observed = set(parameters)
        expected = set(self.parameter_bounds)
        if observed != expected:
            missing = sorted(expected - observed)
            unknown = sorted(observed - expected)
            details = []
            if missing:
                details.append(f"missing={','.join(missing)}")
            if unknown:
                details.append(f"unknown={','.join(unknown)}")
            raise OptimizationContractError("Parameter set does not match contract: " + "; ".join(details))
        normalized = {name: float(parameters[name]) for name in self.parameter_names}
        outside = [
            name
            for name, value in normalized.items()
            if not self.parameter_bounds[name].contains(value)
        ]
        if outside:
            raise OptimizationContractError(
                "Initial parameters are outside allowed bounds: " + ", ".join(outside)
            )
        return normalized


def build_layer_contract(
    layer: OptimizationLayer | str,
    parameter_bounds: Mapping[str, tuple[float, float] | ParameterBound],
    *,
    max_rounds: int = MAX_OPTIMIZATION_ROUNDS,
    evidence_mode: str = "formal",
) -> LayerOptimizationContract:
    normalized_layer = OptimizationLayer(layer)
    normalized_bounds = {
        name: value if isinstance(value, ParameterBound) else ParameterBound(*value)
        for name, value in parameter_bounds.items()
    }
    return LayerOptimizationContract(
        layer=normalized_layer,
        parameter_bounds=normalized_bounds,
        max_rounds=max_rounds,
        evidence_mode=evidence_mode,
    )


def allowed_parameters(layer: OptimizationLayer | str) -> tuple[str, ...]:
    return tuple(sorted(PARAMETER_WHITELISTS[OptimizationLayer(layer)]))
