from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from ..assets import sha256_file
from ..benchmark.dn_tus_schema import CELL_TYPES, STIMULATION_COLUMNS, StimulationPoint
from ..mechanisms.schema import (
    AcousticPoint,
    MechanismSchemaError,
    load_mechanism_parameter_asset,
    validate_independent_cell_assets,
)


class MechanisticStimulationError(ValueError):
    pass


MECHANISM_IDS = {
    "local_inhibitory_recruitment",
    "slow_tonic_gaba",
    "biphasic_AHP",
}
SENSORY_ROUTE_IDS = ("auditory", "vestibular", "somatosensory")
LEGACY_SENSORY_MODES = {"direct_only", "sensory_only", "combined", "all_off"}
V3_SENSORY_MODES = {
    "direct_only",
    "auditory_only",
    "vestibular_only",
    "somatosensory_only",
    "sensory_combined",
    "direct_plus_sensory",
    "all_off",
}
SENSORY_MODES = LEGACY_SENSORY_MODES | V3_SENSORY_MODES
BLOCKED_STATUSES = {
    "blocked_hypothesis_only",
    "blocked_missing_dn_cell_data",
    "blocked_missing_bidirectional_protocol",
    "failed_no_supported_suppression_mechanism",
}
FORMAL_STATUSES = {"candidate_ready", "validated"}
EVIDENCE_LEVELS = {"direct_experimental", "hypothesis_only", "not_applicable"}
FORBIDDEN_EXACT_KEYS = {
    "i_stim",
    "current_pa",
    "current_override",
    "cell_type_gain",
    "gain_by_cell_type",
    "phenomenological_i_stim",
}


