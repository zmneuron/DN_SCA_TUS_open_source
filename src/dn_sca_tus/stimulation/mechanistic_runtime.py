from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np

from ..benchmark.dn_tus_schema import CELL_TYPES
from ..mechanisms.schema import AcousticPoint, load_mechanism_parameter_asset
from .mechanistic import (
    BiphasicAHPState,
    MechanisticProtocol,
    MechanisticStimulationError,
    MicrozoneGlialState,
    UltrasoundSensoryDrive,
    biphasic_AHP,
    load_mechanism_calibration,
    load_mechanistic_protocol,
    local_inhibitory_recruitment,
    resolve_stimulation_route,
    slow_tonic_gaba,
)


CONDUCTANCE_PORTS = {
    "g_fast_ns": 1,
    "g_k_us_ns": 2,
    "g_gaba_tonic_ns": 3,
}
KNOWN_ABLATIONS = {
    "direct_all_off", "sensory_all_off", "fast_mechano_excitation_off",
    "slow_tonic_gaba_off", "astrocytic_state_off", "potassium_us_off", "potassium_ahp_off",
    "no_io_off", "dn_i_local_response_off", "dn_i_local_to_dn_e_off",
}


@dataclass(frozen=True)
class CellConductanceWaveform:
    times_ms: np.ndarray
    g_fast_ns: np.ndarray
    g_k_us_ns: np.ndarray
    g_gaba_tonic_ns: np.ndarray

    def __post_init__(self) -> None:
        """Freeze waveform buffers at the runtime boundary.

        ``frozen=True`` protects dataclass attributes, but NumPy arrays remain
        mutable unless their buffers are copied and marked read-only.  A
        waveform is a value object shared by transport and receipt code, so an
        in-place mutation after construction would otherwise invalidate the
        run provenance.  The checks here are engineering invariants and do not
        confer biological calibration.
        """
        arrays: dict[str, np.ndarray] = {}
        for name in ("times_ms", "g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns"):
            source = np.asarray(getattr(self, name), dtype="<f8")
            if source.ndim != 1 or source.size == 0:
                raise MechanisticStimulationError(
                    f"{name} must be a non-empty one-dimensional vector"
                )
            values = np.array(source, dtype="<f8", copy=True, order="C")
            if not np.isfinite(values).all():
                raise MechanisticStimulationError(f"{name} must contain only finite values")
            values.flags.writeable = False
            arrays[name] = values
        lengths = {values.size for values in arrays.values()}
        if len(lengths) != 1:
            raise MechanisticStimulationError("waveform vectors must have equal lengths")
        if np.any(np.diff(arrays["times_ms"]) <= 0.0):
            raise MechanisticStimulationError("times_ms must be strictly increasing")
        for name in ("g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns"):
            if np.any(arrays[name] < 0.0):
                raise MechanisticStimulationError(f"{name} must be non-negative")
        for name, values in arrays.items():
            object.__setattr__(self, name, values)


@dataclass(frozen=True)
class MechanisticRuntimePlan:
    protocol_id: str
    mode: str
    dt_ms: float
    waveforms: Mapping[str, CellConductanceWaveform]
    sensory_rate_hz: np.ndarray
    sensory_rate_hz_by_route: Mapping[str, np.ndarray]
    metadata: Mapping[str, object]


def _resolve_asset(protocol: MechanisticProtocol, relative_path: str) -> Path:
    path = Path(relative_path)
    if not path.is_absolute():
        path = protocol.path.parent / path
    return path.resolve()


