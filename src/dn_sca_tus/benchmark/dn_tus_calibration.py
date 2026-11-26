from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution, least_squares

from ..stimulation.dn_tus_protocol import load_dn_stimulation_protocol
from ..assets import sha256_file
from .dn_tus_schema import (
    CELL_TYPES,
    OUTPUT_COLUMNS,
    FormalAdapterBlockedError,
    ResponseSurface,
    ResponseTarget,
    StimulationPoint,
    load_dn_response_surface,
)


@dataclass(frozen=True)
class IStimAdapter:
    cell_type: str
    during_current_pa: float
    post_current_pa: float
    post_decay_tau_ms: float
    evidence_level: str
    response_surface_sha256: str
    baseline_state_id: str

    def current_at_ms(self, time_ms: float, *, during_start_ms: float, during_stop_ms: float) -> float:
        if during_start_ms <= time_ms < during_stop_ms:
            return float(self.during_current_pa)
        if time_ms >= during_stop_ms and self.post_decay_tau_ms > 0:
            return float(
                self.post_current_pa
                * np.exp(-(time_ms - during_stop_ms) / self.post_decay_tau_ms)
            )
        return 0.0


@dataclass(frozen=True)
class AdapterFitResult:
    status: str
    cell_type: str
    adapter: IStimAdapter
    target: ResponseTarget
    observed_metrics: Mapping[str, float]
    loss: float
    optimizer: tuple[str, ...]


class AdapterAssetError(ValueError):
    pass


FORMAL_ADAPTER_STATUSES = {"candidate_ready", "validated"}


