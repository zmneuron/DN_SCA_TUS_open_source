"""Fail-closed thermal-route contract for DN-SCA-TUS.

The canonical reduced network does not currently register a thermal route.
This module deliberately stops before the network runner.  It validates the
minimum provenance needed for a future temperature-matched control and never
turns an absent or synthetic temperature trace into a conductance or current.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from numbers import Real
from typing import Mapping


class ThermalRouteBlockedError(ValueError):
    """Raised when a thermal route cannot be admitted by the evidence gate."""


_ROUTE = "thermal"
_ALLOWED_TARGETS = frozenset({"Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "PC_L", "IO_L"})
_VALID_METHODS = frozenset({"measured_in_situ", "validated_bioheat_simulation"})
_VALID_EVIDENCE = frozenset({"measured", "validated_simulation"})


def _sha256_or_none(value: object, *, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) != 64:
        raise ThermalRouteBlockedError(f"{field} must be a lowercase SHA-256 digest or null")
    if any(char not in "0123456789abcdef" for char in value):
        raise ThermalRouteBlockedError(f"{field} must be a lowercase SHA-256 digest or null")
    return value


def _identifier_or_none(value: object, *, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ThermalRouteBlockedError(f"{field} must be a non-empty string or null")
    return value


@dataclass(frozen=True)
class ThermalExposure:
    """Temperature provenance for a potential thermal control.

    ``delta_t_trace_id`` identifies a measured or independently validated
    temperature time series.  It is intentionally not a temperature value and
    cannot be converted to a neural drive by this contract.
    """

    delta_t_trace_id: str | None
    calibration_id: str | None
    target_populations: tuple[str, ...]
    evidence_sha256: str | None
    protocol_sha256: str | None
    method: str | None
    evidence_label: str | None
    max_delta_t_c: float | None
    synthetic: bool = False

    def validate(self) -> None:
        _identifier_or_none(self.delta_t_trace_id, field="delta_t_trace_id")
        _identifier_or_none(self.calibration_id, field="calibration_id")
        if not self.target_populations:
            raise ThermalRouteBlockedError("thermal route requires at least one target population")
        if len(set(self.target_populations)) != len(self.target_populations):
            raise ThermalRouteBlockedError("thermal targets must be unique")
        if any(target not in _ALLOWED_TARGETS for target in self.target_populations):
            raise ThermalRouteBlockedError("thermal target is outside the declared contract")
        if self.max_delta_t_c is not None:
            if isinstance(self.max_delta_t_c, bool) or not isinstance(self.max_delta_t_c, Real):
                raise ThermalRouteBlockedError("max_delta_t_c must be a real number or null")
            if not math.isfinite(float(self.max_delta_t_c)):
                raise ThermalRouteBlockedError("max_delta_t_c must be finite or null")
            if self.max_delta_t_c < 0:
                raise ThermalRouteBlockedError("max_delta_t_c cannot be negative")
        _sha256_or_none(self.evidence_sha256, field="evidence_sha256")
        _sha256_or_none(self.protocol_sha256, field="protocol_sha256")
        if not isinstance(self.synthetic, bool):
            raise ThermalRouteBlockedError("synthetic must be boolean")


@dataclass(frozen=True)
class ThermalRouteResult:
    """A blocked thermal query with explicit reasons and no neural drive."""

    route: str
    status: str
    blocked_reasons: tuple[str, ...]
    exposure: Mapping[str, object]
    signed_current_pa: Mapping[str, float]
    conductances_nS: Mapping[str, Mapping[str, float | None]]
    biological_validation: bool = False

    def receipt(self) -> dict[str, object]:
        return asdict(self)


def evaluate_thermal_route(exposure: ThermalExposure) -> ThermalRouteResult:
    """Validate a thermal exposure and return a fail-closed result.

    Even a structurally valid measured trace remains blocked until a
    cell-specific thermal response surface and an independently validated
    backend adapter are supplied.  No pressure, temperature or gain is mapped
    to pA/nS here.
    """

    exposure.validate()
    reasons: list[str] = []
    if exposure.delta_t_trace_id is None:
        reasons.append("NO_THERMAL_TRACE")
    if exposure.calibration_id is None:
        reasons.append("NO_THERMAL_CALIBRATION")
    if exposure.evidence_sha256 is None or exposure.protocol_sha256 is None:
        reasons.append("NO_THERMAL_PROVENANCE")
    if exposure.method not in _VALID_METHODS:
        reasons.append("UNSUPPORTED_THERMAL_METHOD")
    if exposure.evidence_label not in _VALID_EVIDENCE:
        reasons.append("UNVERIFIED_THERMAL_EVIDENCE")
    if exposure.synthetic:
        reasons.append("SYNTHETIC_THERMAL_INPUT")
    # This remains a separate gate even when the acoustic record is complete.
    reasons.extend(("NO_CELL_THERMAL_RESPONSE_SURFACE", "BACKEND_THERMAL_ADAPTER_BLOCKED"))
    return ThermalRouteResult(
        route=_ROUTE,
        status="blocked",
        blocked_reasons=tuple(dict.fromkeys(reasons)),
        exposure=asdict(exposure),
        signed_current_pa={},
        conductances_nS={},
    )


__all__ = [
    "ThermalExposure",
    "ThermalRouteBlockedError",
    "ThermalRouteResult",
    "evaluate_thermal_route",
]
