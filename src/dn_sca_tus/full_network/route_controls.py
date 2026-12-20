from __future__ import annotations

"""Route-separated TUS engineering controls on one fixed scaffold."""

from typing import Mapping

from .runner import FullNetworkRunner
from .spec import FullNetworkManifest
from .tus import AcousticExposure


ROUTE_TARGETS = {
    "direct_lcn": "Lat_E_L",
    "sensory_auditory": "MF_L",
    "off_focus": "PC_L",
}


def run_route_controls(
    manifest: FullNetworkManifest,
    *,
    condition_name: str = "D_TUS",
    seed: int = 20261219,
    duration_ms: float = 20.0,
    dt_ms: float = 0.1,
    exchange_ms: float = 0.5,
    pressure_pa: float = 500.0,
    gain_nS_per_pa: float = 1e-5,
) -> dict[str, object]:
    """Run sham and three route controls with identical numerical settings."""

    if condition_name not in {"H_TUS","D_TUS"}:
        raise ValueError("select the active condition for route controls")
    runner = FullNetworkRunner(
        manifest,
        seed=seed,
        dt_ms=dt_ms,
        exchange_ms=exchange_ms,
        strict=True,
    )
    receipts = {}
    for route in ("sham", "direct_lcn", "sensory_auditory", "off_focus"):
        kwargs: dict[str, object] = {
            "duration_ms": duration_ms,
            "tus_route_override": route,
        }
        if route != "sham":
            kwargs["exposure"] = AcousticExposure(
                route,
                pressure_pa,
                480.0,
                1000.0,
                0.5,
                ROUTE_TARGETS[route],
            )
            kwargs["tus_gain_nS_per_pa"] = gain_nS_per_pa
        label = condition_name if route != "sham" else condition_name[0] + "_sham"
        receipt = runner.run(label, **kwargs)
        receipts[route] = {
            **receipt.__dict__,
            "terminal_dose": dict(receipt.terminal_dose),
            "behavior": dict(receipt.behavior),
        }
    sham_spikes = receipts["sham"]["n_spikes"]
    for route, receipt in receipts.items():
        receipt["delta_spikes_from_sham"] = receipt["n_spikes"] - sham_spikes
    return {
        "condition": condition_name,
        "seed": seed,
        "duration_ms": duration_ms,
        "pressure_pa": pressure_pa,
        "gain_nS_per_pa": gain_nS_per_pa,
        "receipts": receipts,
        "claim_boundary": "Route contrast is an engineering plumbing test. It does not identify direct cellular, auditory or off-focus biological mechanisms.",
    }