def load_istim_adapter(path: Path | str, *, allow_hypothesis_only: bool = False) -> dict:
    adapter_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(adapter_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AdapterAssetError(f"Cannot load DN-TUS adapter asset: {adapter_path}") from exc
    required = {
        "schema_version",
        "adapter_type",
        "cell_type",
        "status",
        "evidence_level",
        "baseline_state_id",
        "pressure_points_kpa",
        "during_current_pA",
        "source_hashes",
    }
    missing = sorted(required - set(payload))
    if missing:
        raise AdapterAssetError(f"DN-TUS adapter is missing fields: {', '.join(missing)}")
    if int(payload["schema_version"]) != 1:
        raise AdapterAssetError("Unsupported DN-TUS adapter schema")
    if payload["cell_type"] not in CELL_TYPES:
        raise AdapterAssetError("Unknown DN-TUS adapter cell_type")
    is_formal = (
        payload["adapter_type"] == "dn_tus_phenomenological_i_stim"
        and payload["status"] in FORMAL_ADAPTER_STATUSES
        and payload["evidence_level"] == "direct_experimental"
    )
    is_hypothesis = (
        payload["adapter_type"] == "dn_tus_hypothesis_phenomenological_i_stim"
        and payload["status"] == "blocked_hypothesis_only"
        and payload["evidence_level"] == "hypothesis_only"
    )
    if not is_formal and not (allow_hypothesis_only and is_hypothesis):
        raise AdapterAssetError(
            f"DN-TUS adapter is not formal: status={payload['status']}, evidence_level={payload['evidence_level']}"
        )
    if is_formal and "protocol_id" not in payload:
        raise AdapterAssetError("DN-TUS adapter is missing fields: protocol_id")
    if is_hypothesis and "protocol_kind" not in payload:
        raise AdapterAssetError("Hypothesis DN-TUS adapter is missing protocol_kind")
    pressures = np.asarray(payload["pressure_points_kpa"], dtype=float)
    during = np.asarray(payload["during_current_pA"], dtype=float)
    post = np.asarray(payload.get("post_current_pA", []), dtype=float)
    if pressures.ndim != 1 or not pressures.size or during.shape != pressures.shape:
        raise AdapterAssetError("pressure_points_kpa and during_current_pA must be equal non-empty vectors")
    if post.size and post.shape != pressures.shape:
        raise AdapterAssetError("post_current_pA must be absent or match pressure_points_kpa")
    if not np.all(np.isfinite(pressures)) or np.any(pressures < 0) or not np.all(np.isfinite(during)) or not np.all(np.isfinite(post)):
        raise AdapterAssetError("DN-TUS adapter pressure/current values must be finite and pressures non-negative")
    if np.any(np.diff(pressures) <= 0):
        raise AdapterAssetError("pressure_points_kpa must be strictly increasing")
    source_hashes = payload["source_hashes"]
    expected_hashes = (
        {"response_surface_sha256", "protocol_sha256"}
        if is_formal
        else {"response_surface_sha256", "normal_v2_parameters_sha256"}
    )
    if not isinstance(source_hashes, dict) or set(source_hashes) != expected_hashes:
        raise AdapterAssetError("source_hashes do not match adapter evidence mode")
    for label, digest in source_hashes.items():
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
            raise AdapterAssetError(f"Invalid SHA-256 digest: {label}")
    return payload


def load_formal_istim_adapter(path: Path | str) -> dict:
    return load_istim_adapter(path, allow_hypothesis_only=False)


def _metric_loss(observed: Mapping[str, float], target: ResponseTarget) -> float:
    selected = (
        "during_rate_hz",
        "post_rate_hz",
        "locking_value",
        "isi_cv",
        "burst_fraction",
        "adaptation_index",
        "rebound_peak_hz",
        "rebound_latency_ms",
        "recovery_time_ms",
    )
    total = 0.0
    for name in selected:
        if name not in observed:
            raise ValueError(f"Simulator result is missing required metric: {name}")
        observed_value = float(observed[name])
        target_value = float(target.metrics[name])
        if not np.isfinite(observed_value):
            return float("inf")
        scale = max(abs(target_value), 1.0)
        total += ((observed_value - target_value) / scale) ** 2
    during_effect = float(observed["during_rate_hz"]) - float(target.metrics["pre_rate_hz"])
    if target.response_direction == "enhancement" and during_effect <= 0:
        total += 100.0 + during_effect**2
    elif target.response_direction == "suppression" and during_effect >= 0:
        total += 100.0 + during_effect**2
    return float(total)


def fit_phenomenological_istim_adapter(
    surface: ResponseSurface,
    point: StimulationPoint,
    baseline_state_id: str,
    simulator: Callable[[IStimAdapter], Mapping[str, float]],
    *,
    seed: int = 26050800,
    maxiter: int = 20,
    allow_hypothesis_only: bool = False,
) -> AdapterFitResult:
    target = surface.lookup(point, baseline_state_id)
    if not allow_hypothesis_only:
        surface.require_formal_adapter_ready(target.response_direction)
    bounds = [(-1000.0, 1000.0), (-1000.0, 1000.0), (1.0, 2000.0)]

    def build(vector: np.ndarray) -> IStimAdapter:
        return IStimAdapter(
            cell_type=surface.cell_type,
            during_current_pa=float(vector[0]),
            post_current_pa=float(vector[1]),
            post_decay_tau_ms=float(vector[2]),
            evidence_level=target.evidence_level,
            response_surface_sha256=surface.sha256,
            baseline_state_id=baseline_state_id,
        )

    def objective(vector: np.ndarray) -> float:
        return _metric_loss(simulator(build(vector)), target)

    global_result = differential_evolution(
        objective,
        bounds,
        seed=seed,
        maxiter=maxiter,
        polish=False,
        updating="immediate",
    )

    def residual(vector: np.ndarray) -> np.ndarray:
        observed = simulator(build(vector))
        residuals = []
        for name in OUTPUT_COLUMNS:
            if name not in observed or name in {"pre_rate_hz", "pause_fraction"}:
                continue
            target_value = float(target.metrics[name])
            observed_value = float(observed[name])
            if not np.isfinite(observed_value):
                residuals.append(1e6)
            else:
                residuals.append((observed_value - target_value) / max(abs(target_value), 1.0))
        return np.asarray(residuals, dtype=float)

    local_result = least_squares(
        residual,
        global_result.x,
        bounds=np.asarray(bounds, dtype=float).T,
        max_nfev=max(20, maxiter * 10),
    )
    adapter = build(local_result.x)
    observed = {key: float(value) for key, value in simulator(adapter).items()}
    status = "candidate_ready" if surface.formal_adapter_allowed else "hypothesis_only"
    return AdapterFitResult(
        status=status,
        cell_type=surface.cell_type,
        adapter=adapter,
        target=target,
        observed_metrics=observed,
        loss=_metric_loss(observed, target),
        optimizer=("scipy.differential_evolution", "scipy.least_squares"),
    )


def calibrate_dn_tus_adapter(
    cell_type: str,
    *,
    response_asset: Path,
    response_manifest: Path,
    protocol_asset: Path,
    output_dir: Path,
    simulator: Callable[[IStimAdapter], Mapping[str, float]],
    seed: int = 26050800,
    maxiter: int = 20,
    allow_hypothesis_only: bool = False,
) -> dict:
    if cell_type not in CELL_TYPES:
        raise ValueError(f"Unknown DN cell type: {cell_type}")
    protocol = load_dn_stimulation_protocol(protocol_asset, verify_assets=False)
    if protocol.status.startswith("blocked_") and not allow_hypothesis_only:
        raise FormalAdapterBlockedError(
            f"Formal adapter blocked by stimulation protocol status: {protocol.status}"
        )
    surface = load_dn_response_surface(cell_type, response_asset, response_manifest)
    result = fit_phenomenological_istim_adapter(
        surface,
        protocol.stimulation,
        protocol.baseline_state_id,
        simulator,
        seed=seed,
        maxiter=maxiter,
        allow_hypothesis_only=allow_hypothesis_only,
    )
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "adapter_type": "dn_tus_phenomenological_i_stim",
        "status": result.status,
        "evidence_level": result.adapter.evidence_level,
        "cell_type": result.cell_type,
        "protocol_id": protocol.protocol_id,
        "baseline_state_id": result.adapter.baseline_state_id,
        "expected_direction": protocol.expected_direction,
        "pressure_points_kpa": [float(protocol.stimulation.pressure_peak_kpa)],
        "during_current_pA": [float(result.adapter.during_current_pa)],
        "post_current_pA": [float(result.adapter.post_current_pa)],
        "time_windows_ms": {
            "during": list(protocol.windows_ms["during"]),
            "post": list(protocol.windows_ms["post"]),
            "post_decay_tau_ms": float(result.adapter.post_decay_tau_ms),
        },
        "source_hashes": {
            "response_surface_sha256": surface.sha256,
            "protocol_sha256": sha256_file(Path(protocol_asset).expanduser().resolve()),
        },
        "loss": result.loss,
        "optimizer": list(result.optimizer),
        "target_metrics": dict(result.target.metrics),
        "observed_metrics": dict(result.observed_metrics),
        "boundary": "I_stim is a fitted numerical adapter, not a claimed membrane current mechanism.",
    }
    output_path = output_dir / f"{cell_type}_dn_tus_adapter.json"
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**payload, "output": str(output_path)}
