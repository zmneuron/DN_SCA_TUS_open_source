from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np

from ..assets import sha256_file
from .dn_tus_calibration import IStimAdapter
from .dn_tus_schema import (
    CELL_TYPES,
    ResponseSurface,
    ResponseSurfaceError,
    ResponseTarget,
    StimulationPoint,
    load_dn_response_surface,
    validate_independent_surfaces,
)


HYPOTHESIS_STATUS = "blocked_hypothesis_only"
HYPOTHESIS_EVIDENCE_LEVEL = "hypothesis_only"
HYPOTHESIS_PROTOCOLS = ("enhancement", "suppression")
BASELINE_STATE_IDS = {
    "enhancement": "normal_v2_locked_hypothesis_enhancement",
    "suppression": "normal_v2_locked_hypothesis_suppression",
}


class HypothesisAssetError(ValueError):
    pass


@dataclass(frozen=True)
class HypothesisAdapterAsset:
    path: Path
    cell_type: str
    protocol_kind: str
    status: str
    evidence_level: str
    baseline_state_id: str
    pressure_points_kpa: tuple[float, ...]
    during_current_pa: tuple[float, ...]
    post_current_pa: tuple[float, ...]
    post_decay_tau_ms: float
    response_surface_sha256: str
    normal_v2_parameters_sha256: str
    hypothesis_basis_ids: tuple[str, ...]

    def adapter_at_pressure(self, pressure_kpa: float) -> IStimAdapter:
        pressure = float(pressure_kpa)
        if not np.isfinite(pressure):
            raise HypothesisAssetError("Hypothesis adapter pressure must be finite")
        lower = self.pressure_points_kpa[0]
        upper = self.pressure_points_kpa[-1]
        if pressure < lower - 1e-9 or pressure > upper + 1e-9:
            raise HypothesisAssetError(
                f"Pressure {pressure:g} kPa is outside the hypothesis adapter hull [{lower:g}, {upper:g}]"
            )
        during = float(np.interp(pressure, self.pressure_points_kpa, self.during_current_pa))
        post = float(np.interp(pressure, self.pressure_points_kpa, self.post_current_pa))
        return IStimAdapter(
            cell_type=self.cell_type,
            during_current_pa=during,
            post_current_pa=post,
            post_decay_tau_ms=self.post_decay_tau_ms,
            evidence_level=self.evidence_level,
            response_surface_sha256=self.response_surface_sha256,
            baseline_state_id=self.baseline_state_id,
        )


@dataclass(frozen=True)
class HypothesisAssetSet:
    protocol_kind: str
    surfaces: Mapping[str, ResponseSurface]
    adapters: Mapping[str, HypothesisAdapterAsset]

    def target(self, cell_type: str, point: StimulationPoint) -> ResponseTarget:
        if cell_type not in self.surfaces:
            raise HypothesisAssetError(f"Unknown DN hypothesis cell type: {cell_type}")
        return self.surfaces[cell_type].lookup(point, BASELINE_STATE_IDS[self.protocol_kind])


def _hex_digest(value: object, label: str) -> str:
    digest = str(value).lower()
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        raise HypothesisAssetError(f"Invalid SHA-256 digest for {label}")
    return digest


