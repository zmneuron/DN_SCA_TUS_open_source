from __future__ import annotations

"""Route-separated TUS engineering controls on one fixed scaffold."""

from math import isfinite
from typing import Mapping

from .runner import FullNetworkRunner
from .spec import FullNetworkManifest
from .tus import AcousticExposure
from .tus_bidirectional import (
    AcousticCalibration,
    BidirectionalTUSRequest,
    CellTypeTransfer,
    evaluate_bidirectional_tus,
)


ROUTE_TARGETS = {
    "direct_lcn": "Lat_E_L",
    "sensory_auditory": "MF_L",
    "off_focus": "PC_L",
}


def _route_target_coverage(
    manifest: FullNetworkManifest, route: str, representative_target: str,
) -> dict[str, object]:
    """Return the declared-versus-delivered target contract for one route.

    ``AcousticExposure`` currently represents one target population.  Keeping
    this ledger at the route boundary prevents the sensory route's declared
    ``IO_L`` target from being silently treated as exposed when only the
    representative ``MF_L`` target is scheduled.  The helper is deliberately
    independent of the runner so it can be checked before any network state is
    created.
    """

    declared_by_route = {row.route: tuple(row.target_populations) for row in manifest.tus_routes}
    if route not in declared_by_route or route == "sham":
        raise ValueError("route target coverage requires a declared non-sham route")
    declared = declared_by_route[route]
    if representative_target not in declared:
        raise ValueError("representative target is not declared by the selected route")
    uncovered = tuple(target for target in declared if target != representative_target)
    return {
        "declared_targets": list(declared),
        "representative_target": representative_target,
        "uncovered_declared_targets": list(uncovered),
        "coverage_mode": "representative_target_only",
        "multi_population_field_implemented": False,
    }


def run_bidirectional_route_control(
    manifest: FullNetworkManifest,
    *,
    request: BidirectionalTUSRequest,
    transfers: Mapping[str, CellTypeTransfer],
    acoustic_calibration: AcousticCalibration | None = None,
    source_registry: object | None = None,
    condition_name: str = "D_TUS",
    seed: int = 20261219,
    dt_ms: float = 0.1,
    exchange_ms: float = 0.5,
    allow_representative_only_synthetic: bool = False,
) -> dict[str, object]:
    """Run one route against sham with independently signed cell responses.

    This is the route-level counterpart to ``evaluate_bidirectional_tus``.
    Every requested target needs its own transfer row.  The function refuses
    incomplete or biphasic transfers because a biphasic response requires a
    measured waveform and recovery model rather than a zero net current.
    The returned contrast remains an engineering route comparison and carries
    no treatment or direct-cell-effect claim.
    """

    if condition_name not in {"H_TUS", "D_TUS"}:
        raise ValueError("select H_TUS or D_TUS for a route control")
    if type(allow_representative_only_synthetic) is not bool:
        raise ValueError("allow_representative_only_synthetic must be a boolean")
    result = evaluate_bidirectional_tus(
        request, transfers, acoustic_calibration, source_registry=source_registry,
    )
    if result.status == "unparameterized_missing_cell_transfer":
        raise ValueError("cell transfer calibration is incomplete")
    if result.status == "unparameterized_pending_cell_transfer":
        raise ValueError("cell transfer calibration is pending")
    if result.status == "unparameterized_missing_acoustic_calibration":
        raise ValueError("acoustic calibration is incomplete")
    if result.status == "biphasic_waveform_required":
        raise ValueError("biphasic route control requires an explicit measured waveform")
    # The current runner schedules one representative acoustic exposure target.
    # A multi-target non-synthetic request would therefore combine independently
    # calibrated cell responses without a population-wise field map.  Keep this
    # path fail-closed until each declared target has its own registered field
    # and timing exposure.  Synthetic fixtures remain available for engineering
    # route tests and retain their explicit coverage ledger below.
    if len(request.targets) > 1 and result.evidence_label == "synthetic" and not allow_representative_only_synthetic:
        raise ValueError(
            "multi-target synthetic route control requires a population-wise field map "
            "or explicit representative-only opt-in"
        )
    if result.evidence_label in {"cell_response", "animal"} and len(request.targets) > 1:
        raise ValueError(
            "population-wise acoustic field map is required for multi-target non-synthetic route control"
        )
    route_targets = {
        row.route: set(row.target_populations) for row in manifest.tus_routes
    }
    if request.route not in route_targets:
        raise ValueError("requested route is not declared by the manifest")
    if set(request.targets) - route_targets[request.route]:
        raise ValueError("transfer targets are not declared by the selected route")
    if request.duration_ms <= 0:
        raise ValueError("request duration must be positive")
    runner = FullNetworkRunner(
        manifest, seed=seed, dt_ms=dt_ms, exchange_ms=exchange_ms, strict=True
    )
    exposure = AcousticExposure(
        request.route,
        request.pressure_pa,
        request.carrier_frequency_khz,
        request.pulse_repetition_hz,
        request.duty_cycle,
        request.targets[0],
        stop_ms=request.duration_ms,
    )
    active = runner.run(
        condition_name,
        duration_ms=request.duration_ms,
        tus_route_override=request.route,
        exposure=exposure,
        tus_signed_current_pa=result.signed_current_pa,
        tus_current_evidence_label=result.evidence_label,
        tus_acoustic_calibration=acoustic_calibration,
    )
    sham = runner.run(
        condition_name[0] + "_sham",
        duration_ms=request.duration_ms,
    )
    active_dict = {
        **active.__dict__,
        "terminal_dose": dict(active.terminal_dose),
        "behavior": dict(active.behavior),
    }
    sham_dict = {
        **sham.__dict__,
        "terminal_dose": dict(sham.terminal_dose),
        "behavior": dict(sham.behavior),
    }
    active_dict["delta_spikes_from_sham"] = active.n_spikes - sham.n_spikes
    # The signed population-current path may contain several independently
    # calibrated rows, while AcousticExposure still schedules one
    # representative field target.  Keep these ledgers separate so a route
    # contrast cannot be read as a multi-population acoustic-field result.
    representative_target = request.targets[0]
    declared_route_targets = route_targets[request.route]
    active_dict["tus_field_coverage"] = {
        "mode": "single_declared_target" if len(request.targets) == 1 else "representative_target_only",
        "acoustic_exposure_target": representative_target,
        "signed_transfer_targets": list(request.targets),
        "signed_transfer_targets_without_acoustic_target": list(request.targets[1:]),
        "declared_route_targets_without_acoustic_target": sorted(
            declared_route_targets - {representative_target}
        ),
        "multi_population_field_implemented": False,
        "representative_only_synthetic_opt_in": bool(
            len(request.targets) > 1 and result.evidence_label == "synthetic"
            and allow_representative_only_synthetic
        ),
    }
    return {
        "schema": "bidirectional-route-control/1",
        "condition": condition_name,
        "seed": seed,
        "request": result.receipt(),
        "receipts": {"sham": sham_dict, request.route: active_dict},
        "claim_boundary": (
            "Signed route contrast is an engineering control. It does not "
            "identify direct cellular, auditory, thermal or therapeutic effects. "
            "When multiple signed transfer rows are supplied, the acoustic "
            "exposure remains representative-target-only unless a separate "
            "population-wise field map is provided."
        ),
    }


