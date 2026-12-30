"""Unified five-route TUS contract with explicit execution boundaries.

The canonical reduced-network manifest registers four routes that can reach the
runner: sham, direct-LCN, sensory-auditory and off-focus.  Thermal is part of
the scientific competitor set, but it remains an isolated fail-closed route
until a temperature trace, calibration provenance and cell-specific thermal
response surface exist.  This catalog makes that distinction machine-readable
without adding a thermal route to the canonical manifest or mapping temperature
to current/conductance.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .spec import FullNetworkManifest


@dataclass(frozen=True)
class TUSRouteContract:
    route: str
    target_populations: tuple[str, ...]
    execution_layer: str
    status: str
    manifest_registered: bool
    blocked_reasons: tuple[str, ...] = ()

    def receipt(self) -> dict[str, object]:
        return {
            "route": self.route,
            "target_populations": list(self.target_populations),
            "execution_layer": self.execution_layer,
            "status": self.status,
            "manifest_registered": self.manifest_registered,
            "blocked_reasons": list(self.blocked_reasons),
            "biological_validation": False,
            "real_samples": 0,
            "animal_count": 0,
        }


ROUTE_CATALOG: Mapping[str, TUSRouteContract] = {
    "sham": TUSRouteContract(
        "sham", (), "canonical_runner", "executable", True,
    ),
    "direct_lcn": TUSRouteContract(
        "direct_lcn", ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"),
        "canonical_runner", "executable", True,
    ),
    "sensory_auditory": TUSRouteContract(
        "sensory_auditory", ("MF_L", "IO_L"),
        "canonical_runner", "executable_representative_only", True,
        ("IO_L_population_field_uncovered",),
    ),
    "off_focus": TUSRouteContract(
        "off_focus", ("PC_L", "IO_L", "CFA_L23E_R"),
        "canonical_runner", "executable_representative_only", True,
        ("multi_population_field_map_required",),
    ),
    "thermal": TUSRouteContract(
        "thermal", ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "PC_L", "IO_L"),
        "isolated_thermal_contract", "blocked", False,
        (
            "NO_THERMAL_TRACE",
            "NO_THERMAL_CALIBRATION",
            "NO_CELL_THERMAL_RESPONSE_SURFACE",
            "BACKEND_THERMAL_ADAPTER_BLOCKED",
        ),
    ),
}


def route_catalog() -> tuple[TUSRouteContract, ...]:
    """Return the five declared competitors in a stable order."""

    return tuple(ROUTE_CATALOG[name] for name in (
        "sham", "direct_lcn", "sensory_auditory", "off_focus", "thermal",
    ))


def audit_route_catalog(manifest: FullNetworkManifest) -> dict[str, object]:
    """Check that the manifest covers only the four executable routes.

    This is a provenance check.  It does not authorize a route or create a
    biological response model.
    """

    manifest_routes = {row.route for row in manifest.tus_routes}
    expected_registered = {
        name for name, contract in ROUTE_CATALOG.items() if contract.manifest_registered
    }
    checks = {
        "five_competitors_declared": set(ROUTE_CATALOG) == {
            "sham", "direct_lcn", "sensory_auditory", "off_focus", "thermal",
        },
        "manifest_has_exactly_four_executable_routes": manifest_routes == expected_registered,
        "thermal_not_in_manifest": "thermal" not in manifest_routes,
        "thermal_is_blocked": ROUTE_CATALOG["thermal"].status == "blocked",
        "all_global_boundaries_closed": all(
            contract.receipt()["biological_validation"] is False
            and contract.receipt()["real_samples"] == 0
            and contract.receipt()["animal_count"] == 0
            for contract in route_catalog()
        ),
    }
    return {
        "schema": "tus-five-route-catalog-audit/1",
        "routes": [contract.receipt() for contract in route_catalog()],
        "manifest_routes": sorted(manifest_routes),
        "checks": checks,
        "passed": all(checks.values()),
        "claim_boundary": (
            "The catalog separates executable engineering routes from the blocked thermal "
            "competitor. It does not identify direct cellular effects or TUS efficacy."
        ),
        "disease_profile": "SCA_unspecified",
        "scientific_completion": False,
    }


def require_executable_route(route: str) -> TUSRouteContract:
    """Return a route only when its execution layer is currently available."""

    try:
        contract = ROUTE_CATALOG[route]
    except KeyError as exc:
        raise ValueError(f"unknown TUS route: {route}") from exc
    if contract.status == "blocked":
        raise RuntimeError(
            f"TUS route {route} is blocked: {', '.join(contract.blocked_reasons)}"
        )
    return contract


__all__ = [
    "ROUTE_CATALOG",
    "TUSRouteContract",
    "audit_route_catalog",
    "require_executable_route",
    "route_catalog",
]
