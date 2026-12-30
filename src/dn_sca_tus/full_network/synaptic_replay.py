"""Common-clock EPSC/IPSC replay without anatomical over-assignment.

The event importer keeps EPSC and IPSC as measured components.  This module
adds the missing common-time-axis layer needed by mechanism tests.  A paired
EPSC/IPSC stream is only eligible when animal, cell, recording, split,
condition and clock metadata agree.  The two currents remain separate in the
returned object.  Signed superposition is an explicit engineering operation,
never an inference that EPSC means mossy-fiber input or IPSC means Purkinje
input.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import math
from typing import Mapping

import numpy as np

from .replay import (
    CurrentReplay, CurrentWaveform, _FLOAT, _identifier, _ps, _sha, _steps,
    _recipe_sha, make_synthetic_waveform, replay_current,
)
from . import current_math
from .clamp_quality import require_clamp_quality, validate_clamp_quality_receipt
from .cohort import SPLITS
from .projection_identity import ProjectionIdentityRecord, validate_replay_identity
from .spec import CONDITIONS


def _digest(array: np.ndarray) -> str:
    return sha256(np.asarray(array, dtype="<f8").tobytes()).hexdigest()


def _finite_scalar(value: object, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be finite")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _as_replay(source: CurrentReplay | CurrentWaveform, *, dt_ms: float,
               duration_ms: float, start_ms: float) -> CurrentReplay:
    if isinstance(source, CurrentReplay):
        source.validate()
        if (not math.isclose(source.dt_ms, dt_ms, rel_tol=0.0, abs_tol=1e-12)
                or not math.isclose(source.duration_ms, duration_ms, rel_tol=0.0, abs_tol=1e-12)
                or not math.isclose(source.start_ms, start_ms, rel_tol=0.0, abs_tol=1e-12)):
            raise ValueError("existing replay does not use the declared common clock")
        return source
    if isinstance(source, CurrentWaveform):
        return replay_current(source, dt_ms=dt_ms, duration_ms=duration_ms, start_ms=start_ms)
    raise ValueError("expected one CurrentWaveform or CurrentReplay per receptor")


@dataclass(frozen=True)
class CommonSynapticTimeAxis:
    """Two receptor-specific current streams on one physical clock.

    Arrays are signed outward-positive pA.  `epsc_outward_pA` and
    `ipsc_outward_pA` are never pooled by this object.  `superposed_outward_pA`
    is available only through :meth:`superpose`, which records the operation as
    an engineering current sum.
    """

    animal_id: str
    cell_id: str
    recording_id: str
    condition: str
    split: str
    start_ms: float
    duration_ms: float
    dt_ms: float
    epsc_outward_pA: np.ndarray
    ipsc_outward_pA: np.ndarray
    epsc_source_sha256: str
    ipsc_source_sha256: str
    epsc_array_sha256: str
    ipsc_array_sha256: str
    evidence_label: str
    epsc_sample_id: str | None = None
    ipsc_sample_id: str | None = None
    registry_sha256: str | None = None
    biological_validation: bool = False
    epsc_clamp_quality: dict[str, object] | None = None
    ipsc_clamp_quality: dict[str, object] | None = None
    epsc_identity_sidecar: ProjectionIdentityRecord | None = None
    ipsc_identity_sidecar: ProjectionIdentityRecord | None = None
    _created_sha256: str | None = field(default=None, kw_only=True, repr=False, compare=False)

    def _creation_payload(self) -> dict[str, object]:
        def sidecar(value):
            return None if value is None else asdict(value)
        return {
            "animal_id": self.animal_id, "cell_id": self.cell_id,
            "recording_id": self.recording_id, "condition": self.condition,
            "split": self.split, "start_ms": self.start_ms,
            "duration_ms": self.duration_ms, "dt_ms": self.dt_ms,
            "epsc_source_sha256": self.epsc_source_sha256,
            "ipsc_source_sha256": self.ipsc_source_sha256,
            "epsc_array_sha256": self.epsc_array_sha256,
            "ipsc_array_sha256": self.ipsc_array_sha256,
            "evidence_label": self.evidence_label,
            "epsc_sample_id": self.epsc_sample_id,
            "ipsc_sample_id": self.ipsc_sample_id,
            "registry_sha256": self.registry_sha256,
            "biological_validation": self.biological_validation,
            "epsc_clamp_quality": self.epsc_clamp_quality,
            "ipsc_clamp_quality": self.ipsc_clamp_quality,
            "epsc_identity_sidecar": sidecar(self.epsc_identity_sidecar),
            "ipsc_identity_sidecar": sidecar(self.ipsc_identity_sidecar),
        }

    def _creation_digest(self) -> str:
        return _recipe_sha(self._creation_payload())

    def seal(self) -> "CommonSynapticTimeAxis":
        """Seal a directly constructed metadata fixture before validation."""
        object.__setattr__(self, "_created_sha256", self._creation_digest())
        return self

    def validate(self) -> None:
        for name in ("animal_id", "cell_id", "recording_id", "condition", "split", "evidence_label"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"invalid {name}")
        if self.condition not in CONDITIONS | {"synthetic"}:
            raise ValueError("unsupported common-axis condition")
        if self.split not in SPLITS:
            raise ValueError("unsupported common-axis split")
        if self.evidence_label not in {"synthetic", "engineering", "public-neighbor", "animal"}:
            raise ValueError("unsupported common-axis evidence label")
        # The prospective development interface must never gain access to the
        # protected D_TUS outcomes through a manually constructed axis. A
        # future post-unblinding release needs a separate, custody-bound entry
        # point rather than a boolean on this object.
        if self.condition == "D_TUS":
            raise ValueError("common-axis replay of D_TUS is forbidden during development")
        start = _finite_scalar(self.start_ms, "start_ms")
        duration = _finite_scalar(self.duration_ms, "duration_ms")
        dt = _finite_scalar(self.dt_ms, "dt_ms")
        if start < 0 or duration <= 0 or dt <= 0:
            raise ValueError("common clock must have nonnegative start and positive duration/dt")
        if not math.isclose(duration / dt, round(duration / dt), rel_tol=0.0, abs_tol=1e-10):
            raise ValueError("duration must be an integer number of common-clock steps")
        n = int(round(duration / dt))
        for name, values in (("epsc_outward_pA", self.epsc_outward_pA),
                             ("ipsc_outward_pA", self.ipsc_outward_pA)):
            if (type(values) is not np.ndarray or values.dtype != np.dtype("<f8")
                    or values.shape != (n,) or values.flags.writeable
                    or not np.isfinite(values).all()):
                raise ValueError(f"{name} is not a frozen finite common-clock vector")
        for name in ("epsc_source_sha256", "ipsc_source_sha256",
                     "epsc_array_sha256", "ipsc_array_sha256"):
            value = getattr(self, name)
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                raise ValueError(f"invalid {name}")
        if _digest(self.epsc_outward_pA) != self.epsc_array_sha256:
            raise ValueError("EPSC array digest changed")
        if _digest(self.ipsc_outward_pA) != self.ipsc_array_sha256:
            raise ValueError("IPSC array digest changed")
        if self.evidence_label == "synthetic":
            if any(value is not None for value in
                   (self.epsc_sample_id, self.ipsc_sample_id, self.registry_sha256)):
                raise ValueError("synthetic paired streams cannot carry animal registry identities")
        elif not (self.epsc_sample_id and self.ipsc_sample_id and self.registry_sha256):
            raise ValueError("non-synthetic paired streams require two sample IDs and a registry hash")
        if self.biological_validation is not False:
            raise ValueError("common-clock replay cannot self-assert biological validation")
        if self.evidence_label == "synthetic":
            for quality in (self.epsc_clamp_quality, self.ipsc_clamp_quality):
                if quality is not None:
                    validate_clamp_quality_receipt(quality)
        elif self.epsc_clamp_quality is None or self.ipsc_clamp_quality is None:
            raise ValueError("non-synthetic paired streams require EPSC and IPSC clamp quality records")
        else:
            validate_clamp_quality_receipt(self.epsc_clamp_quality)
            validate_clamp_quality_receipt(self.ipsc_clamp_quality)
            # A stored receipt can be structurally valid while still being
            # explicitly marked for review or rejection.  Non-synthetic
            # calibration must fail closed in that case, including when a
            # caller constructs this dataclass directly instead of using
            # build_common_synaptic_time_axis().
            if (self.epsc_clamp_quality.get("quality_label") != "pass"
                    or self.ipsc_clamp_quality.get("quality_label") != "pass"):
                raise ValueError("non-synthetic paired streams require passing clamp quality records")
        if self.evidence_label == "animal":
            if self.epsc_identity_sidecar is None or self.ipsc_identity_sidecar is None:
                raise ValueError("animal paired streams require EPSC and IPSC identity sidecars")
            validate_replay_identity(
                self.epsc_identity_sidecar, sample_id=self.epsc_sample_id,
                animal_id=self.animal_id, unit_id=self.cell_id, component="EPSC",
                source_sha256=self.epsc_source_sha256, split=self.split,
            )
            validate_replay_identity(
                self.ipsc_identity_sidecar, sample_id=self.ipsc_sample_id,
                animal_id=self.animal_id, unit_id=self.cell_id, component="IPSC",
                source_sha256=self.ipsc_source_sha256, split=self.split,
            )
        elif self.epsc_identity_sidecar is not None or self.ipsc_identity_sidecar is not None:
            raise ValueError("identity sidecars are only accepted for animal paired streams")
        try:
            expected_creation = self._creation_digest()
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("common-axis metadata cannot be serialized") from exc
        if type(self._created_sha256) is not str or self._created_sha256 != expected_creation:
            raise ValueError("common-axis metadata changed since creation")

    @property
    def n_steps(self) -> int:
        self.validate()
        return int(self.epsc_outward_pA.size)

    def superpose(self) -> np.ndarray:
        """Return explicit signed outward-current sum, without pathway labels."""
        self.validate()
        out = np.asarray(self.epsc_outward_pA + self.ipsc_outward_pA, dtype="<f8")
        out = np.frombuffer(out.tobytes(), dtype="<f8")
        return out

    def superposed_synthetic_replay(self) -> CurrentReplay:
        """Build a synthetic replay for an engineering current-balance probe.

        The resulting replay is deliberately labelled synthetic and therefore
        cannot be used to claim a measured PC, MF, IO or local-inhibitory path.
        """
        if self.evidence_label != "synthetic":
            raise ValueError(
                "real paired EPSC/IPSC streams require a provenance-aware multi-channel runner; "
                "they cannot be relabelled as one synthetic replay"
            )
        values = self.superpose()
        waveform = make_synthetic_waveform(values, sample_interval_ms=self.dt_ms,
                                           receptor="EPSC", holding_mV=-60.0,
                                           animal_id="synthetic_common_axis",
                                           cell_id="synthetic_common_cell",
                                           recording_id="synthetic_common_replay")
        return replay_current(waveform, dt_ms=self.dt_ms,
                              duration_ms=self.duration_ms, start_ms=0.0)

    def receipt(self) -> dict[str, object]:
        self.validate()
        return {
            "schema": "common-synaptic-time-axis/1",
            "animal_id": self.animal_id,
            "cell_id": self.cell_id,
            "recording_id": self.recording_id,
            "condition": self.condition,
            "split": self.split,
            "start_ms": self.start_ms,
            "duration_ms": self.duration_ms,
            "dt_ms": self.dt_ms,
            "steps": self.n_steps,
            "receptors": ["EPSC", "IPSC"],
            "epsc_outward_sha256": self.epsc_source_sha256,
            "ipsc_outward_sha256": self.ipsc_source_sha256,
            "epsc_source_sha256": self.epsc_source_sha256,
            "ipsc_source_sha256": self.ipsc_source_sha256,
            "epsc_array_sha256": self.epsc_array_sha256,
            "ipsc_array_sha256": self.ipsc_array_sha256,
            "epsc_charge_pA_ms": float(np.sum(self.epsc_outward_pA) * self.dt_ms),
            "ipsc_charge_pA_ms": float(np.sum(self.ipsc_outward_pA) * self.dt_ms),
            "evidence_label": self.evidence_label,
            "epsc_sample_id": self.epsc_sample_id,
            "ipsc_sample_id": self.ipsc_sample_id,
            "registry_sha256": self.registry_sha256,
            "epsc_clamp_quality": self.epsc_clamp_quality,
            "ipsc_clamp_quality": self.ipsc_clamp_quality,
            "epsc_identity_sidecar": None if self.epsc_identity_sidecar is None else asdict(self.epsc_identity_sidecar),
            "ipsc_identity_sidecar": None if self.ipsc_identity_sidecar is None else asdict(self.ipsc_identity_sidecar),
            "creation_sha256": self._created_sha256,
            "pathway_assignment": None,
            "superposition": "explicit_only",
            "biological_validation": False,
            "animal_count": 0,
        }


@dataclass(frozen=True)
class MultiChannelSynapticPlan:
    """Explicit future multi-cell EPSC/IPSC delivery plan.

    The current C backend exposes one audited waveform channel.  This object
    therefore stops at a validated, per-cell packet and never submits data to
    that backend.  It exists so a future native ABI can receive independently
    identified channels without reusing a single-cell trace or losing the
    common-clock contract.  A plan is not a biological response model.
    """

    population: str
    channels: tuple[tuple[int, CommonSynapticTimeAxis], ...]
    abi_schema: str = "native-multi-channel-synaptic-waveform/1"

    def _validated_channels(self) -> tuple[tuple[int, CommonSynapticTimeAxis], ...]:
        _identifier(self.population, "population")
        if self.population in {"Ia", "Skin"}:
            raise ValueError("phase encoders cannot receive synaptic current")
        if not isinstance(self.channels, tuple) or not self.channels:
            raise ValueError("channels must be a non-empty tuple")
        seen: set[int] = set()
        seen_cells: set[str] = set()
        validated: list[tuple[int, CommonSynapticTimeAxis]] = []
        for item in self.channels:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("each channel must be a (local_id, CommonSynapticTimeAxis) tuple")
            local_id, axis = item
            if isinstance(local_id, bool) or not isinstance(local_id, int) or local_id < 0:
                raise ValueError("channel local_id must be a non-negative integer")
            if local_id in seen:
                raise ValueError("channel local_id values must be unique")
            if not isinstance(axis, CommonSynapticTimeAxis):
                raise ValueError("each channel must carry a CommonSynapticTimeAxis")
            axis.validate()
            if axis.cell_id in seen_cells:
                raise ValueError("channel cell_id values must be unique")
            seen.add(local_id)
            seen_cells.add(axis.cell_id)
            validated.append((local_id, axis))
        first_axis = validated[0][1]
        shared = ("animal_id", "recording_id", "condition", "split", "start_ms",
                  "duration_ms", "dt_ms", "evidence_label")
        for _, axis in validated[1:]:
            for name in shared:
                left = getattr(first_axis, name)
                right = getattr(axis, name)
                if isinstance(left, float):
                    if not math.isclose(left, right, rel_tol=0.0, abs_tol=1e-12):
                        raise ValueError(f"multi-channel {name} metadata differ")
                elif left != right:
                    raise ValueError(f"multi-channel {name} metadata differ")
        return tuple(validated)

    @property
    def target_local_ids(self) -> tuple[int, ...]:
        return tuple(local_id for local_id, _ in self._validated_channels())

    @property
    def n_steps(self) -> int:
        channels = self._validated_channels()
        return channels[0][1].n_steps

    @property
    def dt_ms(self) -> float:
        channels = self._validated_channels()
        return channels[0][1].dt_ms

    def declaration(self) -> dict[str, object]:
        channels = self._validated_channels()
        axis = channels[0][1]
        return {
            "schema": self.abi_schema,
            "population": self.population,
            "target_local_ids": list(self.target_local_ids),
            "channel_count": len(channels),
            "clock": {
                "start_ms": axis.start_ms,
                "duration_ms": axis.duration_ms,
                "dt_ms": axis.dt_ms,
                "steps": axis.n_steps,
            },
            "evidence_label": axis.evidence_label,
            "channels": [
                {
                    "local_id": local_id,
                    "cell_id": item.cell_id,
                    "epsc_array_sha256": item.epsc_array_sha256,
                    "ipsc_array_sha256": item.ipsc_array_sha256,
                    "epsc_source_sha256": item.epsc_source_sha256,
                    "ipsc_source_sha256": item.ipsc_source_sha256,
                    "creation_sha256": item._created_sha256,
                }
                for local_id, item in channels
            ],
            "native_backend_required": True,
            "delivery_status": "blocked_native_backend",
            "biological_validation": False,
            "animal_count": 0,
        }

    def inward_components(self, *, onset_ms: float = 0.0,
                          duration_ms: float | None = None) -> dict[int, dict[str, np.ndarray]]:
        """Build per-cell inward-positive arrays without invoking a backend."""
        channels = self._validated_channels()
        axis = channels[0][1]
        onset = _ps(onset_ms, "onset_ms")
        duration = _ps(axis.duration_ms, "duration_ms") if duration_ms is None else _ps(duration_ms, "duration_ms")
        axis_duration = _ps(axis.duration_ms, "axis.duration_ms")
        dt = _ps(axis.dt_ms, "dt_ms")
        # The native runner schedules a waveform on right edges and therefore
        # needs one trailing neural step for the first sample at onset=0.
        # Reject a silently pending final sample in this future ABI packet.
        if onset < 0 or duration <= 0 or onset + axis_duration + dt > duration:
            raise ValueError("multi-channel replay window cannot be truncated")
        n = _steps(duration, dt)
        first = onset // dt + 1
        stop = first + axis.n_steps
        output: dict[int, dict[str, np.ndarray]] = {}
        for local_id, item in channels:
            epsc = np.zeros(n, dtype=_FLOAT)
            ipsc = np.zeros(n, dtype=_FLOAT)
            epsc[first:stop] = -item.epsc_outward_pA
            ipsc[first:stop] = -item.ipsc_outward_pA
            output[local_id] = {
                "EPSC": epsc,
                "IPSC": ipsc,
                "total": np.asarray(epsc + ipsc, dtype=_FLOAT),
            }
        return output

    def receipt(self) -> dict[str, object]:
        return self.declaration()

    def require_native_backend(self, capability: object) -> None:
        """Reject execution until a backend explicitly advertises this ABI."""
        available = False
        if isinstance(capability, Mapping):
            available = bool(capability.get("native_multi_channel_waveform", False))
        else:
            available = bool(getattr(capability, "native_multi_channel_waveform", False))
        if not available:
            raise RuntimeError(
                "native multi-channel waveform ABI is unavailable; plan remains delivery-only"
            )


@dataclass(frozen=True)
class NativeMultiChannelSynapticPacket:
    """Per-GID arrays ready for the isolated native replay ABI.

    The packet contains inward-positive pA arrays only.  It never labels a
    component as MF, PC, IO or local inhibition.  Arrays are read-only after
    construction so the receipt hashes and the submitted buffers remain the
    same object-level contract.
    """

    target_gids: np.ndarray
    epsc_inward_pA: np.ndarray
    ipsc_inward_pA: np.ndarray
    dt_ms: float
    n_ticks: int
    declaration: dict[str, object]

    def validate(self) -> None:
        if type(self.target_gids) is not np.ndarray or self.target_gids.dtype != np.dtype("<i4"):
            raise ValueError("native target_gids must be int32")
        if self.target_gids.ndim != 1 or self.target_gids.size == 0:
            raise ValueError("native target_gids must be non-empty")
        if np.any(self.target_gids < 0) or np.any(np.diff(self.target_gids) <= 0):
            raise ValueError("native target_gids must be sorted and unique")
        channels = int(self.target_gids.size)
        for name in ("epsc_inward_pA", "ipsc_inward_pA"):
            values = getattr(self, name)
            if (type(values) is not np.ndarray or values.dtype != np.dtype("<f8")
                    or values.shape != (channels, self.n_ticks) or values.flags.writeable
                    or not np.isfinite(values).all()):
                raise ValueError(f"native {name} has an invalid shape or dtype")
        if not math.isfinite(float(self.dt_ms)) or self.dt_ms <= 0 or self.n_ticks <= 0:
            raise ValueError("native packet clock is invalid")

    def receipt(self) -> dict[str, object]:
        self.validate()
        return {
            "schema": "native-multi-channel-synaptic-waveform/1",
            "target_gid_count": int(self.target_gids.size),
            "target_gid_sha256": _sha(self.target_gids),
            "epsc_inward_array_sha256": _sha(self.epsc_inward_pA),
            "ipsc_inward_array_sha256": _sha(self.ipsc_inward_pA),
            "steps": int(self.n_ticks),
            "dt_ms": float(self.dt_ms),
            "declaration": self.declaration,
            "delivery_status": "ready_native_engineering_transport",
            "biological_validation": False,
            "animal_count": 0,
        }


def expand_multichannel_synaptic_plan(
    plan: MultiChannelSynapticPlan, *, backend: object, condition: str,
    duration_ms: float, capability: object,
) -> NativeMultiChannelSynapticPacket:
    """Resolve local IDs to registered GIDs without copying one trace across cells."""
    if not isinstance(plan, MultiChannelSynapticPlan):
        raise ValueError("plan must be a MultiChannelSynapticPlan")
    plan.require_native_backend(capability)
    channels = plan._validated_channels()
    if not channels:
        raise ValueError("multi-channel plan is empty")
    axis = channels[0][1]
    if axis.condition not in {"synthetic", condition}:
        raise ValueError("multi-channel source condition differs from model condition")
    if not math.isclose(axis.dt_ms, float(backend.dt_ms), rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("multi-channel axis and neural step differ")
    if axis.evidence_label == "animal":
        expected_by_population = {
            "Lat_E_L": "DN_E", "Lat_I_local_L": "DN_I_local",
            "Lat_I_NO_L": "DN_I_NO",
        }
        expected = expected_by_population.get(plan.population)
        if expected is None:
            raise ValueError("animal multi-channel replay is restricted to identified LCN populations")
        for _, item in channels:
            validate_replay_identity(
                item.epsc_identity_sidecar, sample_id=item.epsc_sample_id,
                animal_id=item.animal_id, unit_id=item.cell_id, component="EPSC",
                source_sha256=item.epsc_source_sha256, split=item.split,
                expected_postsynaptic=expected,
            )
            validate_replay_identity(
                item.ipsc_identity_sidecar, sample_id=item.ipsc_sample_id,
                animal_id=item.animal_id, unit_id=item.cell_id, component="IPSC",
                source_sha256=item.ipsc_source_sha256, split=item.split,
                expected_postsynaptic=expected,
            )
    n_ticks = _steps(_ps(duration_ms, "duration_ms"),
                     _ps(float(backend.dt_ms), "backend.dt_ms"))
    components = plan.inward_components(duration_ms=duration_ms)
    population_gids = backend.population_gids(plan.population)
    rows = []
    for local_id, item in channels:
        if local_id >= len(population_gids):
            raise ValueError("multi-channel local_id exceeds population size")
        row = components[local_id]
        gid = int(population_gids[local_id])
        rows.append((gid, local_id, item, row))
    rows.sort(key=lambda item: item[0])
    gids = np.asarray([row[0] for row in rows], dtype="<i4")
    epsc = np.stack([row[3]["EPSC"] for row in rows], axis=0).astype("<f8", copy=False)
    ipsc = np.stack([row[3]["IPSC"] for row in rows], axis=0).astype("<f8", copy=False)
    for values in (gids, epsc, ipsc):
        values.flags.writeable = False
    declaration = plan.declaration()
    declaration = dict(declaration)
    declaration.update({
        "delivery_status": "ready_native_engineering_transport",
        "native_backend_call": "NeuralCircuit.advance_multi_synaptic",
        "resolved_gids": gids.tolist(),
        "resolved_local_ids": [row[1] for row in rows],
        "epsc_inward_array_sha256": _sha(epsc),
        "ipsc_inward_array_sha256": _sha(ipsc),
    })
    packet = NativeMultiChannelSynapticPacket(gids, epsc, ipsc,
                                              float(backend.dt_ms), n_ticks,
                                              declaration)
    packet.validate()
    return packet


def verify_multichannel_delivery(packet: NativeMultiChannelSynapticPacket,
                                 backend: object, events: np.ndarray,
                                 refractory: np.ndarray, charges: np.ndarray) -> dict[str, object]:
    """Verify the native per-channel refractory raster and charge accounting."""
    packet.validate()
    channels = int(packet.target_gids.size)
    if (type(refractory) is not np.ndarray or refractory.dtype != np.dtype("uint8")
            or refractory.shape != (channels, packet.n_ticks)
            or np.any(refractory > 1)):
        raise RuntimeError("native multi-channel refractory raster is invalid")
    if (type(charges) is not np.ndarray or charges.dtype != np.dtype("<f8")
            or charges.shape != (channels, 4) or not np.isfinite(charges).all()):
        raise RuntimeError("native multi-channel charge matrix is invalid")
    expected = np.zeros_like(refractory)
    gid_to_channel = {int(gid): index for index, gid in enumerate(packet.target_gids)}
    for tick, gid in np.asarray(events, dtype=np.int32):
        channel = gid_to_channel.get(int(gid))
        if channel is None:
            continue
        # Native event ticks are right edges.  Refractory exclusion starts at
        # the following left-edge sample, matching verify_common_delivery.
        start = int(tick)
        ref_ticks = int(round(float(backend._fp[int(gid), 5]) / float(backend.dt_ms)))
        if start < 0 or start >= packet.n_ticks:
            continue
        expected[channel, start:min(packet.n_ticks, start + ref_ticks)] = 1
    if not np.array_equal(refractory, expected):
        raise RuntimeError("native multi-channel refractory raster differs from native events")
    expected_charge = np.zeros((channels, 4), dtype="<f8")
    total = packet.epsc_inward_pA + packet.ipsc_inward_pA
    for channel in range(channels):
        values = total[channel]
        mask = refractory[channel].astype(bool)
        expected_charge[channel, 0] = float(np.sum(values) * packet.dt_ms)
        expected_charge[channel, 1] = float(np.sum(values[~mask]) * packet.dt_ms)
        expected_charge[channel, 2] = float(np.sum(np.abs(values)) * packet.dt_ms)
        expected_charge[channel, 3] = float(np.sum(np.abs(values[~mask])) * packet.dt_ms)
    if not np.allclose(charges, expected_charge, rtol=0.0, atol=1e-9):
        raise RuntimeError("native multi-channel charge accounting differs from packet")
    return {
        **packet.receipt(),
        "native_backend_call_verified": True,
        "refractory_raster_sha256": _sha(refractory),
        "channel_charge_pA_ms": charges.tolist(),
        "refractory_excluded_ticks": [int(row.sum()) for row in refractory],
        "delivery_status": "verified_native_engineering_transport",
    }


@dataclass(frozen=True)
class CommonSynapticDrive:
    """Deliver paired EPSC and IPSC components through one addressable cell.

    The backend receives their signed sum for membrane integration. The
    declaration and raw output retain both component traces and source hashes,
    so the runner cannot silently turn a paired recording into one anonymous
    current waveform.
    """

    axis: CommonSynapticTimeAxis
    population: str
    local_id: int
    onset_ms: float = 0.0
    # The canonical backend currently audits one waveform channel.  Keep an
    # explicit future-facing field so a caller cannot silently interpret one
    # target as a population-wide replay.  Multi-target delivery remains
    # fail-closed until a native multi-channel waveform ABI exists.
    target_local_ids: tuple[int, ...] = ()

    def _declared_targets(self) -> tuple[int, ...]:
        targets = self.target_local_ids or (self.local_id,)
        if not isinstance(targets, tuple) or not targets:
            raise ValueError("target_local_ids must be a non-empty tuple")
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in targets):
            raise ValueError("target_local_ids must contain non-negative integers")
        if len(set(targets)) != len(targets):
            raise ValueError("target_local_ids must be unique")
        if self.local_id not in targets:
            raise ValueError("local_id must be included in target_local_ids")
        if len(targets) > 1:
            raise ValueError(
                "multi-target common replay requires a native multi-channel waveform backend"
            )
        return targets

    def declaration(self) -> dict[str, object]:
        self.axis.validate()
        targets = self._declared_targets()
        # A public neighboring recording may be loaded and reviewed, but it
        # cannot be mapped directly onto a current mouse cell.  This check is
        # intentionally at the delivery declaration, after axis validation,
        # so metadata-only provenance and clock audits remain possible.
        if self.axis.evidence_label == "public-neighbor":
            raise ValueError(
                "public-neighbor paired replay is metadata-only and cannot be delivered to the network"
            )
        if self.axis.evidence_label == "animal":
            expected_by_population = {
                "Lat_E_L": "DN_E", "Lat_I_local_L": "DN_I_local",
                "Lat_I_NO_L": "DN_I_NO",
            }
            if self.population not in expected_by_population:
                raise ValueError(
                    "animal paired replay delivery is restricted to identified lateral-nucleus cells"
                )
            expected = expected_by_population[self.population]
            validate_replay_identity(
                self.axis.epsc_identity_sidecar, sample_id=self.axis.epsc_sample_id,
                animal_id=self.axis.animal_id, unit_id=self.axis.cell_id,
                component="EPSC", source_sha256=self.axis.epsc_source_sha256,
                split=self.axis.split, expected_postsynaptic=expected,
            )
            validate_replay_identity(
                self.axis.ipsc_identity_sidecar, sample_id=self.axis.ipsc_sample_id,
                animal_id=self.axis.animal_id, unit_id=self.axis.cell_id,
                component="IPSC", source_sha256=self.axis.ipsc_source_sha256,
                split=self.axis.split, expected_postsynaptic=expected,
            )
        _identifier(self.population, "population")
        if self.population in {"Ia", "Skin"}:
            raise ValueError("phase encoders cannot receive current")
        if not isinstance(self.local_id, int) or isinstance(self.local_id, bool) or self.local_id < 0:
            raise ValueError("local_id must be a non-negative integer")
        _ps(self.onset_ms, "onset_ms")
        if self.axis.evidence_label != "synthetic" and not (
            self.axis.epsc_sample_id and self.axis.ipsc_sample_id and self.axis.registry_sha256
        ):
            raise ValueError("non-synthetic paired streams require two registered sample identities")
        return {
            "drive_kind": "common_synaptic_axis",
            "population": self.population,
            "local_id": int(self.local_id),
            "target_local_ids": [int(value) for value in targets],
            "onset_ms": float(self.onset_ms),
            "axis": self.axis.receipt(),
            "biological_validation": False,
        }

    def plan(self, backend, condition: str, duration_ms: float):
        declaration = self.declaration()
        axis = self.axis
        if axis.condition not in {"synthetic", condition}:
            raise ValueError("paired current source condition differs from model condition")
        if _ps(axis.dt_ms, "axis.dt_ms") != _ps(backend.dt_ms, "backend.dt_ms"):
            raise ValueError("common axis and neural step differ")
        dt = _ps(backend.dt_ms, "backend.dt_ms")
        onset = _ps(self.onset_ms, "onset_ms")
        n = _steps(_ps(duration_ms, "duration_ms"), dt)
        count = axis.n_steps
        if onset // dt + count > n:
            raise ValueError("paired replay window cannot be truncated")
        gids = backend.population_gids(self.population)
        if self.local_id >= len(gids):
            raise ValueError("local_id exceeds population size")
        gid = int(gids[self.local_id])
        first = onset // dt + 1
        stop = min(n, first + count)
        commanded = stop - first
        epsc = np.zeros(n, dtype=_FLOAT)
        ipsc = np.zeros(n, dtype=_FLOAT)
        epsc[first:stop] = -axis.epsc_outward_pA[:commanded]
        ipsc[first:stop] = -axis.ipsc_outward_pA[:commanded]
        trace = np.asarray(epsc + ipsc, dtype=_FLOAT)
        info = dict(
            **declaration,
            gid=gid,
            delay_ticks=1,
            sign="inward_pA = -outward_pA for each component",
            source_ticks=count,
            scheduled_ticks=commanded,
            pending_ticks=count-commanded,
            pending_outward_pA_ms=current_math.charge(
                axis.epsc_outward_pA[commanded:] + axis.ipsc_outward_pA[commanded:], dt
            ),
            scheduled_inward_pA_ms=current_math.charge(trace, dt),
            command_sha256=_sha(trace),
            epsc_command_sha256=_sha(epsc),
            ipsc_command_sha256=_sha(ipsc),
            epsc_scheduled_inward_pA_ms=current_math.charge(epsc, dt),
            ipsc_scheduled_inward_pA_ms=current_math.charge(ipsc, dt),
        )
        return gid, trace, info, {"EPSC": epsc, "IPSC": ipsc}


def verify_common_delivery(drive: CommonSynapticDrive, backend, events, trace, info):
    """Verify native delivery while retaining paired component accounting."""
    declaration = drive.declaration()
    axis = drive.axis
    dt = backend.dt_ms
    n = backend._tick
    gid = int(backend.population_gids(drive.population)[drive.local_id])
    first = _ps(drive.onset_ms, "onset_ms") // _ps(dt, "dt_ms") + 1
    count = axis.n_steps
    stop = min(n, first + count)
    commanded = stop - first
    expected_e = np.zeros(n, dtype=_FLOAT)
    expected_i = np.zeros(n, dtype=_FLOAT)
    expected_e[first:stop] = -axis.epsc_outward_pA[:commanded]
    expected_i[first:stop] = -axis.ipsc_outward_pA[:commanded]
    expected = np.asarray(expected_e + expected_i, dtype=_FLOAT)
    if (info.get("gid") != gid or info.get("drive_kind") != "common_synaptic_axis"
            or info.get("source_ticks") != count
            or info.get("scheduled_ticks") != commanded
            or info.get("pending_ticks") != count-commanded
            or info.get("command_sha256") != _sha(expected)
            or info.get("epsc_command_sha256") != _sha(expected_e)
            or info.get("ipsc_command_sha256") != _sha(expected_i)
            or _sha(trace) != _sha(expected) or info.get("biological_validation") is not False):
        raise RuntimeError("paired command identity or clock changed")
    received, removed = backend.waveform_samples()
    if not np.array_equal(received, expected):
        raise RuntimeError("native paired command differs from declared components")
    refractory = np.zeros(n, dtype=np.uint8)
    ref_ticks = math.floor(backend._fp[gid, 5] / dt + .5)
    for tick in events[events[:, 1] == gid, 0]:
        tick = int(tick)
        if refractory[tick - 1]:
            raise RuntimeError("target fired during a refractory step")
        refractory[tick:tick + ref_ticks] = 1
    if removed.dtype != np.uint8 or not np.array_equal(removed, refractory):
        raise RuntimeError("paired waveform refractory split disagrees with target events")
    charges = backend.waveform_charge()
    balance = current_math.delivery_balance(
        received, removed, charges, info,
        axis.epsc_outward_pA[commanded:] + axis.ipsc_outward_pA[commanded:],
        _ps(dt, "dt_ms"), dt
    )
    info.update(charges, **balance, native_waveform_sha256=_sha(expected),
                native_drive_verified=True, refractory_raster_verified=True,
                refractory_mask_sha256=_sha(removed), refractory_duration_ticks=ref_ticks,
                refractory_excluded_ticks=int(refractory[first:stop].sum()),
                applied_ticks=count - int(refractory[first:stop].sum()),
                command_step_range_half_open=[first, stop], native_steps_including_padding=n,
                epsc_array_sha256=axis.epsc_array_sha256,
                ipsc_array_sha256=axis.ipsc_array_sha256)
    return received, removed


def build_common_synaptic_time_axis(
    epsc: CurrentReplay | CurrentWaveform,
    ipsc: CurrentReplay | CurrentWaveform,
    *, dt_ms: float, duration_ms: float, start_ms: float = 0.0,
    epsc_clamp_quality: dict[str, object] | None = None,
    ipsc_clamp_quality: dict[str, object] | None = None,
    epsc_identity_sidecar: ProjectionIdentityRecord | None = None,
    ipsc_identity_sidecar: ProjectionIdentityRecord | None = None,
) -> CommonSynapticTimeAxis:
    """Align one EPSC and one IPSC recording without merging independent clocks."""
    if not isinstance(epsc, (CurrentReplay, CurrentWaveform)) or not isinstance(ipsc, (CurrentReplay, CurrentWaveform)):
        raise ValueError("EPSC and IPSC must each be a validated waveform or replay")
    if epsc.receptor != "EPSC" or ipsc.receptor != "IPSC":
        raise ValueError("common axis requires one EPSC and one IPSC")
    for name in ("animal_id", "cell_id", "recording_id", "condition", "split", "evidence_label", "preparation"):
        if getattr(epsc, name) != getattr(ipsc, name):
            raise ValueError(f"EPSC/IPSC {name} metadata differ")
    # A shared recording label alone is insufficient to reconstruct simultaneity.
    # Keep the declared acquisition window and source sample clock identical.
    for name in ("record_start_ms", "record_stop_ms", "sample_interval_ms"):
        if not math.isclose(float(getattr(epsc, name)), float(getattr(ipsc, name)),
                            rel_tol=0.0, abs_tol=1e-12):
            raise ValueError(f"EPSC/IPSC {name} clocks differ")
    if epsc.sign_convention != "outward_positive" or ipsc.sign_convention != "outward_positive":
        raise ValueError("both currents must use outward-positive convention")
    e = _as_replay(epsc, dt_ms=dt_ms, duration_ms=duration_ms, start_ms=start_ms)
    i = _as_replay(ipsc, dt_ms=dt_ms, duration_ms=duration_ms, start_ms=start_ms)
    e.validate(); i.validate()
    if e.mean_current_pA.shape != i.mean_current_pA.shape:
        raise ValueError("EPSC and IPSC do not have identical common-clock lengths")
    e_values = np.frombuffer(np.asarray(e.mean_current_pA, dtype="<f8").tobytes(), dtype="<f8")
    i_values = np.frombuffer(np.asarray(i.mean_current_pA, dtype="<f8").tobytes(), dtype="<f8")
    e_source = e._source
    i_source = i._source
    if e.evidence_label != "synthetic":
        if e_source is None or i_source is None:
            raise ValueError("non-synthetic paired streams require registered originals")
        if e_source.registry.sha256 != i_source.registry.sha256:
            raise ValueError("EPSC/IPSC registered sources use different cohort registries")
        registry_sha256 = e_source.registry.sha256
        epsc_sample_id = e_source.sample_id
        ipsc_sample_id = i_source.sample_id
        epsc_clamp_quality = require_clamp_quality(
            epsc_clamp_quality, expected_holding_mV=e.holding_mV
        )
        ipsc_clamp_quality = require_clamp_quality(
            ipsc_clamp_quality, expected_holding_mV=i.holding_mV
        )
    else:
        registry_sha256 = None
        epsc_sample_id = None
        ipsc_sample_id = None
    axis = CommonSynapticTimeAxis(
        animal_id=e.animal_id, cell_id=e.cell_id, recording_id=e.recording_id,
        condition=e.condition, split=e.split, start_ms=float(start_ms),
        duration_ms=float(duration_ms), dt_ms=float(dt_ms),
        epsc_outward_pA=e_values, ipsc_outward_pA=i_values,
        epsc_source_sha256=e.source_sha256, ipsc_source_sha256=i.source_sha256,
        epsc_array_sha256=_digest(e_values), ipsc_array_sha256=_digest(i_values),
        evidence_label=e.evidence_label, epsc_sample_id=epsc_sample_id,
        ipsc_sample_id=ipsc_sample_id, registry_sha256=registry_sha256,
        epsc_clamp_quality=dict(epsc_clamp_quality) if epsc_clamp_quality is not None else None,
        ipsc_clamp_quality=dict(ipsc_clamp_quality) if ipsc_clamp_quality is not None else None,
        epsc_identity_sidecar=epsc_identity_sidecar,
        ipsc_identity_sidecar=ipsc_identity_sidecar,
    ).seal()
    axis.validate()
    return axis


def common_axis_receipt(axis: CommonSynapticTimeAxis) -> dict[str, object]:
    """Return a JSON-safe receipt and avoid serializing the current arrays."""
    return axis.receipt()

