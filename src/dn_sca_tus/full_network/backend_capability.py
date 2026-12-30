"""Read-only capability audit for the canonical C neural backend.

The audit is deliberately conservative.  It distinguishes the legacy
``wave`` signed-current ABI from the explicit per-GID conductance entry point.
Transport capability is an engineering fact and does not authorize calibrated
TUS parameters or a biological mechanism claim.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
import re
from typing import Mapping


class BackendCapabilityBlockedError(RuntimeError):
    """Raised when a requested backend capability is not exposed by the ABI."""


@dataclass(frozen=True)
class BackendCapabilityReport:
    backend_name: str
    source_hashes: Mapping[str, str]
    legacy_signed_current: bool
    graph_synaptic_conductance_events: bool
    continuous_external_conductance: bool
    receptor_ports: tuple[str, ...]
    membrane_state_slots: int
    evidence_level: str
    blocked_reasons: tuple[str, ...]
    native_multi_channel_waveform: bool = False

    @property
    def canonical_tus_conductance_allowed(self) -> bool:
        return self.continuous_external_conductance

    def require_continuous_tus_conductance(self) -> None:
        if not self.continuous_external_conductance:
            raise BackendCapabilityBlockedError(
                "continuous TUS conductance is unavailable: "
                + ",".join(self.blocked_reasons)
            )

    def receipt(self) -> dict[str, object]:
        return asdict(self)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _strip_c_comments(text: str) -> str:
    """Remove C comments before source capability token checks.

    A comment mentioning a future receptor must not advertise a backend
    capability.  Strings are intentionally left untouched because the current
    audit only uses identifiers that must occur in executable source.
    """

    return re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.DOTALL)


def inspect_canonical_backend(source_dir: str | Path | None = None) -> BackendCapabilityReport:
    """Inspect the current Python/C backend source without importing or running it."""

    base = Path(source_dir) if source_dir is not None else Path(__file__).resolve().parent / "backend"
    neural_py = base / "neural.py"
    neural_c = base / "neural_kernel.c"
    if not neural_py.exists() or not neural_c.exists():
        raise BackendCapabilityBlockedError("canonical backend source files are missing")
    py_text = neural_py.read_text(encoding="utf-8")
    c_text = neural_c.read_text(encoding="utf-8")
    c_code = _strip_c_comments(c_text)
    source_hashes = {
        str(neural_py): _sha256(neural_py),
        str(neural_c): _sha256(neural_c),
    }
    legacy_signed_current = "const double *wave" in c_code and "current+=wave[s]" in c_code
    graph_synaptic = "queue" in c_code and "receptor" in c_code and "peak_nS" in py_text
    continuous = (
        "neural_advance_conductance" in c_code
        and "neural_clear_conductance" in c_code
        and all(
            re.search(rf"\b{re.escape(token)}\b", c_code) is not None
            for token in ("tus_fast", "tus_k", "tus_gaba", "tus_current", "tus_total")
        )
    )
    native_multi = (
        "neural_advance_multi" in c_code
        and "neural_check_multi_interval" in c_code
        and "neural_clear_multi" in c_code
        and all(token in c_code for token in ("syn_epsc", "syn_ipsc", "syn_refractory"))
    )
    # These are the graph and explicit mechanistic receptor semantics exposed
    # by the current C ABI.  The latter are transport capabilities only.  They
    # do not authorize calibrated TUS parameters or a biological claim.
    receptor_ports = ("EX", "IN", "SLOW", "LATIN", "G_FAST", "G_K_US", "G_GABA_TONIC")
    state_slots = 7 if "calloc((size_t)n*7" in c_text else 0
    blocked = []
    if not continuous:
        blocked.append("BACKEND_UNSUPPORTED_CONTINUOUS_TUS_CONDUCTANCE")
    if legacy_signed_current and not continuous:
        blocked.append("LEGACY_SIGNED_CURRENT_IS_NOT_A_CONDUCTANCE_RECEPTOR")
    if not native_multi:
        blocked.append("BACKEND_UNSUPPORTED_NATIVE_MULTI_CHANNEL_WAVEFORM")
    if state_slots != 7:
        blocked.append("UNEXPECTED_MEMBRANE_STATE_LAYOUT")
    return BackendCapabilityReport(
        backend_name="dn_sca_tus.full_network.backend.neural",
        source_hashes=source_hashes,
        legacy_signed_current=legacy_signed_current,
        graph_synaptic_conductance_events=graph_synaptic,
        continuous_external_conductance=continuous,
        native_multi_channel_waveform=native_multi,
        receptor_ports=receptor_ports,
        membrane_state_slots=state_slots,
        evidence_level="engineering_source_audit",
        blocked_reasons=tuple(blocked),
    )


__all__ = [
    "BackendCapabilityBlockedError",
    "BackendCapabilityReport",
    "inspect_canonical_backend",
]