def _reject_forbidden_overrides(value: object, path: str) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            normalized = str(key).strip().lower()
            if normalized in FORBIDDEN_EXACT_KEYS or "current_override" in normalized:
                raise MechanisticStimulationError(
                    f"Arbitrary current/gain override is forbidden at {path}.{key}"
                )
            if "cell_type_gain" in normalized or normalized.endswith("_gain"):
                raise MechanisticStimulationError(
                    f"Arbitrary current/gain override is forbidden at {path}.{key}"
                )
            _reject_forbidden_overrides(nested, f"{path}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, nested in enumerate(value):
            _reject_forbidden_overrides(nested, f"{path}[{index}]")
    elif isinstance(value, str) and "phenomenological_i_stim" in value.lower():
        raise MechanisticStimulationError(
            f"phenomenological_i_stim is forbidden in mechanistic protocols at {path}"
        )


def _finite_nonnegative(value: object, label: str, *, positive: bool = False) -> float:
    result = float(value)
    if not math.isfinite(result) or result < 0 or (positive and result == 0):
        qualifier = "positive" if positive else "non-negative"
        raise MechanisticStimulationError(f"{label} must be finite and {qualifier}")
    return result


def _exact_first_order_step(current: float, target: float, dt_ms: float, tau_ms: float) -> float:
    """Advance a held-target first-order state without explicit-Euler overshoot."""
    return float(target) + (float(current) - float(target)) * math.exp(-float(dt_ms) / float(tau_ms))


@dataclass(frozen=True)
class EvidenceHull:
    bounds: Mapping[str, tuple[float, float]]

    @classmethod
    def from_mapping(cls, payload: object) -> "EvidenceHull":
        if not isinstance(payload, Mapping) or set(payload) != set(STIMULATION_COLUMNS):
            raise MechanisticStimulationError(
                "evidence_hull must define exactly the stimulation parameters"
            )
        bounds: dict[str, tuple[float, float]] = {}
        for name in STIMULATION_COLUMNS:
            interval = payload[name]
            if not isinstance(interval, Sequence) or isinstance(interval, (str, bytes)) or len(interval) != 2:
                raise MechanisticStimulationError(f"evidence_hull.{name} must be [lower, upper]")
            lower, upper = map(float, interval)
            if not math.isfinite(lower) or not math.isfinite(upper) or lower > upper:
                raise MechanisticStimulationError(f"evidence_hull.{name} has invalid bounds")
            bounds[name] = (lower, upper)
        return cls(bounds=bounds)

    def contains(self, point: StimulationPoint) -> bool:
        vector = point.as_vector()
        if len(vector) != len(STIMULATION_COLUMNS):
            raise MechanisticStimulationError(
                "stimulation point vector length does not match the declared columns"
            )
        # Keep the explicit length contract while remaining compatible with the
        # project's Python 3.9 runtime, where zip(strict=...) is unavailable.
        values = dict(zip(STIMULATION_COLUMNS, vector))
        return all(self.bounds[name][0] <= values[name] <= self.bounds[name][1] for name in STIMULATION_COLUMNS)

    def require_contains(self, point: StimulationPoint) -> None:
        if not self.contains(point):
            raise MechanisticStimulationError("Stimulation point is outside the declared evidence hull")


@dataclass(frozen=True)
class AssetReference:
    path: str
    sha256: str
    evidence_level: str


@dataclass(frozen=True)
class MechanismCalibration:
    path: Path
    mechanism_id: str
    status: str
    evidence_level: str
    parameters: Mapping[str, object]
    evidence_ids: tuple[str, ...]
    evidence_hull: EvidenceHull
    candidate_registry_use_allowed: bool


@dataclass(frozen=True)
class MechanisticProtocol:
    path: Path
    protocol_id: str
    status: str
    evidence_level: str
    expected_direction: str
    stimulation: StimulationPoint
    windows_ms: Mapping[str, tuple[float, float]]
    acoustic_field_asset: AssetReference
    mechanism_components: Mapping[str, AssetReference]
    channel_assets: Mapping[str, AssetReference]
    sensory_drive_assets: Mapping[str, AssetReference]
    suppression_mechanism: str
    evidence_hull: EvidenceHull
    ablation_contract: tuple[str, ...]
    active_ablations: tuple[str, ...]
    recovery_contract: Mapping[str, float]
    supported_modes: tuple[str, ...]
    execution_mode: str
    evidence_ids: tuple[str, ...]
    candidate_registry_use_allowed: bool
    schema_version: int = 2
    normal_baseline_hash: str = ""
    evidence_tiers: Mapping[str, str] = field(default_factory=dict)
    uncertainty_set: Mapping[str, object] = field(default_factory=dict)

    @property
    def sensory_drive_asset(self) -> AssetReference:
        if "sensory" in self.sensory_drive_assets:
            return self.sensory_drive_assets["sensory"]
        return self.sensory_drive_assets["auditory"]

    @property
    def formal_network_allowed(self) -> bool:
        return self.status in FORMAL_STATUSES and self.candidate_registry_use_allowed

    def require_formal_network_ready(self) -> None:
        if not self.formal_network_allowed:
            raise MechanisticStimulationError(
                f"Formal mechanistic DN-TUS protocol is blocked: status={self.status}"
            )


@dataclass(frozen=True)
class StimulationRoute:
    mode: str
    direct_enabled: bool
    sensory_enabled: bool
    sensory_routes: tuple[str, ...]


def resolve_stimulation_route(mode: str) -> StimulationRoute:
    if mode not in SENSORY_MODES:
        raise MechanisticStimulationError(f"Unknown ultrasound sensory mode: {mode}")
    route_map = {
        "direct_only": (),
        "sensory_only": ("sensory",),
        "combined": ("sensory",),
        "auditory_only": ("auditory",),
        "vestibular_only": ("vestibular",),
        "somatosensory_only": ("somatosensory",),
        "sensory_combined": SENSORY_ROUTE_IDS,
        "direct_plus_sensory": SENSORY_ROUTE_IDS,
        "all_off": (),
    }
    sensory_routes = tuple(route_map[mode])
    return StimulationRoute(
        mode=mode,
        direct_enabled=mode in {"direct_only", "combined", "direct_plus_sensory"},
        sensory_enabled=bool(sensory_routes),
        sensory_routes=sensory_routes,
    )


@dataclass
class MicrozoneGlialState:
    microzone_ids: tuple[str, ...]
    delay_ms: float
    accumulation_tau_ms: float
    recovery_tau_ms: float
    dt_ms: float
    drive_scale: float = 1.0
    states: dict[str, float] = field(init=False)
    _history: dict[str, deque[float]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.microzone_ids or len(set(self.microzone_ids)) != len(self.microzone_ids):
            raise MechanisticStimulationError("microzone_ids must be non-empty and unique")
        self.delay_ms = _finite_nonnegative(self.delay_ms, "delay_ms")
        self.accumulation_tau_ms = _finite_nonnegative(
            self.accumulation_tau_ms, "accumulation_tau_ms", positive=True
        )
        self.recovery_tau_ms = _finite_nonnegative(
            self.recovery_tau_ms, "recovery_tau_ms", positive=True
        )
        self.dt_ms = _finite_nonnegative(self.dt_ms, "dt_ms", positive=True)
        self.drive_scale = _finite_nonnegative(self.drive_scale, "drive_scale")
        delay_steps = int(math.ceil(self.delay_ms / self.dt_ms))
        self.states = {microzone_id: 0.0 for microzone_id in self.microzone_ids}
        self._history = {
            microzone_id: deque([0.0] * delay_steps, maxlen=delay_steps or None)
            for microzone_id in self.microzone_ids
        }

    def reset(self) -> None:
        delay_steps = int(math.ceil(self.delay_ms / self.dt_ms))
        for microzone_id in self.microzone_ids:
            self.states[microzone_id] = 0.0
            self._history[microzone_id] = deque(
                [0.0] * delay_steps, maxlen=delay_steps or None
            )

    def step(self, envelope_by_microzone: Mapping[str, float]) -> Mapping[str, float]:
        if set(envelope_by_microzone) != set(self.microzone_ids):
            raise MechanisticStimulationError("Envelope must contain exactly the configured microzones")
        for microzone_id in self.microzone_ids:
            envelope = float(envelope_by_microzone[microzone_id])
            if not math.isfinite(envelope) or not 0.0 <= envelope <= 1.0:
                raise MechanisticStimulationError("Ultrasound envelope must be finite and in [0, 1]")
            history = self._history[microzone_id]
            if history.maxlen is None:
                delayed = envelope
            else:
                delayed = history[0]
                history.append(envelope)
            state = self.states[microzone_id]
            # With a held delayed envelope, the state equation is linear:
            # ds/dt = a - (a+b)s, where a is the accumulation rate and b is
            # the recovery rate.  Integrate that exact solution so coarse
            # engineering steps cannot alternate between 0 and 1.
            accumulation_rate = self.drive_scale * delayed / self.accumulation_tau_ms
            recovery_rate = 1.0 / self.recovery_tau_ms
            total_rate = accumulation_rate + recovery_rate
            equilibrium = accumulation_rate / total_rate
            state = _exact_first_order_step(
                state,
                equilibrium,
                self.dt_ms,
                1.0 / total_rate,
            )
            state = min(1.0, max(0.0, state))
            self.states[microzone_id] = state
        return dict(self.states)


@dataclass
class UltrasoundSensoryDrive:
    latency_ms: float
    rise_tau_ms: float
    recovery_tau_ms: float
    adaptation_tau_ms: float
    dt_ms: float
    drive_scale: float = 1.0
    state: float = field(default=0.0, init=False)
    adaptation: float = field(default=0.0, init=False)
    _history: deque[float] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.latency_ms = _finite_nonnegative(self.latency_ms, "latency_ms")
        self.rise_tau_ms = _finite_nonnegative(self.rise_tau_ms, "rise_tau_ms", positive=True)
        self.recovery_tau_ms = _finite_nonnegative(
            self.recovery_tau_ms, "recovery_tau_ms", positive=True
        )
        self.adaptation_tau_ms = _finite_nonnegative(
            self.adaptation_tau_ms, "adaptation_tau_ms", positive=True
        )
        self.dt_ms = _finite_nonnegative(self.dt_ms, "dt_ms", positive=True)
        self.drive_scale = _finite_nonnegative(self.drive_scale, "drive_scale")
        delay_steps = int(math.ceil(self.latency_ms / self.dt_ms))
        self._history = deque([0.0] * delay_steps, maxlen=delay_steps or None)

    def reset(self) -> None:
        delay_steps = int(math.ceil(self.latency_ms / self.dt_ms))
        self.state = 0.0
        self.adaptation = 0.0
        self._history = deque([0.0] * delay_steps, maxlen=delay_steps or None)

    def step(self, envelope: float, *, mode: str) -> float:
        route = resolve_stimulation_route(mode)
        envelope = float(envelope)
        if not math.isfinite(envelope) or not 0.0 <= envelope <= 1.0:
            raise MechanisticStimulationError("Ultrasound envelope must be finite and in [0, 1]")
        if not route.sensory_enabled:
            envelope = 0.0
        if self._history.maxlen is None:
            delayed = envelope
        else:
            delayed = self._history[0]
            self._history.append(envelope)
        target = self.drive_scale * delayed / (1.0 + self.adaptation)
        tau = self.rise_tau_ms if target > self.state else self.recovery_tau_ms
        self.state = _exact_first_order_step(self.state, target, self.dt_ms, tau)
        self.state = max(0.0, self.state)
        self.adaptation = _exact_first_order_step(
            self.adaptation, delayed, self.dt_ms, self.adaptation_tau_ms
        )
        self.adaptation = max(0.0, self.adaptation)
        return self.state


@dataclass
class BiphasicAHPState:
    fast_rise_tau_ms: float
    fast_decay_tau_ms: float
    ahp_accumulation_tau_ms: float
    ahp_recovery_tau_ms: float
    dt_ms: float
    fast_state: float = field(default=0.0, init=False)
    ahp_state: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        for label in (
            "fast_rise_tau_ms",
            "fast_decay_tau_ms",
            "ahp_accumulation_tau_ms",
            "ahp_recovery_tau_ms",
            "dt_ms",
        ):
            setattr(self, label, _finite_nonnegative(getattr(self, label), label, positive=True))

    def reset(self) -> None:
        self.fast_state = 0.0
        self.ahp_state = 0.0

    def step(self, direct_envelope: float) -> tuple[float, float]:
        direct_envelope = float(direct_envelope)
        if not math.isfinite(direct_envelope) or not 0.0 <= direct_envelope <= 1.0:
            raise MechanisticStimulationError("Direct envelope must be finite and in [0, 1]")
        fast_tau = self.fast_rise_tau_ms if direct_envelope > self.fast_state else self.fast_decay_tau_ms
        self.fast_state = _exact_first_order_step(
            self.fast_state, direct_envelope, self.dt_ms, fast_tau
        )
        ahp_target = self.fast_state
        ahp_tau = (
            self.ahp_accumulation_tau_ms
            if ahp_target > self.ahp_state
            else self.ahp_recovery_tau_ms
        )
        self.ahp_state = _exact_first_order_step(
            self.ahp_state, ahp_target, self.dt_ms, ahp_tau
        )
        self.fast_state = max(0.0, self.fast_state)
        self.ahp_state = max(0.0, self.ahp_state)
        return self.fast_state, self.ahp_state


def local_inhibitory_recruitment(
    direct_envelope: float,
    *,
    conductance_ns: Mapping[str, float],
) -> Mapping[str, float]:
    envelope = float(direct_envelope)
    if not math.isfinite(envelope) or not 0.0 <= envelope <= 1.0:
        raise MechanisticStimulationError("Direct envelope must be finite and in [0, 1]")
    if set(conductance_ns) != set(CELL_TYPES):
        raise MechanisticStimulationError("conductance_ns must contain the three DN cell types")
    values = {
        cell_type: envelope * _finite_nonnegative(value, f"conductance_ns.{cell_type}")
        for cell_type, value in conductance_ns.items()
    }
    if envelope > 0 and values["dn_inhibitory_local"] <= values["dn_excitatory_glutamatergic"]:
        raise MechanisticStimulationError(
            "local_inhibitory_recruitment requires stronger local inhibitory recruitment than DN_E"
        )
    return values


def slow_tonic_gaba(
    glial_states: Mapping[str, float],
    *,
    maximal_conductance_ns: Mapping[str, float],
) -> Mapping[str, Mapping[str, float]]:
    if set(maximal_conductance_ns) != set(CELL_TYPES):
        raise MechanisticStimulationError(
            "maximal_conductance_ns must contain the three DN cell types"
        )
    maxima = {
        cell_type: _finite_nonnegative(value, f"maximal_conductance_ns.{cell_type}")
        for cell_type, value in maximal_conductance_ns.items()
    }
    result: dict[str, dict[str, float]] = {}
    for microzone_id, state in glial_states.items():
        state = float(state)
        if not math.isfinite(state) or not 0.0 <= state <= 1.0:
            raise MechanisticStimulationError("Glial state must be finite and in [0, 1]")
        result[str(microzone_id)] = {
            cell_type: state * maxima[cell_type] for cell_type in CELL_TYPES
        }
    return result


def biphasic_AHP(
    state: BiphasicAHPState,
    direct_envelope: float,
    *,
    fast_conductance_ns: Mapping[str, float],
    ahp_conductance_ns: Mapping[str, float],
) -> Mapping[str, Mapping[str, float]]:
    if set(fast_conductance_ns) != set(CELL_TYPES) or set(ahp_conductance_ns) != set(CELL_TYPES):
        raise MechanisticStimulationError("Biphasic conductances must contain the three DN cell types")
    fast_state, ahp_state = state.step(direct_envelope)
    return {
        "fast_mechano_excitation_ns": {
            cell_type: fast_state
            * _finite_nonnegative(fast_conductance_ns[cell_type], f"fast_conductance_ns.{cell_type}")
            for cell_type in CELL_TYPES
        },
        "potassium_ahp_ns": {
            cell_type: ahp_state
            * _finite_nonnegative(ahp_conductance_ns[cell_type], f"ahp_conductance_ns.{cell_type}")
            for cell_type in CELL_TYPES
        },
    }


def _load_json(path: Path | str, label: str) -> tuple[Path, dict[str, object]]:
    resolved = Path(path).expanduser().resolve()
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MechanisticStimulationError(f"Cannot load {label}: {resolved}") from exc
    if not isinstance(payload, dict):
        raise MechanisticStimulationError(f"{label} must contain a JSON object")
    _reject_forbidden_overrides(payload, label)
    return resolved, payload


def _asset_reference(payload: object, label: str) -> AssetReference:
    if not isinstance(payload, Mapping):
        raise MechanisticStimulationError(f"{label} must be an asset reference")
    path = payload.get("path")
    digest = payload.get("sha256")
    evidence_level = str(payload.get("evidence_level", ""))
    if not isinstance(path, str) or not path:
        raise MechanisticStimulationError(f"{label}.path must be non-empty")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        character not in "0123456789abcdef" for character in digest.lower()
    ):
        raise MechanisticStimulationError(f"{label}.sha256 must be a hexadecimal SHA-256 digest")
    if evidence_level not in EVIDENCE_LEVELS:
        raise MechanisticStimulationError(f"{label}.evidence_level is invalid")
    return AssetReference(path=path, sha256=digest.lower(), evidence_level=evidence_level)


def _resolve_reference(reference: AssetReference, owner_path: Path) -> Path:
    path = Path(reference.path)
    if not path.is_absolute():
        path = (owner_path.parent / path).resolve()
    return path


def _verify_reference(reference: AssetReference, owner_path: Path, label: str) -> Path:
    path = _resolve_reference(reference, owner_path)
    if not path.is_file() or sha256_file(path) != reference.sha256:
        raise MechanisticStimulationError(f"{label} file is missing or its hash does not match")
    return path


def load_mechanism_calibration(
    path: Path | str,
    *,
    expected_mechanism_id: str | None = None,
    evidence_mode: str = "hypothesis-only",
) -> MechanismCalibration:
    asset_path, payload = _load_json(path, "mechanism calibration")
    if int(payload.get("schema_version", 0)) != 2:
        raise MechanisticStimulationError("Mechanism calibration schema_version must be 2")
    if payload.get("asset_type") not in {
        "dn_tus_mechanism_calibration",
        "dn_tus_sensory_drive_calibration",
    }:
        raise MechanisticStimulationError("Invalid mechanistic calibration asset_type")
    mechanism_id = str(payload.get("mechanism_id", ""))
    valid_ids = MECHANISM_IDS | {
        "ultrasound_sensory_drive",
        "ultrasound_auditory_drive",
        "ultrasound_vestibular_drive",
        "ultrasound_somatosensory_drive",
    }
    if mechanism_id not in valid_ids:
        raise MechanisticStimulationError("Unknown mechanism_id")
    if expected_mechanism_id is not None and mechanism_id != expected_mechanism_id:
        raise MechanisticStimulationError(
            f"Expected mechanism_id={expected_mechanism_id}, observed {mechanism_id}"
        )
    status = str(payload.get("status", ""))
    evidence_level = str(payload.get("evidence_level", ""))
    if status not in BLOCKED_STATUSES | FORMAL_STATUSES:
        raise MechanisticStimulationError("Invalid mechanism calibration status")
    if evidence_level not in EVIDENCE_LEVELS - {"not_applicable"}:
        raise MechanisticStimulationError("Invalid mechanism calibration evidence_level")
    parameters = payload.get("parameters")
    if not isinstance(parameters, Mapping) or not parameters:
        raise MechanisticStimulationError("Mechanism calibration parameters must be non-empty")
    evidence_ids = tuple(str(value) for value in payload.get("evidence_ids", []))
    hull = EvidenceHull.from_mapping(payload.get("evidence_hull"))
    candidate_allowed = payload.get("candidate_registry_use_allowed") is True
    if evidence_mode not in {"formal", "hypothesis-only"}:
        raise MechanisticStimulationError("evidence_mode must be formal or hypothesis-only")
    if evidence_mode == "formal":
        if status not in FORMAL_STATUSES or evidence_level != "direct_experimental":
            raise MechanisticStimulationError("Formal mode rejects hypothesis-only mechanism calibration")
        if not candidate_allowed or len(set(evidence_ids)) < 2:
            raise MechanisticStimulationError(
                "Formal mechanism calibration requires candidate permission and independent evidence"
            )
    return MechanismCalibration(
        path=asset_path,
        mechanism_id=mechanism_id,
        status=status,
        evidence_level=evidence_level,
        parameters=dict(parameters),
        evidence_ids=evidence_ids,
        evidence_hull=hull,
        candidate_registry_use_allowed=candidate_allowed,
    )


def _validate_windows(payload: object) -> dict[str, tuple[float, float]]:
    if not isinstance(payload, Mapping) or set(payload) != {"pre", "during", "post"}:
        raise MechanisticStimulationError("windows_ms must define exactly pre, during and post")
    windows: dict[str, tuple[float, float]] = {}
    previous_stop = float("-inf")
    for name in ("pre", "during", "post"):
        interval = payload[name]
        if not isinstance(interval, Sequence) or isinstance(interval, (str, bytes)) or len(interval) != 2:
            raise MechanisticStimulationError(f"windows_ms.{name} must be [start, stop]")
        start, stop = map(float, interval)
        if not math.isfinite(start) or not math.isfinite(stop) or not start < stop or start < previous_stop:
            raise MechanisticStimulationError("pre/during/post windows must be finite, ordered and non-overlapping")
        windows[name] = (start, stop)
        previous_stop = stop
    return windows


def load_mechanistic_protocol(
    path: Path | str,
    *,
    verify_assets: bool = True,
    evidence_mode: str = "hypothesis-only",
) -> MechanisticProtocol:
    protocol_path, payload = _load_json(path, "mechanistic DN-TUS protocol")
    schema_version = int(payload.get("schema_version", 0))
    if schema_version not in {2, 3}:
        raise MechanisticStimulationError("Mechanistic DN-TUS protocol schema_version must be 2 or 3")
    if payload.get("protocol_type") != "dn_tus_mechanistic_discrete":
        raise MechanisticStimulationError("protocol_type must be dn_tus_mechanistic_discrete")
    if evidence_mode not in {"formal", "hypothesis-only"}:
        raise MechanisticStimulationError("evidence_mode must be formal or hypothesis-only")
    protocol_id = str(payload.get("protocol_id", ""))
    if not protocol_id:
        raise MechanisticStimulationError("protocol_id is required")
    status = str(payload.get("status", ""))
    evidence_level = str(payload.get("evidence_level", ""))
    if status not in BLOCKED_STATUSES | FORMAL_STATUSES:
        raise MechanisticStimulationError("Invalid mechanistic protocol status")
    if evidence_level not in EVIDENCE_LEVELS - {"not_applicable"}:
        raise MechanisticStimulationError("Invalid mechanistic protocol evidence_level")
    expected_direction = str(payload.get("expected_direction", ""))
    if expected_direction not in {
        "enhancement",
        "suppression",
        "biphasic_enhancement_then_suppression",
    }:
        raise MechanisticStimulationError("Invalid expected_direction")
    point = StimulationPoint.from_mapping(payload.get("stimulation", {}))
    windows = _validate_windows(payload.get("windows_ms"))
    hull = EvidenceHull.from_mapping(payload.get("evidence_hull"))
    hull.require_contains(point)
    field_reference = _asset_reference(payload.get("acoustic_field_asset"), "acoustic_field_asset")
    mechanism_payload = payload.get("mechanism_components")
    if not isinstance(mechanism_payload, Mapping):
        raise MechanisticStimulationError("mechanism_components must be an object")
    if expected_direction != "enhancement" and not mechanism_payload:
        raise MechanisticStimulationError("Suppression protocols require mechanism_components")
    unknown_mechanisms = set(mechanism_payload) - MECHANISM_IDS
    if unknown_mechanisms:
        raise MechanisticStimulationError(
            f"Unknown mechanism components: {', '.join(sorted(unknown_mechanisms))}"
        )
    mechanisms = {
        mechanism_id: _asset_reference(reference, f"mechanism_components.{mechanism_id}")
        for mechanism_id, reference in mechanism_payload.items()
    }
    channel_payload = payload.get("channel_assets")
    if not isinstance(channel_payload, Mapping) or set(channel_payload) != set(CELL_TYPES):
        raise MechanisticStimulationError(
            "channel_assets must define exactly the three DN cell types"
        )
    channel_assets = {
        str(name): _asset_reference(reference, f"channel_assets.{name}")
        for name, reference in channel_payload.items()
    }
    if schema_version == 2:
        sensory_assets = {
            "sensory": _asset_reference(payload.get("sensory_drive_asset"), "sensory_drive_asset")
        }
    else:
        sensory_payload = payload.get("sensory_route_assets")
        if not isinstance(sensory_payload, Mapping) or set(sensory_payload) != set(SENSORY_ROUTE_IDS):
            raise MechanisticStimulationError(
                "schema v3 sensory_route_assets must define auditory, vestibular and somatosensory"
            )
        sensory_assets = {
            route_id: _asset_reference(reference, f"sensory_route_assets.{route_id}")
            for route_id, reference in sensory_payload.items()
        }
    suppression_mechanism = str(payload.get("suppression_mechanism", ""))
    if suppression_mechanism not in MECHANISM_IDS | {"not_applicable"}:
        raise MechanisticStimulationError("Invalid suppression_mechanism")
    if expected_direction != "enhancement" and suppression_mechanism == "not_applicable":
        raise MechanisticStimulationError("Suppression and biphasic protocols require a suppression mechanism")
    if suppression_mechanism in MECHANISM_IDS and suppression_mechanism not in mechanisms:
        raise MechanisticStimulationError("suppression_mechanism must reference a mechanism component")
    ablation_payload = payload.get("ablation_contract")
    if not isinstance(ablation_payload, Sequence) or isinstance(ablation_payload, (str, bytes)):
        raise MechanisticStimulationError("ablation_contract must be a list")
    ablations = tuple(str(value) for value in ablation_payload)
    required_ablations = {"direct_all_off", "sensory_all_off", "no_io_off"}
    if not required_ablations.issubset(ablations):
        raise MechanisticStimulationError("ablation_contract is missing required direct, sensory or NO-IO controls")
    active_payload = payload.get("active_ablations", [])
    if not isinstance(active_payload, Sequence) or isinstance(active_payload, (str, bytes)):
        raise MechanisticStimulationError("active_ablations must be a list")
    active_ablations = tuple(str(value) for value in active_payload)
    if not set(active_ablations).issubset(ablations):
        raise MechanisticStimulationError("active_ablations must be declared by ablation_contract")
    recovery_payload = payload.get("recovery_contract")
    if not isinstance(recovery_payload, Mapping):
        raise MechanisticStimulationError("recovery_contract must be an object")
    recovery_contract = {
        "baseline_band_fraction": _finite_nonnegative(
            recovery_payload.get("baseline_band_fraction"),
            "recovery_contract.baseline_band_fraction",
        ),
        "max_recovery_time_ms": _finite_nonnegative(
            recovery_payload.get("max_recovery_time_ms"),
            "recovery_contract.max_recovery_time_ms",
            positive=True,
        ),
    }
    if recovery_contract["baseline_band_fraction"] > 1.0:
        raise MechanisticStimulationError("baseline_band_fraction must be in [0, 1]")
    modes_payload = payload.get("supported_modes")
    if not isinstance(modes_payload, Sequence) or isinstance(modes_payload, (str, bytes)):
        raise MechanisticStimulationError("supported_modes must be a list")
    modes = tuple(str(value) for value in modes_payload)
    expected_modes = LEGACY_SENSORY_MODES if schema_version == 2 else V3_SENSORY_MODES
    if set(modes) != expected_modes:
        raise MechanisticStimulationError(
            f"supported_modes must contain exactly the schema v{schema_version} mode set"
        )
    execution_mode = str(payload.get("execution_mode", "combined"))
    if execution_mode not in modes:
        raise MechanisticStimulationError("execution_mode must be one of supported_modes")
    evidence_ids = tuple(str(value) for value in payload.get("evidence_ids", []))
    candidate_allowed = payload.get("candidate_registry_use_allowed") is True
    references = [field_reference, *mechanisms.values(), *channel_assets.values(), *sensory_assets.values()]
    normal_baseline_hash = str(payload.get("normal_baseline_hash", ""))
    evidence_tiers = payload.get("evidence_tiers", {})
    uncertainty_set = payload.get("uncertainty_set", {})
    if schema_version == 3:
        if len(normal_baseline_hash) != 64 or any(
            character not in "0123456789abcdef" for character in normal_baseline_hash.lower()
        ):
            raise MechanisticStimulationError("schema v3 normal_baseline_hash must be a SHA-256 digest")
        if not isinstance(evidence_tiers, Mapping) or not isinstance(uncertainty_set, Mapping):
            raise MechanisticStimulationError("schema v3 evidence_tiers and uncertainty_set must be objects")
    if evidence_mode == "formal":
        if status not in FORMAL_STATUSES or evidence_level != "direct_experimental":
            raise MechanisticStimulationError("Formal mode rejects hypothesis-only mechanistic protocols")
        if not candidate_allowed or len(set(evidence_ids)) < 2:
            raise MechanisticStimulationError(
                "Formal mechanistic protocol requires candidate permission and independent evidence"
            )
        if any(reference.evidence_level != "direct_experimental" for reference in references):
            raise MechanisticStimulationError("Formal mode requires direct-experimental referenced assets")
    if verify_assets:
        _verify_reference(field_reference, protocol_path, "acoustic_field_asset")
        for mechanism_id, reference in mechanisms.items():
            asset_path = _verify_reference(
                reference, protocol_path, f"mechanism_components.{mechanism_id}"
            )
            calibration = load_mechanism_calibration(
                asset_path,
                expected_mechanism_id=mechanism_id,
                evidence_mode=evidence_mode,
            )
            calibration.evidence_hull.require_contains(point)
        loaded_channel_assets = []
        acoustic_point = AcousticPoint(
            pressure_kpa=point.pressure_peak_kpa,
            carrier_frequency_hz=point.carrier_freq_hz,
            prf_hz=point.prf_hz,
            duty_cycle_fraction=point.duty_cycle,
            pulse_width_ms=point.pulse_width_ms,
            train_duration_ms=point.train_duration_ms,
        )
        for name, reference in channel_assets.items():
            channel_path = _verify_reference(reference, protocol_path, f"channel_assets.{name}")
            try:
                channel_asset = load_mechanism_parameter_asset(channel_path)
                channel_asset.evidence_hull.require_contains(acoustic_point)
            except MechanismSchemaError as exc:
                raise MechanisticStimulationError(
                    f"Invalid channel asset for {name}: {exc}"
                ) from exc
            if channel_asset.cell_type != name:
                raise MechanisticStimulationError(
                    f"channel_assets.{name} references {channel_asset.cell_type}"
                )
            loaded_channel_assets.append(channel_asset)
        try:
            validate_independent_cell_assets(
                loaded_channel_assets,
                require_formal=evidence_mode == "formal",
            )
        except MechanismSchemaError as exc:
            raise MechanisticStimulationError(str(exc)) from exc
        for route_id, reference in sensory_assets.items():
            sensory_path = _verify_reference(
                reference,
                protocol_path,
                "sensory_drive_asset" if route_id == "sensory" else f"sensory_route_assets.{route_id}",
            )
            expected_id = (
                "ultrasound_sensory_drive"
                if route_id == "sensory"
                else f"ultrasound_{route_id}_drive"
            )
            sensory = load_mechanism_calibration(
                sensory_path,
                expected_mechanism_id=expected_id,
                evidence_mode=evidence_mode,
            )
            sensory.evidence_hull.require_contains(point)
    return MechanisticProtocol(
        path=protocol_path,
        protocol_id=protocol_id,
        status=status,
        evidence_level=evidence_level,
        expected_direction=expected_direction,
        stimulation=point,
        windows_ms=windows,
        acoustic_field_asset=field_reference,
        mechanism_components=mechanisms,
        channel_assets=channel_assets,
        sensory_drive_assets=sensory_assets,
        suppression_mechanism=suppression_mechanism,
        evidence_hull=hull,
        ablation_contract=ablations,
        active_ablations=active_ablations,
        recovery_contract=recovery_contract,
        supported_modes=modes,
        execution_mode=execution_mode,
        evidence_ids=evidence_ids,
        candidate_registry_use_allowed=candidate_allowed,
        schema_version=schema_version,
        normal_baseline_hash=normal_baseline_hash.lower(),
        evidence_tiers=dict(evidence_tiers),
        uncertainty_set=dict(uncertainty_set),
    )
