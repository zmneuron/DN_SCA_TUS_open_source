from __future__ import annotations

"""Four-state mechanism exchange on the fixed full-network scaffold.

The exchange is an engineering decomposition.  It answers how much the
selected network readout changes when the input-side and intrinsic-side
parameter sets are swapped under identical numerical settings.  It cannot
identify which mechanism is biologically true without independent data.
"""

from dataclasses import dataclass
from typing import Mapping

import numpy as np

from .backend import NeuralCircuit, PORTS
from .spec import FullNetworkManifest
from .tus import AcousticExposure


@dataclass(frozen=True)
class NetworkState:
    """One input/intrinsic combination for the four-state exchange."""

    name: str
    pathway_overrides: Mapping[str, float]
    intrinsic_overrides: Mapping[str, Mapping[str, float]]
    tus_route: str = "sham"
    exposure: AcousticExposure | None = None
    tus_gain_nS_per_pa: float = 0.0


@dataclass(frozen=True)
class NetworkMechanismResult:
    """Readouts and additive/interaction decomposition for one metric."""

    metric: str
    readouts: Mapping[str, float]
    terminal_dose: Mapping[str, Mapping[str, float]]
    delta_input: float
    delta_intrinsic: float
    delta_total: float
    interaction: float
    evidence_label: str = "engineering_decomposition"


def _run_state(
    manifest: FullNetworkManifest,
    state: NetworkState,
    *,
    seed: int,
    duration_ms: float,
    dt_ms: float,
    exchange_ms: float,
) -> tuple[float, dict[str, float]]:
    if state.tus_gain_nS_per_pa < 0 or not np.isfinite(state.tus_gain_nS_per_pa):
        raise ValueError("tus_gain_nS_per_pa must be finite and non-negative")
    if duration_ms <= 0 or not np.isfinite(duration_ms):
        raise ValueError("duration_ms must be finite and positive")
    if exchange_ms <= 0 or not np.isfinite(exchange_ms):
        raise ValueError("exchange_ms must be finite and positive")
    if not np.isclose(round(duration_ms / exchange_ms) * exchange_ms, duration_ms, rtol=0.0, atol=1e-9):
        raise ValueError("duration_ms must be an integer multiple of exchange_ms")
    if state.exposure is not None and state.exposure.route != state.tus_route:
        raise ValueError("state exposure route does not match state tus_route")
    routes = {route.route: route for route in manifest.tus_routes}
    if state.tus_route not in routes:
        raise ValueError(f"unknown state TUS route: {state.tus_route}")
    if state.tus_route == "sham" and state.exposure is not None:
        raise ValueError("sham state cannot receive an acoustic exposure")
    targets = routes[state.tus_route].target_populations
    if state.exposure is not None:
        if (
            not np.isfinite(state.exposure.pressure_pa)
            or state.exposure.pressure_pa < 0
            or not np.isfinite(state.exposure.carrier_frequency_khz)
            or state.exposure.carrier_frequency_khz <= 0
            or not np.isfinite(state.exposure.pulse_repetition_hz)
            or state.exposure.pulse_repetition_hz <= 0
            or not np.isfinite(state.exposure.duty_cycle)
            or not 0 < state.exposure.duty_cycle <= 1
        ):
            raise ValueError("invalid acoustic exposure")
        if state.exposure.target_population not in targets:
            raise ValueError("acoustic exposure target is not in the selected TUS route")
    backend = NeuralCircuit(
        seed=seed,
        mode="MP",
        dt_ms=dt_ms,
        exchange_ms=exchange_ms,
        overrides=state.pathway_overrides,
        intrinsic_overrides=state.intrinsic_overrides,
    )
    try:
        n_blocks = int(round(duration_ms / exchange_ms))
        for _ in range(n_blocks):
            if state.exposure is not None and state.tus_gain_nS_per_pa > 0:
                weight = float(state.exposure.pressure_pa * state.tus_gain_nS_per_pa)
                for target in targets:
                    if target not in backend._lookup:
                        continue
                    for local_id in range(len(backend._lookup[target])):
                        backend.inject(target, local_id, 1, PORTS.index("EX"), weight)
            backend.advance(np.zeros(4), 0.0, np.zeros((4, 4)), np.zeros(4))
        spike_times, _ = backend.spikes()
        return float(len(spike_times)), backend.terminal_dose()
    finally:
        backend.close()


def four_network_exchange(
    manifest: FullNetworkManifest,
    *,
    disease_input: NetworkState,
    tus_input: NetworkState,
    disease_intrinsic: Mapping[str, Mapping[str, float]],
    tus_intrinsic: Mapping[str, Mapping[str, float]],
    seed: int = 20261219,
    duration_ms: float = 20.0,
    dt_ms: float = 0.1,
    exchange_ms: float = 0.5,
    metric: str = "spike_count",
) -> NetworkMechanismResult:
    """Run DD, UD, DU and UU with one fixed scaffold and one seed.

    ``disease_input`` and ``tus_input`` define the input-side state S.  The
    two intrinsic mappings define M.  The four readouts are
    ``DD=F(S_D,M_D)``, ``UD=F(S_U,M_D)``, ``DU=F(S_D,M_U)`` and
    ``UU=F(S_U,M_U)``.  Only ``spike_count`` is currently exposed because the
    runner's receipt is intentionally conservative.  The algebra is exact for
    any finite readouts and does not imply causal identification.
    """
    if metric != "spike_count":
        raise ValueError("unsupported network mechanism metric")
    manifest.validate()
    states = {
        "DD": NetworkState("DD", disease_input.pathway_overrides, disease_intrinsic,
                           disease_input.tus_route, disease_input.exposure, disease_input.tus_gain_nS_per_pa),
        "UD": NetworkState("UD", tus_input.pathway_overrides, disease_intrinsic,
                           tus_input.tus_route, tus_input.exposure, tus_input.tus_gain_nS_per_pa),
        "DU": NetworkState("DU", disease_input.pathway_overrides, tus_intrinsic,
                           disease_input.tus_route, disease_input.exposure, disease_input.tus_gain_nS_per_pa),
        "UU": NetworkState("UU", tus_input.pathway_overrides, tus_intrinsic,
                           tus_input.tus_route, tus_input.exposure, tus_input.tus_gain_nS_per_pa),
    }
    readouts: dict[str, float] = {}
    dose: dict[str, Mapping[str, float]] = {}
    for name, state in states.items():
        readouts[name], dose[name] = _run_state(
            manifest,
            state,
            seed=seed,
            duration_ms=duration_ms,
            dt_ms=dt_ms,
            exchange_ms=exchange_ms,
        )
    delta_input = readouts["UD"] - readouts["DD"]
    delta_intrinsic = readouts["DU"] - readouts["DD"]
    delta_total = readouts["UU"] - readouts["DD"]
    interaction = readouts["UU"] - readouts["UD"] - readouts["DU"] + readouts["DD"]
    return NetworkMechanismResult(
        metric=metric,
        readouts=readouts,
        terminal_dose=dose,
        delta_input=delta_input,
        delta_intrinsic=delta_intrinsic,
        delta_total=delta_total,
        interaction=interaction,
    )
