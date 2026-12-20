from __future__ import annotations

"""Four-state mechanism exchange on the fixed full-network scaffold.

The exchange is an engineering decomposition.  It answers how much the
selected network readout changes when the input-side and intrinsic-side
parameter sets are swapped under identical numerical settings.  It cannot
identify which mechanism is biologically true without independent data.
"""

from dataclasses import asdict, dataclass
from collections import defaultdict
from typing import Mapping

import numpy as np

from .runner import FullNetworkRunner, DiseaseProfile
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
    population_readouts: Mapping[str, Mapping[str, Mapping[str, float]]]
    terminal_dose: Mapping[str, Mapping[str, float]]
    delta_input: float
    delta_intrinsic: float
    delta_total: float
    interaction: float
    evidence_label: str = "engineering_decomposition"

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-safe receipt, preserving undefined metrics as null.

        Short engineering windows often leave interval metrics undefined. The
        Python representation uses NaN for those values, while JSON receipts
        must use ``null`` so downstream readers do not mistake NaN for a
        measured zero.
        """

        def normalize(value: object) -> object:
            if isinstance(value, float):
                return value if np.isfinite(value) else None
            if isinstance(value, Mapping):
                return {str(key): normalize(item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return [normalize(item) for item in value]
            return value

        return normalize(asdict(self))  # type: ignore[return-value]


def _run_state(
    manifest: FullNetworkManifest,
    state: NetworkState,
    *,
    seed: int,
    duration_ms: float,
    dt_ms: float,
    exchange_ms: float,
) -> tuple[dict[str, object], dict[str, float]]:
    if any(c.parameter_overrides for c in manifest.conditions):
        raise ValueError("explicit exchange states cannot inherit implicit disease overrides")
    profile = DiseaseProfile(state.name,state.pathway_overrides,"hypothesis",state.intrinsic_overrides)
    runner = FullNetworkRunner(manifest,seed=seed,dt_ms=dt_ms,exchange_ms=exchange_ms,
                               disease_profiles={"SCA_unspecified":profile})
    condition = "D_sham" if state.tus_route=="sham" else "D_TUS"
    receipt, raw = runner.run_raw(condition,duration_ms=duration_ms,tus_route_override=state.tus_route,
                                  exposure=state.exposure,tus_gain_nS_per_pa=state.tus_gain_nS_per_pa)
    return raw,dict(receipt.terminal_dose)


def _cell_metrics(times: np.ndarray) -> dict[str, float]:
    """Compute interval metrics for one cell, retaining undefined values as NaN."""

    if len(times) < 2:
        return {"isi_cv": float("nan"), "cv2": float("nan"), "long_pause_fraction": float("nan")}
    isi = np.diff(np.sort(times))
    mean_isi = float(np.mean(isi))
    if mean_isi <= 0:
        return {"isi_cv": float("nan"), "cv2": float("nan"), "long_pause_fraction": float("nan")}
    cv = float(np.std(isi, ddof=1) / mean_isi) if len(isi) > 1 else float("nan")
    cv2 = float(np.mean(2.0 * np.abs(np.diff(isi)) / (isi[:-1] + isi[1:]))) if len(isi) > 1 else float("nan")
    return {
        "isi_cv": cv,
        "cv2": cv2,
        "long_pause_fraction": float(np.mean(isi > 100.0)),
    }


def _summarize_state(raw: Mapping[str, object]) -> dict[str, Mapping[str, float]]:
    """Aggregate total and population metrics without treating cells as animals."""

    times = np.asarray(raw["spike_times"], dtype=float)
    gids = np.asarray(raw["spike_ids"], dtype=int)
    duration_ms = float(raw["duration_ms"])
    populations = raw["population_gids"]

    def summarize(gid_set: np.ndarray) -> dict[str, float]:
        selected = np.isin(gids, gid_set)
        selected_gids = gids[selected]
        selected_times = times[selected]
        cell_values = [_cell_metrics(selected_times[selected_gids == gid]) for gid in gid_set]
        counts = float(len(selected_times))
        active = float(sum(len(selected_times[selected_gids == gid]) > 0 for gid in gid_set))

        def finite_mean(key: str) -> float:
            values = [item[key] for item in cell_values if np.isfinite(item[key])]
            return float(np.mean(values)) if values else float("nan")

        return {
            "spike_count": counts,
            "firing_rate_hz": counts / (len(gid_set) * duration_ms / 1000.0),
            "active_fraction": active / len(gid_set),
            "isi_cv": finite_mean("isi_cv"),
            "cv2": finite_mean("cv2"),
            "long_pause_fraction": finite_mean("long_pause_fraction"),
        }

    all_gids = np.arange(int(raw["n_cells"]), dtype=int)
    output: dict[str, Mapping[str, float]] = {"total": summarize(all_gids)}
    for population, population_gids in populations.items():
        output[str(population)] = summarize(np.asarray(population_gids, dtype=int))
    return output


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
    ``UU=F(S_U,M_U)``. Supported readouts are total or population-level
    ``spike_count``, ``firing_rate_hz``, ``isi_cv``, ``cv2`` and
    ``long_pause_fraction``. The algebra is exact for finite readouts and does
    not imply causal identification.
    """
    valid_metrics = {"spike_count", "firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction"}
    if metric not in valid_metrics:
        raise ValueError(f"unsupported network mechanism metric: {metric}")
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
    population_readouts: dict[str, Mapping[str, Mapping[str, float]]] = {}
    dose: dict[str, Mapping[str, float]] = {}
    for name, state in states.items():
        raw, dose[name] = _run_state(
            manifest,
            state,
            seed=seed,
            duration_ms=duration_ms,
            dt_ms=dt_ms,
            exchange_ms=exchange_ms,
        )
        summaries = _summarize_state(raw)
        readouts[name] = float(summaries["total"][metric])
        population_readouts[name] = {
            population: dict(values)
            for population, values in summaries.items()
            if population != "total"
        }
    delta_input = readouts["UD"] - readouts["DD"]
    delta_intrinsic = readouts["DU"] - readouts["DD"]
    delta_total = readouts["UU"] - readouts["DD"]
    interaction = readouts["UU"] - readouts["UD"] - readouts["DU"] + readouts["DD"]
    return NetworkMechanismResult(
        metric=metric,
        readouts=readouts,
        population_readouts=population_readouts,
        terminal_dose=dose,
        delta_input=delta_input,
        delta_intrinsic=delta_intrinsic,
        delta_total=delta_total,
        interaction=interaction,
    )