def _load_parameters(path: Path) -> Mapping[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    parameters = payload.get("parameters")
    if not isinstance(parameters, Mapping):
        raise MechanisticStimulationError(f"Asset has no parameter object: {path}")
    return parameters


def _acoustic_point(protocol: MechanisticProtocol, pressure_kpa: float) -> AcousticPoint:
    point = protocol.stimulation
    return AcousticPoint(
        pressure_kpa=float(pressure_kpa),
        carrier_frequency_hz=point.carrier_freq_hz,
        prf_hz=point.prf_hz,
        duty_cycle_fraction=point.duty_cycle,
        pulse_width_ms=point.pulse_width_ms,
        train_duration_ms=point.train_duration_ms,
    )


def _first_order_trace(
    envelope: np.ndarray,
    *,
    dt_ms: float,
    onset_tau_ms: float,
    decay_tau_ms: float,
) -> np.ndarray:
    if (
        not np.isfinite(dt_ms)
        or dt_ms <= 0.0
        or not np.isfinite(onset_tau_ms)
        or onset_tau_ms <= 0.0
        or not np.isfinite(decay_tau_ms)
        or decay_tau_ms <= 0.0
    ):
        raise MechanisticStimulationError(
            "first-order trace requires finite positive dt and time constants"
        )
    state = 0.0
    output = np.zeros_like(envelope, dtype=float)
    for index, target in enumerate(envelope):
        target = float(target)
        if not np.isfinite(target):
            raise MechanisticStimulationError("first-order trace target must be finite")
        if target < 0.0 or target > 1.0:
            raise MechanisticStimulationError(
                "first-order trace target must lie in the declared envelope domain [0,1]"
            )
        tau = onset_tau_ms if target > state else decay_tau_ms
        # Exact solution of dx/dt = (target - x) / tau over one held sample.
        # Explicit Euler overshoots whenever dt > tau and can create an
        # alternating, unbounded conductance trace at coarse engineering
        # steps.  The target is an envelope, so retain its declared bounded
        # domain after the exact update.
        state = target + (state - target) * math.exp(-float(dt_ms) / tau)
        output[index] = min(1.0, max(0.0, state))
    return output


def _envelope(protocol: MechanisticProtocol, times_ms: np.ndarray, enabled: bool) -> np.ndarray:
    if not enabled:
        return np.zeros_like(times_ms)
    start, stop = protocol.windows_ms["during"]
    return ((times_ms >= start) & (times_ms < stop)).astype(float)


def _sensory_trace(
    protocol: MechanisticProtocol,
    envelope: np.ndarray,
    *,
    mode: str,
    route_id: str,
    dt_ms: float,
) -> np.ndarray:
    route = resolve_stimulation_route(mode)
    if route_id not in route.sensory_routes:
        return np.zeros_like(envelope)
    reference = protocol.sensory_drive_assets[route_id]
    sensory_path = _resolve_asset(protocol, reference.path)
    expected_id = (
        "ultrasound_sensory_drive"
        if route_id == "sensory"
        else f"ultrasound_{route_id}_drive"
    )
    calibration = load_mechanism_calibration(
        sensory_path,
        expected_mechanism_id=expected_id,
        evidence_mode="hypothesis-only",
    )
    parameters = calibration.parameters
    state = UltrasoundSensoryDrive(
        latency_ms=float(parameters["latency_ms"]),
        rise_tau_ms=float(parameters["rise_tau_ms"]),
        recovery_tau_ms=float(parameters["recovery_tau_ms"]),
        adaptation_tau_ms=float(parameters["adaptation_tau_ms"]),
        dt_ms=dt_ms,
        drive_scale=float(parameters.get("drive_scale", 1.0)),
    )
    scale_hz = float(parameters.get("max_increment_hz", parameters.get("rate_scale_hz", 40.0)))
    scale = _bounded_dose_scale(
        pressure=protocol.stimulation.pressure_peak_kpa,
        duty_cycle=protocol.stimulation.duty_cycle,
        max_pressure=calibration.evidence_hull.bounds["pressure_peak_kpa"][1],
        max_duty_cycle=calibration.evidence_hull.bounds["duty_cycle"][1],
    )
    return np.asarray(
        [state.step(value * scale, mode=mode) * scale_hz for value in envelope],
        dtype=float,
    )


def _bounded_dose_scale(
    *,
    pressure: float,
    duty_cycle: float,
    max_pressure: float,
    max_duty_cycle: float,
) -> float:
    if max_pressure <= 0.0 or max_duty_cycle <= 0.0:
        raise MechanisticStimulationError("Evidence hull requires positive pressure and duty bounds")
    pressure_fraction = min(1.0, max(0.0, pressure / max_pressure))
    duty_fraction = min(1.0, max(0.0, duty_cycle / max_duty_cycle))
    return math.sqrt(pressure_fraction * duty_fraction)


def build_mechanistic_runtime_plan(
    protocol_source: str | Path | MechanisticProtocol,
    *,
    mode: str = "combined",
    pressure_kpa_by_cell_type: Mapping[str, float] | None = None,
    exposure_record: Mapping[str, object] | None = None,
    dt_ms: float = 1.0,
    evidence_mode: str = "hypothesis-only",
) -> MechanisticRuntimePlan:
    protocol = (
        protocol_source
        if isinstance(protocol_source, MechanisticProtocol)
        else load_mechanistic_protocol(
            protocol_source,
            verify_assets=True,
            evidence_mode=evidence_mode,
        )
    )
    if mode not in protocol.supported_modes:
        raise MechanisticStimulationError(f"Protocol does not support mode={mode}")
    if not np.isfinite(dt_ms) or dt_ms <= 0.0:
        raise MechanisticStimulationError("dt_ms must be finite and positive")
    route = resolve_stimulation_route(mode)
    ablations = set(protocol.active_ablations)
    if ablations - KNOWN_ABLATIONS:
        raise MechanisticStimulationError(f"Unimplemented active ablations: {sorted(ablations - KNOWN_ABLATIONS)}")
    direct_enabled = route.direct_enabled and "direct_all_off" not in ablations
    sensory_enabled = route.sensory_enabled and "sensory_all_off" not in ablations
    stop_ms = max(stop for _, stop in protocol.windows_ms.values())
    times_ms = np.arange(0.0, stop_ms + 0.5 * dt_ms, dt_ms, dtype=float)
    envelope = _envelope(protocol, times_ms, direct_enabled)
    sensory_envelope = _envelope(protocol, times_ms, sensory_enabled)
    pressures = {
        cell_type: float(protocol.stimulation.pressure_peak_kpa)
        for cell_type in CELL_TYPES
    }
    if pressure_kpa_by_cell_type is not None:
        if set(pressure_kpa_by_cell_type) != set(CELL_TYPES):
            raise MechanisticStimulationError(
                "pressure_kpa_by_cell_type must contain exactly the three DN cell types"
            )
        pressures = {key: float(value) for key, value in pressure_kpa_by_cell_type.items()}
        if len({round(value, 12) for value in pressures.values()}) != 1:
            raise MechanisticStimulationError(
                "The same spatial sample must have cell-type-independent pressure"
            )

    channel_assets = {}
    for cell_type, reference in protocol.channel_assets.items():
        asset = load_mechanism_parameter_asset(_resolve_asset(protocol, reference.path))
        if direct_enabled:
            asset.evidence_hull.require_contains(_acoustic_point(protocol, pressures[cell_type]))
        channel_assets[cell_type] = asset

    if pressure_kpa_by_cell_type is not None:
        if exposure_record is None or exposure_record.get("field_sha256") != protocol.acoustic_field_asset.sha256:
            raise MechanisticStimulationError("Spatial pressure requires a field-linked exposure_record")
        if not math.isclose(float(exposure_record.get("protocol_source_pressure_kpa", math.nan)), protocol.stimulation.pressure_peak_kpa):
            raise MechanisticStimulationError("Protocol pressure disagrees with exposure_record")

    reversals = {
        cell: {"E_fast": asset.mechanisms["fast_excitatory"].reversal_mv,
               "E_K_US": asset.mechanisms["potassium_us"].reversal_mv,
               "E_GABA_tonic": asset.mechanisms["gaba_tonic"].reversal_mv}
        for cell, asset in channel_assets.items()
    }

    fast = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}
    potassium = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}
    gaba = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}

    if direct_enabled and protocol.expected_direction == "enhancement":
        for cell_type, asset in channel_assets.items():
            mechanism = asset.mechanisms["fast_excitatory"]
            scale = _bounded_dose_scale(
                pressure=pressures[cell_type],
                duty_cycle=protocol.stimulation.duty_cycle,
                max_pressure=max(point.pressure_kpa for point in asset.evidence_hull.points),
                max_duty_cycle=max(
                    point.duty_cycle_fraction for point in asset.evidence_hull.points
                ),
            )
            fast[cell_type] = _first_order_trace(
                envelope,
                dt_ms=dt_ms,
                onset_tau_ms=mechanism.onset_tau_ms,
                decay_tau_ms=mechanism.decay_tau_ms,
            ) * mechanism.max_conductance_ns * scale

    if direct_enabled and protocol.suppression_mechanism == "local_inhibitory_recruitment":
        reference = protocol.mechanism_components["local_inhibitory_recruitment"]
        calibration = load_mechanism_calibration(
            _resolve_asset(protocol, reference.path),
            expected_mechanism_id="local_inhibitory_recruitment",
            evidence_mode=evidence_mode,
        )
        conductance = calibration.parameters["conductance_ns"]
        dose_scale = _bounded_dose_scale(
            pressure=next(iter(pressures.values())),
            duty_cycle=protocol.stimulation.duty_cycle,
            max_pressure=calibration.evidence_hull.bounds["pressure_peak_kpa"][1],
            max_duty_cycle=calibration.evidence_hull.bounds["duty_cycle"][1],
        )
        for index, value in enumerate(envelope):
            recruited = local_inhibitory_recruitment(
                value * dose_scale, conductance_ns=conductance
            )
            # Local recruitment is a network-mediated suppression candidate.
            # The direct TUS conductance drives Lat_I_local only.  Lat_E and
            # Lat_I_NO receive no direct fast excitatory conductance here, so
            # any suppression of Lat_E must travel through the registered
            # Lat_I_local -> Lat_E inhibitory pathway.  This avoids silently
            # turning a local-inhibition hypothesis into direct Lat_E
            # depolarization.
            fast["dn_inhibitory_local"][index] = recruited["dn_inhibitory_local"]

    if direct_enabled and protocol.suppression_mechanism == "slow_tonic_gaba":
        reference = protocol.mechanism_components["slow_tonic_gaba"]
        calibration = load_mechanism_calibration(
            _resolve_asset(protocol, reference.path),
            expected_mechanism_id="slow_tonic_gaba",
            evidence_mode=evidence_mode,
        )
        parameters = calibration.parameters
        for values in reversals.values():
            values["E_GABA_tonic"] = float(parameters["reversal_potential_mV"])
        dose_scale = _bounded_dose_scale(
            pressure=next(iter(pressures.values())),
            duty_cycle=protocol.stimulation.duty_cycle,
            max_pressure=calibration.evidence_hull.bounds["pressure_peak_kpa"][1],
            max_duty_cycle=calibration.evidence_hull.bounds["duty_cycle"][1],
        )
        zones = tuple(str(value) for value in parameters["microzone_ids"])
        state = MicrozoneGlialState(
            microzone_ids=zones,
            delay_ms=float(parameters["delay_ms"]),
            accumulation_tau_ms=float(parameters["accumulation_tau_ms"]),
            recovery_tau_ms=float(parameters["recovery_tau_ms"]),
            dt_ms=dt_ms,
            drive_scale=float(parameters.get("drive_scale", 1.0)),
        )
        for index, value in enumerate(envelope):
            states = state.step({zone: float(value) * dose_scale for zone in zones})
            conductance = slow_tonic_gaba(
                states,
                maximal_conductance_ns=parameters["maximal_conductance_ns"],
            )
            for cell_type in CELL_TYPES:
                gaba[cell_type][index] = float(
                    np.mean([zone_values[cell_type] for zone_values in conductance.values()])
                )

    if {"slow_tonic_gaba_off", "astrocytic_state_off"} & set(protocol.active_ablations):
        gaba = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}

    if direct_enabled and protocol.suppression_mechanism == "biphasic_AHP":
        reference = protocol.mechanism_components["biphasic_AHP"]
        calibration = load_mechanism_calibration(
            _resolve_asset(protocol, reference.path),
            expected_mechanism_id="biphasic_AHP",
            evidence_mode=evidence_mode,
        )
        parameters = calibration.parameters
        for values in reversals.values():
            values["E_fast"] = float(parameters["fast_reversal_potential_mV"])
            values["E_K_US"] = float(parameters["ahp_reversal_potential_mV"])
        dose_scale = _bounded_dose_scale(
            pressure=next(iter(pressures.values())),
            duty_cycle=protocol.stimulation.duty_cycle,
            max_pressure=calibration.evidence_hull.bounds["pressure_peak_kpa"][1],
            max_duty_cycle=calibration.evidence_hull.bounds["duty_cycle"][1],
        )
        state = BiphasicAHPState(
            fast_rise_tau_ms=float(parameters["fast_rise_tau_ms"]),
            fast_decay_tau_ms=float(parameters["fast_decay_tau_ms"]),
            ahp_accumulation_tau_ms=float(parameters["ahp_accumulation_tau_ms"]),
            ahp_recovery_tau_ms=float(parameters["ahp_recovery_tau_ms"]),
            dt_ms=dt_ms,
        )
        for index, value in enumerate(envelope):
            conductance = biphasic_AHP(
                state,
                value * dose_scale,
                fast_conductance_ns=parameters["fast_conductance_ns"],
                ahp_conductance_ns=parameters["ahp_conductance_ns"],
            )
            for cell_type in CELL_TYPES:
                fast[cell_type][index] = conductance["fast_mechano_excitation_ns"][cell_type]
                potassium[cell_type][index] = conductance["potassium_ahp_ns"][cell_type]

    # Effector blockade is applied after every producer. It deliberately does
    # not suppress the phenomenological upstream state that can drive AHP.
    if "fast_mechano_excitation_off" in ablations:
        fast = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}
    if "potassium_ahp_off" in protocol.active_ablations:
        potassium = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}
    if "potassium_us_off" in protocol.active_ablations:
        potassium = {cell_type: np.zeros_like(times_ms) for cell_type in CELL_TYPES}
    if "dn_i_local_response_off" in ablations:
        for values in (fast, potassium, gaba):
            values["dn_inhibitory_local"] = np.zeros_like(times_ms)

    waveforms = {
        cell_type: CellConductanceWaveform(
            times_ms=times_ms.copy(),
            g_fast_ns=fast[cell_type],
            g_k_us_ns=potassium[cell_type],
            g_gaba_tonic_ns=gaba[cell_type],
        )
        for cell_type in CELL_TYPES
    }
    route = resolve_stimulation_route(mode)
    sensory_by_route = {
        route_id: _sensory_trace(
            protocol,
            sensory_envelope,
            mode=mode,
            route_id=route_id,
            dt_ms=dt_ms,
        )
        for route_id in route.sensory_routes
    }
    sensory_total = (
        np.sum(np.stack(list(sensory_by_route.values())), axis=0)
        if sensory_by_route
        else np.zeros_like(times_ms)
    )
    return MechanisticRuntimePlan(
        protocol_id=protocol.protocol_id,
        mode=mode,
        dt_ms=float(dt_ms),
        waveforms=waveforms,
        sensory_rate_hz=sensory_total,
        sensory_rate_hz_by_route=sensory_by_route,
        metadata={
            "executor": "conductance_control_transport",
            # Preserve the protocol admission state all the way to the
            # conductance adapter.  A ready transport ABI must not erase the
            # fact that this protocol remains blocked_hypothesis_only.
            "status": protocol.status,
            "transport_is_membrane_current": False,
            "i_stim_port_used": False,
            "conductance_ports": dict(CONDUCTANCE_PORTS),
            "suppression_mechanism": protocol.suppression_mechanism,
            "active_ablations": list(protocol.active_ablations),
            "ablation_semantics": "fast_mechano_excitation_off blocks final membrane conductance, not upstream AHP state",
            "effective_reversals_by_cell_type": reversals,
            "reversal_precedence": "channel defaults overridden by the selected producing mechanism asset",
            "exposure_record": dict(exposure_record) if exposure_record is not None else {
                "status": "uniform_pressure_hypothesis", "protocol_source_pressure_kpa": protocol.stimulation.pressure_peak_kpa,
                "boundary": "No spatial field or source-to-in-situ dose validation is implied",
            },
            "evidence_level": protocol.evidence_level,
            "acoustic_field_sha256": protocol.acoustic_field_asset.sha256,
            "protocol_schema_version": protocol.schema_version,
            "sensory_routes": list(route.sensory_routes),
            "normal_baseline_hash": protocol.normal_baseline_hash,
            # The current plan is a deterministic cell-type waveform value
            # object.  It is deliberately explicit that a future dynamic
            # per-GID producer must attach MechanismStateBank rather than
            # silently treating this precomputed plan as per-neuron state.
            "mechanism_state_scope": "precomputed_cell_type_waveform",
            "per_neuron_state_registry": "not_connected",
        },
    )