def run_route_controls(
    manifest: FullNetworkManifest,
    *,
    condition_name: str = "D_TUS",
    seed: int = 20261219,
    duration_ms: float = 20.0,
    dt_ms: float = 0.1,
    exchange_ms: float = 0.5,
    pressure_pa: float | None = None,
    gain_nS_per_pa: float | None = None,
    synthetic_opt_in: bool = False,
) -> dict[str, object]:
    """Run sham and three route controls with identical numerical settings.

    Non-sham controls are synthetic engineering fixtures until pressure,
    timing and cell transfer functions are calibrated.  They therefore need
    an explicit opt-in.  Omitting the pressure and gain while opting in keeps
    the historical 500 Pa / 1e-5 nS-per-Pa fixture available for regression
    tests without making it an implicit dose.
    """

    if condition_name not in {"H_TUS","D_TUS"}:
        raise ValueError("select the active condition for route controls")
    if type(synthetic_opt_in) is not bool:
        raise ValueError("synthetic_opt_in must be a boolean")
    if not synthetic_opt_in:
        raise ValueError(
            "route controls are synthetic until acoustic calibration; pass synthetic_opt_in=True"
        )
    if pressure_pa is None:
        pressure_pa = 500.0
    if gain_nS_per_pa is None:
        gain_nS_per_pa = 1e-5
    if (
        isinstance(pressure_pa, bool)
        or isinstance(gain_nS_per_pa, bool)
        or not isinstance(pressure_pa, (int, float))
        or not isinstance(gain_nS_per_pa, (int, float))
        or not isfinite(float(pressure_pa))
        or not isfinite(float(gain_nS_per_pa))
        or pressure_pa < 0
        or gain_nS_per_pa < 0
    ):
        raise ValueError("synthetic pressure and gain must be numeric")
    runner = FullNetworkRunner(
        manifest,
        seed=seed,
        dt_ms=dt_ms,
        exchange_ms=exchange_ms,
        strict=True,
    )
    receipts = {}
    coverage = {}
    for route in ("sham", "direct_lcn", "sensory_auditory", "off_focus"):
        kwargs: dict[str, object] = {
            "duration_ms": duration_ms,
            "tus_route_override": route,
        }
        if route != "sham":
            coverage[route] = _route_target_coverage(
                manifest, route, ROUTE_TARGETS[route]
            )
            kwargs["exposure"] = AcousticExposure(
                route,
                pressure_pa,
                480.0,
                1000.0,
                0.5,
                ROUTE_TARGETS[route],
            )
            kwargs["tus_gain_nS_per_pa"] = gain_nS_per_pa
            kwargs["synthetic_opt_in"] = synthetic_opt_in
        label = condition_name if route != "sham" else condition_name[0] + "_sham"
        receipt = runner.run(label, **kwargs)
        receipts[route] = {
            **receipt.__dict__,
            "terminal_dose": dict(receipt.terminal_dose),
            "behavior": dict(receipt.behavior),
        }
        if route != "sham":
            receipts[route]["tus_field_coverage"] = dict(coverage[route])
    sham_spikes = receipts["sham"]["n_spikes"]
    for route, receipt in receipts.items():
        receipt["delta_spikes_from_sham"] = receipt["n_spikes"] - sham_spikes
    return {
        "condition": condition_name,
        "seed": seed,
        "duration_ms": duration_ms,
        "pressure_pa": pressure_pa,
        "gain_nS_per_pa": gain_nS_per_pa,
        "synthetic_opt_in": synthetic_opt_in,
        "receipts": receipts,
        "tus_field_coverage": coverage,
        "claim_boundary": "Route contrast is an engineering plumbing test. It does not identify direct cellular, auditory or off-focus biological mechanisms.",
    }