def load_hypothesis_adapter(path: Path | str) -> HypothesisAdapterAsset:
    adapter_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(adapter_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HypothesisAssetError(f"Cannot load DN-TUS hypothesis adapter: {adapter_path}") from exc
    required = {
        "schema_version",
        "adapter_type",
        "cell_type",
        "protocol_kind",
        "status",
        "evidence_level",
        "baseline_state_id",
        "pressure_points_kpa",
        "during_current_pA",
        "post_current_pA",
        "post_decay_tau_ms",
        "source_hashes",
        "hypothesis_basis_ids",
        "claim_boundary",
    }
    missing = sorted(required - set(payload))
    if missing:
        raise HypothesisAssetError(f"Hypothesis adapter is missing fields: {', '.join(missing)}")
    if int(payload["schema_version"]) != 1:
        raise HypothesisAssetError("Hypothesis adapter schema_version must be 1")
    if payload["adapter_type"] != "dn_tus_hypothesis_phenomenological_i_stim":
        raise HypothesisAssetError("Unsupported hypothesis adapter_type")
    cell_type = str(payload["cell_type"])
    protocol_kind = str(payload["protocol_kind"])
    if cell_type not in CELL_TYPES or protocol_kind not in HYPOTHESIS_PROTOCOLS:
        raise HypothesisAssetError("Unknown cell type or hypothesis protocol")
    if payload["status"] != HYPOTHESIS_STATUS or payload["evidence_level"] != HYPOTHESIS_EVIDENCE_LEVEL:
        raise HypothesisAssetError("Hypothesis adapters must remain blocked_hypothesis_only")
    if payload["baseline_state_id"] != BASELINE_STATE_IDS[protocol_kind]:
        raise HypothesisAssetError("Hypothesis adapter baseline_state_id does not match its protocol")
    if payload["claim_boundary"] != "not_a_direct_ultrasound_membrane_current":
        raise HypothesisAssetError("Hypothesis adapter must preserve the phenomenological claim boundary")

    pressures = np.asarray(payload["pressure_points_kpa"], dtype=float)
    during = np.asarray(payload["during_current_pA"], dtype=float)
    post = np.asarray(payload["post_current_pA"], dtype=float)
    if pressures.ndim != 1 or pressures.size < 2 or during.shape != pressures.shape or post.shape != pressures.shape:
        raise HypothesisAssetError("Pressure and current curves must be equal one-dimensional vectors")
    if not np.all(np.isfinite(pressures)) or not np.all(np.isfinite(during)) or not np.all(np.isfinite(post)):
        raise HypothesisAssetError("Hypothesis adapter curves must contain finite values")
    if np.any(pressures < 0) or np.any(np.diff(pressures) <= 0):
        raise HypothesisAssetError("Hypothesis adapter pressures must be non-negative and strictly increasing")
    tau = float(payload["post_decay_tau_ms"])
    if not np.isfinite(tau) or tau <= 0:
        raise HypothesisAssetError("post_decay_tau_ms must be positive and finite")
    source_hashes = payload["source_hashes"]
    if not isinstance(source_hashes, dict) or set(source_hashes) != {
        "response_surface_sha256",
        "normal_v2_parameters_sha256",
    }:
        raise HypothesisAssetError("Hypothesis adapter source_hashes are incomplete")
    basis_ids = tuple(str(value) for value in payload["hypothesis_basis_ids"])
    if len(set(basis_ids)) < 2:
        raise HypothesisAssetError("Hypothesis adapter requires at least two Tier B/C basis IDs")
    return HypothesisAdapterAsset(
        path=adapter_path,
        cell_type=cell_type,
        protocol_kind=protocol_kind,
        status=str(payload["status"]),
        evidence_level=str(payload["evidence_level"]),
        baseline_state_id=str(payload["baseline_state_id"]),
        pressure_points_kpa=tuple(float(value) for value in pressures),
        during_current_pa=tuple(float(value) for value in during),
        post_current_pa=tuple(float(value) for value in post),
        post_decay_tau_ms=tau,
        response_surface_sha256=_hex_digest(
            source_hashes["response_surface_sha256"], "response_surface_sha256"
        ),
        normal_v2_parameters_sha256=_hex_digest(
            source_hashes["normal_v2_parameters_sha256"], "normal_v2_parameters_sha256"
        ),
        hypothesis_basis_ids=basis_ids,
    )


def load_hypothesis_asset_set(root: Path | str, protocol_kind: str) -> HypothesisAssetSet:
    if protocol_kind not in HYPOTHESIS_PROTOCOLS:
        raise HypothesisAssetError(f"Unknown DN-TUS hypothesis protocol: {protocol_kind}")
    asset_root = Path(root).expanduser().resolve()
    surfaces: dict[str, ResponseSurface] = {}
    adapters: dict[str, HypothesisAdapterAsset] = {}
    for cell_type in CELL_TYPES:
        surface_path = asset_root / f"{cell_type}_{protocol_kind}_response_surface.csv"
        manifest_path = asset_root / f"{cell_type}_{protocol_kind}_response_surface_manifest.json"
        adapter_path = asset_root / f"{cell_type}_{protocol_kind}_adapter.json"
        surface = load_dn_response_surface(cell_type, surface_path, manifest_path)
        adapter = load_hypothesis_adapter(adapter_path)
        if surface.status != HYPOTHESIS_STATUS or surface.evidence_level != HYPOTHESIS_EVIDENCE_LEVEL:
            raise HypothesisAssetError("Hypothesis response surfaces must remain blocked_hypothesis_only")
        if surface.formal_adapter_allowed:
            raise HypothesisAssetError("Hypothesis response surface cannot enable a formal adapter")
        if adapter.response_surface_sha256 != surface.sha256:
            raise HypothesisAssetError(f"Adapter response-surface hash mismatch for {cell_type}")
        if adapter.cell_type != cell_type or adapter.protocol_kind != protocol_kind:
            raise HypothesisAssetError("Hypothesis adapter identity mismatch")
        surfaces[cell_type] = surface
        adapters[cell_type] = adapter
    validate_independent_surfaces(surfaces.values())
    current_signatures = {
        (adapter.during_current_pa, adapter.post_current_pa, adapter.post_decay_tau_ms)
        for adapter in adapters.values()
    }
    if len(current_signatures) != len(CELL_TYPES):
        raise HypothesisAssetError("DN cell types must not share a hypothesis adapter gain/curve")
    return HypothesisAssetSet(protocol_kind=protocol_kind, surfaces=surfaces, adapters=adapters)


def validate_hypothesis_provenance(
    asset_set: HypothesisAssetSet,
    normal_v2_parameters_path: Path | str,
) -> None:
    expected_parameters_hash = sha256_file(Path(normal_v2_parameters_path).expanduser().resolve())
    for cell_type in CELL_TYPES:
        adapter = asset_set.adapters[cell_type]
        if adapter.normal_v2_parameters_sha256 != expected_parameters_hash:
            raise HypothesisAssetError(f"Normal V2 parameter hash mismatch for {cell_type}")
        surface_sources = set(asset_set.surfaces[cell_type].source_ids)
        if not surface_sources.issubset(adapter.hypothesis_basis_ids):
            raise HypothesisAssetError(f"Untracked hypothesis basis for {cell_type}")

