"""Explicit protocol-to-runner orchestration for mechanistic TUS transport.

The canonical runner accepts a conductance binding as its membrane-facing
input.  This module provides the missing, explicit protocol path without
making a hypothesis-only protocol part of the default run.  It validates the
shared clock and acoustic declaration before creating the binding, and keeps
the protocol evidence metadata in a small receipt that callers can attach to
their run receipt.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Mapping

import numpy as np

from ..stimulation.mechanistic import MechanisticProtocol
from ..stimulation.mechanistic_runtime import (
    CellConductanceWaveform,
    MechanisticRuntimePlan,
    build_mechanistic_runtime_plan,
)
from .mechanistic_backend_adapter import (
    CanonicalConductanceBinding,
    build_canonical_conductance_binding,
)


class MechanisticOrchestrationError(ValueError):
    """Raised when a protocol cannot be safely aligned to a runner clock."""


def _ticks(duration_ms: float, dt_ms: float) -> int:
    if not np.isfinite(float(duration_ms)) or float(duration_ms) <= 0.0:
        raise MechanisticOrchestrationError("duration_ms must be finite and positive")
    if not np.isfinite(float(dt_ms)) or float(dt_ms) <= 0.0:
        raise MechanisticOrchestrationError("dt_ms must be finite and positive")
    ratio = float(duration_ms) / float(dt_ms)
    ticks = int(round(ratio))
    if ticks <= 0 or not np.isclose(ratio, ticks, rtol=0.0, atol=1e-9):
        raise MechanisticOrchestrationError(
            "duration_ms must be an exact multiple of the runner dt_ms"
        )
    return ticks


def _align_plan_to_runner(
    plan: MechanisticRuntimePlan,
    *,
    duration_ms: float,
    dt_ms: float,
) -> MechanisticRuntimePlan:
    """Normalize the runtime plan's terminal sample to the runner interval.

    Mechanistic plans are generated on a closed grid and therefore commonly
    contain the terminal sample at ``duration_ms``.  The native runner consumes
    left-edge samples on ``[0, duration_ms)``.  We only drop that one terminal
    sample when every waveform and sensory trace has the same exact closed-grid
    shape.  Any other mismatch is rejected instead of silently resampling.
    """

    n_ticks = _ticks(duration_ms, dt_ms)
    expected_last = (n_ticks - 1) * float(dt_ms)
    waveforms: dict[str, CellConductanceWaveform] = {}
    trimmed_terminal = False
    for cell_type, waveform in plan.waveforms.items():
        times = np.asarray(waveform.times_ms, dtype="<f8")
        if times.ndim != 1 or times.size == 0:
            raise MechanisticOrchestrationError(f"empty waveform for {cell_type}")
        if times.size == n_ticks + 1 and np.isclose(
            times[-1], float(duration_ms), rtol=0.0, atol=1e-9
        ):
            sl = slice(0, -1)
            trimmed_terminal = True
        elif times.size == n_ticks:
            sl = slice(None)
        else:
            raise MechanisticOrchestrationError(
                f"waveform for {cell_type} has {times.size} samples, expected "
                f"{n_ticks} or a closed-grid {n_ticks + 1} samples"
            )
        selected = times[sl]
        if selected.size != n_ticks or not np.isclose(
            selected[0], 0.0, rtol=0.0, atol=1e-12
        ) or not np.isclose(selected[-1], expected_last, rtol=0.0, atol=1e-9):
            raise MechanisticOrchestrationError(
                f"waveform for {cell_type} does not cover the runner left-edge clock"
            )
        waveforms[str(cell_type)] = CellConductanceWaveform(
            times_ms=selected,
            g_fast_ns=np.asarray(waveform.g_fast_ns, dtype="<f8")[sl],
            g_k_us_ns=np.asarray(waveform.g_k_us_ns, dtype="<f8")[sl],
            g_gaba_tonic_ns=np.asarray(waveform.g_gaba_tonic_ns, dtype="<f8")[sl],
        )

    sensory = np.asarray(plan.sensory_rate_hz, dtype="<f8")
    if sensory.size == n_ticks + 1 and trimmed_terminal:
        sensory = sensory[:-1]
    if sensory.size != n_ticks:
        raise MechanisticOrchestrationError(
            "sensory_rate_hz does not cover the runner left-edge clock"
        )
    sensory_by_route: dict[str, np.ndarray] = {}
    for route_id, values in plan.sensory_rate_hz_by_route.items():
        array = np.asarray(values, dtype="<f8")
        if array.size == n_ticks + 1 and trimmed_terminal:
            array = array[:-1]
        if array.size != n_ticks:
            raise MechanisticOrchestrationError(
                f"sensory route {route_id} does not cover the runner left-edge clock"
            )
        sensory_by_route[str(route_id)] = array

    metadata = dict(plan.metadata)
    metadata.update(
        {
            "orchestrator": "canonical_mechanistic_protocol_to_conductance_binding",
            "plan_dt_ms": float(plan.dt_ms),
            "runner_dt_ms": float(dt_ms),
            "runner_duration_ms": float(duration_ms),
            "terminal_sample_trimmed": bool(trimmed_terminal),
            "clock_identity_verified": True,
        }
    )
    return replace(
        plan,
        dt_ms=float(dt_ms),
        waveforms=waveforms,
        sensory_rate_hz=np.asarray(sensory, dtype="<f8"),
        sensory_rate_hz_by_route=sensory_by_route,
        metadata=metadata,
    )


def _validate_exposure_match(protocol: MechanisticProtocol, exposure: object) -> None:
    """Require a declared exposure to match protocol units and pulse fields."""

    required = (
        "pressure_pa",
        "carrier_frequency_khz",
        "pulse_repetition_hz",
        "duty_cycle",
        "route",
    )
    if any(not hasattr(exposure, name) for name in required):
        raise MechanisticOrchestrationError("exposure lacks the required acoustic fields")
    expected = {
        "pressure_pa": float(protocol.stimulation.pressure_peak_kpa) * 1000.0,
        "carrier_frequency_khz": float(protocol.stimulation.carrier_freq_hz) / 1000.0,
        "pulse_repetition_hz": float(protocol.stimulation.prf_hz),
        "duty_cycle": float(protocol.stimulation.duty_cycle),
    }
    actual = {name: float(getattr(exposure, name)) for name in expected}
    for name, value in expected.items():
        if not np.isclose(actual[name], value, rtol=0.0, atol=1e-9):
            raise MechanisticOrchestrationError(
                f"exposure {name} disagrees with protocol declaration"
            )
    if str(getattr(exposure, "route")) not in {"direct_lcn", "sensory_auditory", "off_focus"}:
        raise MechanisticOrchestrationError("mechanistic protocol requires a non-sham route")


def build_canonical_mechanistic_binding(
    protocol_source: str | Path | MechanisticProtocol,
    *,
    mode: str,
    duration_ms: float,
    runner_dt_ms: float,
    exposure: object,
    evidence_mode: str = "hypothesis-only",
    source_dir: str | None = None,
) -> tuple[MechanisticRuntimePlan, CanonicalConductanceBinding, dict[str, object]]:
    """Build an explicit, clock-checked protocol binding for ``FullNetworkRunner``.

    The function accepts blocked/hypothesis-only protocols for engineering
    probes, while preserving their evidence labels.  It never upgrades a
    protocol to formal or biological validation.
    """

    if not isinstance(mode, str) or not mode.strip():
        raise MechanisticOrchestrationError("mechanism mode is required")
    _ticks(duration_ms, runner_dt_ms)
    protocol = (
        protocol_source
        if isinstance(protocol_source, MechanisticProtocol)
        else None
    )
    plan = build_mechanistic_runtime_plan(
        protocol_source,
        mode=mode,
        dt_ms=float(runner_dt_ms),
        evidence_mode=evidence_mode,
    )
    protocol = protocol or getattr(plan, "protocol", None)
    if protocol is None and isinstance(protocol_source, (str, Path)):
        # The plan metadata is authoritative for the binding, but the
        # exposure check still needs the protocol's declared stimulation.
        from ..stimulation.mechanistic import load_mechanistic_protocol

        protocol = load_mechanistic_protocol(
            protocol_source, verify_assets=True, evidence_mode=evidence_mode
        )
    if protocol is None:
        raise MechanisticOrchestrationError("unable to recover protocol declaration")
    _validate_exposure_match(protocol, exposure)
    exposure_route = str(getattr(exposure, "route"))
    if mode in {"direct_only", "combined", "direct_plus_sensory"} and exposure_route != "direct_lcn":
        raise MechanisticOrchestrationError(
            "direct mechanistic mode requires the direct_lcn acoustic route"
        )
    aligned = _align_plan_to_runner(plan, duration_ms=duration_ms, dt_ms=runner_dt_ms)
    binding = build_canonical_conductance_binding(aligned, source_dir=source_dir)
    receipt = {
        "schema": "canonical-mechanistic-orchestration/1",
        "protocol_id": protocol.protocol_id,
        "protocol_source": str(protocol.path),
        "protocol_sha256": sha256(protocol.path.read_bytes()).hexdigest(),
        "mode": mode,
        "evidence_mode": evidence_mode,
        "protocol_status": protocol.status,
        "protocol_evidence_level": protocol.evidence_level,
        "plan_dt_ms": float(plan.dt_ms),
        "runner_dt_ms": float(runner_dt_ms),
        "duration_ms": float(duration_ms),
        "clock_identity_verified": True,
        "terminal_sample_trimmed": bool(aligned.metadata["terminal_sample_trimmed"]),
        "pressure_calibrated": False,
        "pressure_evidence": "protocol_nominal_hypothesis_not_in_situ_calibration",
        "transport_is_membrane_current": False,
        "biological_validation": False,
        "formal_candidate_ready": False,
    }
    return aligned, binding, receipt


__all__ = [
    "MechanisticOrchestrationError",
    "build_canonical_mechanistic_binding",
]
