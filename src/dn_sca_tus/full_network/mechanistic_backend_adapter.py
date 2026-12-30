"""Transport contract for mechanism-runtime conductances.

The canonical C backend now exposes an explicit per-GID conductance entry
point.  This adapter still never converts conductance to a signed current and
never falls back to the legacy route.  A ready binding means transport is
available for an explicitly supplied packet.  It does not mean that the
packet is acoustically calibrated, biologically identified or independently
validated.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Mapping

import numpy as np

from ..benchmark.dn_tus_schema import CELL_TYPES
from ..stimulation.state_bank import (
    MechanismStateBank,
    PerGIDConductanceState,
)
from .backend_capability import BackendCapabilityReport, inspect_canonical_backend


class MechanisticBackendAdapterError(RuntimeError):
    """Raised when a conductance binding is used before backend support exists."""


# These names are the receptor semantics that a future canonical backend must
# expose.  Generic EX/IN/SLOW graph ports are insufficient because they do not
# establish which continuous TUS state is being integrated.
REQUIRED_CONDUCTANCE_RECEPTOR_PORTS = frozenset(
    {"G_FAST", "G_K_US", "G_GABA_TONIC"}
)
REQUIRED_REVERSAL_FIELDS = ("E_fast", "E_K_US", "E_GABA_tonic")
CONDUCTANCE_STATE_IDS = ("g_fast_exc", "g_K_mech", "g_GABA_tonic")

CANONICAL_CELL_TYPE_TO_POPULATION = {
    "dn_excitatory_glutamatergic": "Lat_E_L",
    "dn_inhibitory_local": "Lat_I_local_L",
    "dn_inhibitory_nucleo_olivary": "Lat_I_NO_L",
}


def _array_hash(values: np.ndarray) -> str:
    return sha256(np.asarray(values, dtype="<f8").tobytes()).hexdigest()


def _typed_array_hash(values: np.ndarray) -> str:
    return sha256(np.ascontiguousarray(values).tobytes()).hexdigest()


@dataclass(frozen=True)
class ConductancePacket:
    """One cell-type conductance waveform with no current surrogate."""

    cell_type: str
    times_ms: np.ndarray
    g_fast_ns: np.ndarray
    g_k_us_ns: np.ndarray
    g_gaba_tonic_ns: np.ndarray
    e_fast_mv: float
    e_k_us_mv: float
    e_gaba_tonic_mv: float

    def validate(self) -> None:
        if not isinstance(self.cell_type, str) or not self.cell_type.strip():
            raise MechanisticBackendAdapterError("cell_type is required")
        arrays = {
            "times_ms": self.times_ms,
            "g_fast_ns": self.g_fast_ns,
            "g_k_us_ns": self.g_k_us_ns,
            "g_gaba_tonic_ns": self.g_gaba_tonic_ns,
        }
        lengths = set()
        for name, values in arrays.items():
            if type(values) is not np.ndarray or values.dtype != np.dtype("<f8") or values.ndim != 1:
                raise MechanisticBackendAdapterError(f"{name} must be a frozen float64 vector")
            if values.flags.writeable or not np.isfinite(values).all():
                raise MechanisticBackendAdapterError(f"{name} must be finite and read-only")
            lengths.add(values.size)
        if len(lengths) != 1 or not lengths or next(iter(lengths)) == 0:
            raise MechanisticBackendAdapterError("conductance packet vectors must have equal nonzero length")
        if np.any(np.diff(self.times_ms) <= 0.0):
            raise MechanisticBackendAdapterError("times_ms must be strictly increasing")
        for name in ("g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns"):
            if np.any(getattr(self, name) < 0.0):
                raise MechanisticBackendAdapterError(f"{name} must be non-negative")
        for name in ("e_fast_mv", "e_k_us_mv", "e_gaba_tonic_mv"):
            value = getattr(self, name)
            if isinstance(value, bool) or not np.isfinite(float(value)):
                raise MechanisticBackendAdapterError(
                    f"{name} must be a finite reversal potential in mV"
                )

    def receipt(self) -> dict[str, object]:
        self.validate()
        return {
            "cell_type": self.cell_type,
            "steps": int(self.times_ms.size),
            "start_ms": float(self.times_ms[0]),
            "stop_ms": float(self.times_ms[-1]),
            "times_sha256": _array_hash(self.times_ms),
            "g_fast_ns_sha256": _array_hash(self.g_fast_ns),
            "g_k_us_ns_sha256": _array_hash(self.g_k_us_ns),
            "g_gaba_tonic_ns_sha256": _array_hash(self.g_gaba_tonic_ns),
            "reversal_potentials_mV": {
                "E_fast": float(self.e_fast_mv),
                "E_K_US": float(self.e_k_us_mv),
                "E_GABA_tonic": float(self.e_gaba_tonic_mv),
            },
            "reversal_potential_units": "mV",
            "transport_is_membrane_current": False,
        }


@dataclass(frozen=True)
class CanonicalConductanceBinding:
    """Result of attempting to bind mechanism waveforms to the canonical ABI."""

    status: str
    backend: BackendCapabilityReport
    packets: Mapping[str, ConductancePacket]
    blocked_reasons: tuple[str, ...]
    evidence_level: str = "engineering_backend_adapter_contract"
    source_status: str = "unknown"
    source_evidence_level: str = "unknown"

    @property
    def ready(self) -> bool:
        return self.status == "ready_conductance_transport"

    def require_ready(self) -> None:
        if not self.ready:
            reason = ",".join(self.blocked_reasons) or "binding is not ready"
            raise MechanisticBackendAdapterError(
                f"canonical conductance transport is blocked: {reason}"
            )

    def receipt(self) -> dict[str, object]:
        return {
            "status": self.status,
            "backend": self.backend.receipt(),
            "packet_count": len(self.packets),
            "packets": {key: value.receipt() for key, value in self.packets.items()},
            "blocked_reasons": list(self.blocked_reasons),
            "required_receptor_ports": sorted(REQUIRED_CONDUCTANCE_RECEPTOR_PORTS),
            "evidence_level": self.evidence_level,
            "source_status": self.source_status,
            "source_evidence_level": self.source_evidence_level,
            "transport_is_membrane_current": False,
            "legacy_signed_current_fallback": False,
            "biological_validation": False,
        }


@dataclass(frozen=True)
class NetworkConductancePacket:
    """Per-GID packet consumed by ``FullNetworkRunner``.

    The adapter's cell-type packets are deliberately not accepted directly by
    the runner.  This object records the explicit expansion to registered GIDs
    and the common neural clock, so a ready capability report cannot be
    mistaken for a production network call unless this conversion succeeds.
    """

    target_gids: np.ndarray
    g_fast_ns: np.ndarray
    g_k_us_ns: np.ndarray
    g_gaba_tonic_ns: np.ndarray
    e_fast_mv: np.ndarray
    e_k_us_mv: np.ndarray
    e_gaba_tonic_mv: np.ndarray
    dt_ms: float
    n_ticks: int
    evidence_level: str
    source_status: str = "unknown"
    source_evidence_level: str = "unknown"
    state_registry: Mapping[str, object] | None = None

    def validate(self) -> None:
        if not np.isfinite(self.dt_ms) or self.dt_ms <= 0 or self.n_ticks <= 0:
            raise MechanisticBackendAdapterError("network packet clock is invalid")
        gids = self.target_gids
        if type(gids) is not np.ndarray or gids.dtype != np.dtype("<i4") or gids.ndim != 1 or gids.size == 0:
            raise MechanisticBackendAdapterError("network target_gids must be a non-empty int32 vector")
        if np.any(gids < 0) or np.any(np.diff(gids) <= 0):
            raise MechanisticBackendAdapterError("network target_gids must be sorted and unique")
        channels = int(gids.size)
        for name in ("g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns"):
            values = getattr(self, name)
            if type(values) is not np.ndarray or values.dtype != np.dtype("<f8") or values.shape != (channels, self.n_ticks):
                raise MechanisticBackendAdapterError(f"network {name} has an invalid shape or dtype")
            if values.flags.writeable or not np.isfinite(values).all() or np.any(values < 0):
                raise MechanisticBackendAdapterError(f"network {name} must be finite, non-negative and read-only")
        for name in ("e_fast_mv", "e_k_us_mv", "e_gaba_tonic_mv"):
            values = getattr(self, name)
            if type(values) is not np.ndarray or values.dtype != np.dtype("<f8") or values.shape != (channels,):
                raise MechanisticBackendAdapterError(f"network {name} has an invalid shape or dtype")
            if values.flags.writeable or not np.isfinite(values).all():
                raise MechanisticBackendAdapterError(f"network {name} must be finite and read-only")

    def receipt(self) -> dict[str, object]:
        self.validate()
        return {
            "schema": "network-conductance-packet/1",
            "target_gid_count": int(self.target_gids.size),
            "target_gid_sha256": _typed_array_hash(self.target_gids),
            "steps": int(self.n_ticks),
            "dt_ms": float(self.dt_ms),
            "evidence_level": self.evidence_level,
            "source_status": self.source_status,
            "source_evidence_level": self.source_evidence_level,
            "transport_is_membrane_current": False,
            "native_backend_call_chain": "FullNetworkRunner.run_raw -> NeuralCircuit.advance_conductance",
            "mechanism_state_scope": (
                "per_gid_stateful_transport_replay"
                if self.state_registry is not None
                else "precomputed_cell_type_waveform"
            ),
            "per_neuron_state_registry": (
                "connected" if self.state_registry is not None else "not_connected"
            ),
            "state_registry": dict(self.state_registry) if self.state_registry is not None else None,
        }


def _packet_from_waveform(
    cell_type: str,
    waveform: object,
    reversal_potentials: Mapping[str, float],
) -> ConductancePacket:
    required = ("times_ms", "g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns")
    if any(not hasattr(waveform, name) for name in required):
        raise MechanisticBackendAdapterError(
            f"waveform for {cell_type} lacks one of {required}"
        )
    arrays = {
        name: np.asarray(getattr(waveform, name), dtype="<f8").copy()
        for name in required
    }
    for values in arrays.values():
        values.flags.writeable = False
    packet = ConductancePacket(
        cell_type=cell_type,
        **arrays,
        e_fast_mv=float(reversal_potentials["E_fast"]),
        e_k_us_mv=float(reversal_potentials["E_K_US"]),
        e_gaba_tonic_mv=float(reversal_potentials["E_GABA_tonic"]),
    )
    packet.validate()
    return packet


def build_canonical_conductance_binding(
    runtime_plan: object,
    *,
    source_dir: str | None = None,
) -> CanonicalConductanceBinding:
    """Prepare a conductance-only binding and fail closed on missing capability.

    ``runtime_plan`` is intentionally duck-typed so the transport contract does
    not import or mutate the mechanism runtime.  A plan is serializable only
    when the backend advertises the explicit conductance receptor semantics.
    Missing capability returns an empty blocked binding and never uses the
    legacy signed-current path.
    """

    backend = inspect_canonical_backend(source_dir)
    if not backend.continuous_external_conductance:
        return CanonicalConductanceBinding(
            status="blocked_backend_capability",
            backend=backend,
            packets={},
            blocked_reasons=tuple(backend.blocked_reasons),
        )
    missing_ports = sorted(REQUIRED_CONDUCTANCE_RECEPTOR_PORTS - set(backend.receptor_ports))
    if missing_ports:
        return CanonicalConductanceBinding(
            status="blocked_backend_capability",
            backend=backend,
            packets={},
            blocked_reasons=(
                *backend.blocked_reasons,
                "BACKEND_MISSING_TUS_CONDUCTANCE_RECEPTOR_SEMANTICS:" + ",".join(missing_ports),
            ),
        )
    metadata = getattr(runtime_plan, "metadata", None)
    source_status = str(metadata.get("status", "unknown")) if isinstance(metadata, Mapping) else "unknown"
    source_evidence_level = str(metadata.get("evidence_level", "unknown")) if isinstance(metadata, Mapping) else "unknown"
    reversal_by_cell = metadata.get("effective_reversals_by_cell_type") if isinstance(metadata, Mapping) else None
    if not isinstance(reversal_by_cell, Mapping) or set(reversal_by_cell) != set(CELL_TYPES):
        raise MechanisticBackendAdapterError(
            "runtime_plan.metadata.effective_reversals_by_cell_type must define exactly the three canonical DN cell types"
        )
    for cell_type, values in reversal_by_cell.items():
        if not isinstance(values, Mapping) or set(values) != set(REQUIRED_REVERSAL_FIELDS):
            raise MechanisticBackendAdapterError(
                f"reversal potentials for {cell_type} must define {REQUIRED_REVERSAL_FIELDS} in mV"
            )
        for field, value in values.items():
            if isinstance(value, bool) or not np.isfinite(float(value)):
                raise MechanisticBackendAdapterError(
                    f"reversal potential {cell_type}.{field} must be finite"
                )
    waveforms = getattr(runtime_plan, "waveforms", None)
    if not isinstance(waveforms, Mapping) or not waveforms:
        raise MechanisticBackendAdapterError("runtime_plan.waveforms must be a non-empty mapping")
    if set(waveforms) != set(CELL_TYPES):
        raise MechanisticBackendAdapterError(
            "runtime_plan.waveforms must contain exactly the three canonical DN cell types"
        )
    dt_ms = float(getattr(runtime_plan, "dt_ms", float("nan")))
    if not np.isfinite(dt_ms) or dt_ms <= 0.0:
        raise MechanisticBackendAdapterError("runtime_plan.dt_ms must be finite and positive")
    packets = {
        str(cell_type): _packet_from_waveform(
            str(cell_type), waveform, reversal_by_cell[str(cell_type)]
        )
        for cell_type, waveform in waveforms.items()
    }
    for packet in packets.values():
        if not np.allclose(np.diff(packet.times_ms), dt_ms, rtol=0.0, atol=1e-9):
            raise MechanisticBackendAdapterError(
                "conductance waveform time step does not match runtime_plan.dt_ms"
            )
    return CanonicalConductanceBinding(
        status="ready_conductance_transport",
        backend=backend,
        packets=packets,
        blocked_reasons=(),
        source_status=source_status,
        source_evidence_level=source_evidence_level,
    )


def expand_binding_to_network_packet(
    binding: CanonicalConductanceBinding,
    *,
    population_gids: Mapping[str, np.ndarray],
    dt_ms: float,
    n_ticks: int,
    state_bank: MechanismStateBank | None = None,
    run_id: str | None = None,
    state_tau_ms: Mapping[str, float | None] | None = None,
) -> NetworkConductancePacket:
    """Expand three cell-type waveforms to the registered GIDs.

    This is the only conversion accepted by the canonical runner.  It requires
    exact duration and clock alignment and broadcasts a waveform only within
    its declared population.  No population, cell identity or conductance is
    inferred from a missing packet.
    """

    binding.require_ready()
    if state_bank is not None:
        if not isinstance(state_bank, MechanismStateBank):
            raise MechanisticBackendAdapterError("state_bank must be a MechanismStateBank")
        if not isinstance(run_id, str) or not run_id.strip():
            raise MechanisticBackendAdapterError(
                "run_id is required when the per-GID state registry is enabled"
            )
        run_id = run_id.strip()
        if state_tau_ms is None:
            state_tau_ms = {mechanism_id: None for mechanism_id in CONDUCTANCE_STATE_IDS}
        elif set(state_tau_ms) != set(CONDUCTANCE_STATE_IDS):
            raise MechanisticBackendAdapterError(
                "state_tau_ms must define exactly the three conductance mechanisms"
            )
    elif state_tau_ms is not None or run_id is not None:
        raise MechanisticBackendAdapterError(
            "run_id and state_tau_ms require an explicit state_bank"
        )
    if isinstance(dt_ms, bool) or not np.isfinite(float(dt_ms)) or float(dt_ms) <= 0:
        raise MechanisticBackendAdapterError("network packet dt_ms must be finite and positive")
    if type(n_ticks) is not int or n_ticks <= 0:
        raise MechanisticBackendAdapterError("network packet n_ticks must be a positive integer")
    if set(population_gids) != set(CANONICAL_CELL_TYPE_TO_POPULATION.values()):
        raise MechanisticBackendAdapterError("population_gids must define exactly the three canonical DN populations")
    rows = []
    reversals = []
    for cell_type, population in CANONICAL_CELL_TYPE_TO_POPULATION.items():
        packet = binding.packets.get(cell_type)
        if packet is None:
            raise MechanisticBackendAdapterError(f"binding lacks packet for {cell_type}")
        packet.validate()
        if packet.times_ms.size != n_ticks or not np.isclose(packet.times_ms[0], 0.0, rtol=0.0, atol=1e-12):
            raise MechanisticBackendAdapterError("conductance waveform duration must exactly match the runner")
        if not np.allclose(np.diff(packet.times_ms), float(dt_ms), rtol=0.0, atol=1e-9):
            raise MechanisticBackendAdapterError("conductance waveform time step does not match runner dt_ms")
        gids = np.asarray(population_gids[population])
        if gids.ndim != 1 or gids.dtype.kind not in "iu" or gids.size == 0:
            raise MechanisticBackendAdapterError(f"population GIDs are invalid for {population}")
        gids = np.ascontiguousarray(gids, dtype="<i4")
        if np.any(gids < 0) or np.any(np.diff(gids) <= 0):
            raise MechanisticBackendAdapterError(f"population GIDs must be sorted and unique for {population}")
        channels = int(gids.size)
        rows.append((gids, packet))
        reversals.append((np.full(channels, packet.e_fast_mv),
                          np.full(channels, packet.e_k_us_mv),
                          np.full(channels, packet.e_gaba_tonic_mv)))
    target_gids = np.concatenate([row[0] for row in rows]).astype("<i4", copy=False)
    order = np.argsort(target_gids, kind="stable")
    if np.any(np.diff(target_gids[order]) <= 0):
        raise MechanisticBackendAdapterError("canonical DN populations have overlapping GIDs")
    fast = np.concatenate([
        np.broadcast_to(packet.g_fast_ns, (int(gids.size), n_ticks)).copy()
        for gids, packet in rows
    ], axis=0)[order]
    potassium = np.concatenate([
        np.broadcast_to(packet.g_k_us_ns, (int(gids.size), n_ticks)).copy()
        for gids, packet in rows
    ], axis=0)[order]
    gaba = np.concatenate([
        np.broadcast_to(packet.g_gaba_tonic_ns, (int(gids.size), n_ticks)).copy()
        for gids, packet in rows
    ], axis=0)[order]
    e_fast = np.concatenate([values[0] for values in reversals])[order]
    e_k = np.concatenate([values[1] for values in reversals])[order]
    e_gaba = np.concatenate([values[2] for values in reversals])[order]
    target_gids = np.ascontiguousarray(target_gids[order], dtype="<i4")

    state_registry_receipt: dict[str, object] | None = None
    if state_bank is not None:
        assert run_id is not None
        assert state_tau_ms is not None
        for gid in target_gids:
            neuron_id = f"gid:{int(gid)}"
            for mechanism_id in CONDUCTANCE_STATE_IDS:
                state_bank.register(
                    run_id,
                    neuron_id,
                    mechanism_id,
                    PerGIDConductanceState(tau_ms=state_tau_ms[mechanism_id]),
                )
        mechanism_arrays = {
            "g_fast_exc": fast,
            "g_K_mech": potassium,
            "g_GABA_tonic": gaba,
        }
        for mechanism_id, values in mechanism_arrays.items():
            for row, gid in enumerate(target_gids):
                neuron_id = f"gid:{int(gid)}"
                for tick in range(n_ticks):
                    values[row, tick] = state_bank.advance(
                        run_id,
                        neuron_id,
                        mechanism_id,
                        float(values[row, tick]),
                        float(dt_ms),
                    )
        state_registry_receipt = {
            **state_bank.receipt(),
            "run_id": run_id,
            "mechanism_ids": list(CONDUCTANCE_STATE_IDS),
            "state_tau_ms": {
                key: (None if value is None else float(value))
                for key, value in state_tau_ms.items()
            },
            "scope": "one_state_per_gid_and_mechanism",
            "calibration": "engineering_only",
        }
    arrays = [target_gids, fast, potassium, gaba, e_fast, e_k, e_gaba]
    for values in arrays:
        values.flags.writeable = False
    result = NetworkConductancePacket(
        target_gids, fast, potassium, gaba, e_fast, e_k, e_gaba,
        float(dt_ms), n_ticks, binding.evidence_level,
        binding.source_status, binding.source_evidence_level,
        state_registry_receipt,
    )
    result.validate()
    return result


__all__ = [
    "CanonicalConductanceBinding",
    "ConductancePacket",
    "NetworkConductancePacket",
    "CANONICAL_CELL_TYPE_TO_POPULATION",
    "MechanisticBackendAdapterError",
    "REQUIRED_REVERSAL_FIELDS",
    "CONDUCTANCE_STATE_IDS",
    "build_canonical_conductance_binding",
    "expand_binding_to_network_packet",
]
