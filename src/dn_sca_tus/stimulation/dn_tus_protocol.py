from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from ..assets import sha256_file
from ..benchmark.dn_tus_schema import CELL_TYPES, StimulationPoint


class ProtocolValidationError(ValueError):
    pass


BLOCKED_PROTOCOL_STATUSES = {
    "blocked_missing_dn_cell_data",
    "blocked_hypothesis_only",
    "blocked_missing_bidirectional_protocol",
}
FORMAL_PROTOCOL_STATUSES = {"candidate_ready", "validated"}


@dataclass(frozen=True)
class AssetReference:
    path: str | None
    sha256: str | None
    evidence_level: str


@dataclass(frozen=True)
class DNStimulationProtocol:
    path: Path
    schema_version: int
    protocol_id: str
    status: str
    expected_direction: str
    stimulation: StimulationPoint
    baseline_state_id: str
    windows_ms: Mapping[str, tuple[float, float]]
    field_asset: AssetReference
    response_surfaces: Mapping[str, AssetReference]
    adapters: Mapping[str, AssetReference]
    controls: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    formal_evidence_pack: AssetReference | None = None
    mechanism_identity: Mapping[str, object] | None = None
    local_dose_contract: Mapping[str, float] | None = None

    @property
    def formal_network_allowed(self) -> bool:
        return self.status in FORMAL_PROTOCOL_STATUSES

    def require_formal_network_ready(self) -> None:
        if not self.formal_network_allowed:
            raise ProtocolValidationError(
                f"Formal DN-TUS network protocol is blocked: status={self.status}"
            )


def _reject_forbidden_overrides(value: object, path: str = "protocol") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).lower()
            if normalized in {"i_stim", "current_pa", "current_override", "cell_type_gain", "gain_by_cell_type"}:
                raise ProtocolValidationError(f"Arbitrary current/gain override is forbidden at {path}.{key}")
            _reject_forbidden_overrides(nested, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_forbidden_overrides(nested, f"{path}[{index}]")


def _asset_reference(payload: object, label: str, *, allow_missing: bool) -> AssetReference:
    if not isinstance(payload, dict):
        raise ProtocolValidationError(f"{label} must be an asset reference")
    path = payload.get("path")
    digest = payload.get("sha256")
    evidence = str(payload.get("evidence_level", ""))
    if evidence not in {"direct_experimental", "hypothesis_only", "not_applicable"}:
        raise ProtocolValidationError(f"{label} has invalid evidence_level")
    if path is None or digest is None:
        if allow_missing and path is None and digest is None:
            return AssetReference(None, None, evidence)
        raise ProtocolValidationError(f"{label} requires path and sha256")
    if not isinstance(path, str) or not path:
        raise ProtocolValidationError(f"{label}.path must be a non-empty string")
    if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
        raise ProtocolValidationError(f"{label}.sha256 must be a hexadecimal SHA-256 digest")
    return AssetReference(path, digest.lower(), evidence)


def _validate_windows(payload: object) -> dict[str, tuple[float, float]]:
    if not isinstance(payload, dict) or set(payload) != {"pre", "during", "post"}:
        raise ProtocolValidationError("windows_ms must define exactly pre, during and post")
    windows: dict[str, tuple[float, float]] = {}
    previous_stop = float("-inf")
    for name in ("pre", "during", "post"):
        value = payload[name]
        if not isinstance(value, list) or len(value) != 2:
            raise ProtocolValidationError(f"windows_ms.{name} must be [start, stop]")
        start, stop = map(float, value)
        if not start < stop or start < previous_stop:
            raise ProtocolValidationError("pre/during/post windows must be ordered and non-overlapping")
        windows[name] = (start, stop)
        previous_stop = stop
    return windows


def _verify_reference(reference: AssetReference, protocol_path: Path, label: str) -> None:
    if reference.path is None:
        raise ProtocolValidationError(f"Cannot verify missing {label}")
    path = Path(reference.path)
    if not path.is_absolute():
        path = (protocol_path.parent / path).resolve()
    if not path.is_file() or sha256_file(path) != reference.sha256:
        raise ProtocolValidationError(f"{label} file is missing or its hash does not match")


def load_dn_stimulation_protocol(
    path: Path | str,
    *,
    verify_assets: bool = True,
) -> DNStimulationProtocol:
    protocol_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(protocol_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProtocolValidationError(f"Cannot load DN-TUS protocol: {protocol_path}") from exc
    _reject_forbidden_overrides(payload)
    schema_version = int(payload.get("schema_version", 0))
    if schema_version not in {1, 2}:
        raise ProtocolValidationError("DN-TUS protocol schema_version must be 1 or 2")
    if payload.get("protocol_type") != "dn_tus_discrete":
        raise ProtocolValidationError("protocol_type must be dn_tus_discrete")
    protocol_id = str(payload.get("protocol_id", ""))
    if not protocol_id:
        raise ProtocolValidationError("protocol_id is required")
    direction = str(payload.get("expected_direction", ""))
    if direction not in {
        "enhancement",
        "suppression",
        "biphasic_enhancement_then_suppression",
    }:
        raise ProtocolValidationError("Invalid expected_direction")
    status = str(payload.get("status", ""))
    if status not in FORMAL_PROTOCOL_STATUSES | BLOCKED_PROTOCOL_STATUSES:
        raise ProtocolValidationError("Invalid DN-TUS protocol status")
    allow_missing = status in BLOCKED_PROTOCOL_STATUSES
    point = StimulationPoint.from_mapping(payload.get("stimulation", {}))
    baseline_state_id = str(payload.get("baseline_state_id", ""))
    if not baseline_state_id:
        raise ProtocolValidationError("baseline_state_id is required")
    windows = _validate_windows(payload.get("windows_ms"))
    field = _asset_reference(payload.get("field_asset"), "field_asset", allow_missing=allow_missing)
    surface_payload = payload.get("response_surfaces")
    adapter_payload = payload.get("adapters")
    if not isinstance(surface_payload, dict) or set(surface_payload) != set(CELL_TYPES):
        raise ProtocolValidationError("response_surfaces must contain the three independent DN cell types")
    if not isinstance(adapter_payload, dict) or set(adapter_payload) != set(CELL_TYPES):
        raise ProtocolValidationError("adapters must contain the three independent DN cell types")
    surfaces = {
        cell_type: _asset_reference(surface_payload[cell_type], f"response_surfaces.{cell_type}", allow_missing=allow_missing)
        for cell_type in CELL_TYPES
    }
    adapters = {
        cell_type: _asset_reference(adapter_payload[cell_type], f"adapters.{cell_type}", allow_missing=allow_missing)
        for cell_type in CELL_TYPES
    }
    populated_surface_paths = [reference.path for reference in surfaces.values() if reference.path is not None]
    if len(populated_surface_paths) != len(set(populated_surface_paths)):
        raise ProtocolValidationError("DN cell types must reference independent response-surface assets")
    controls = tuple(str(value) for value in payload.get("controls", []))
    required_controls = {"sham", "off_focus", "dn_e_direct_ablation", "dn_i_local_ablation", "dn_i_no_no_io_ablation"}
    if not required_controls.issubset(controls):
        raise ProtocolValidationError("DN-TUS protocol is missing required sham, off-focus or mechanism controls")
    evidence_ids = tuple(str(value) for value in payload.get("evidence_ids", []))
    formal_evidence_pack = None
    mechanism_identity = None
    local_dose_contract = None
    if schema_version == 2:
        formal_evidence_pack = _asset_reference(
            payload.get("formal_evidence_pack"),
            "formal_evidence_pack",
            allow_missing=allow_missing,
        )
        mechanism_payload = payload.get("mechanism_identity")
        if not isinstance(mechanism_payload, dict):
            raise ProtocolValidationError("schema v2 mechanism_identity must be an object")
        primary_mechanism = str(mechanism_payload.get("primary_mechanism", ""))
        if primary_mechanism not in {
            "direct_fast_excitation",
            "slow_tonic_gaba",
            "potassium_ahp_adaptation",
        }:
            raise ProtocolValidationError("schema v2 primary_mechanism is invalid")
        reduction = float(mechanism_payload.get("minimum_ablation_reduction_fraction", -1))
        if not 0.5 <= reduction <= 1:
            raise ProtocolValidationError(
                "schema v2 minimum_ablation_reduction_fraction must be in [0.5, 1]"
            )
        mechanism_identity = dict(mechanism_payload)
        dose_payload = payload.get("local_dose_contract")
        if not isinstance(dose_payload, dict):
            raise ProtocolValidationError("schema v2 local_dose_contract must be an object")
        required_dose = {
            "minimum_dn_coverage_fraction",
            "maximum_pc_p95_to_dn_p50_ratio",
            "maximum_temperature_rise_c",
            "maximum_mechanical_index",
        }
        if set(dose_payload) != required_dose:
            raise ProtocolValidationError(
                "schema v2 local_dose_contract must define all formal acoustic limits"
            )
        local_dose_contract = {name: float(value) for name, value in dose_payload.items()}
        if not 0 <= local_dose_contract["minimum_dn_coverage_fraction"] <= 1:
            raise ProtocolValidationError("minimum_dn_coverage_fraction must be in [0, 1]")
        if not 0 <= local_dose_contract["maximum_pc_p95_to_dn_p50_ratio"] <= 1:
            raise ProtocolValidationError("maximum_pc_p95_to_dn_p50_ratio must be in [0, 1]")
        if local_dose_contract["maximum_temperature_rise_c"] > 1:
            raise ProtocolValidationError("maximum_temperature_rise_c cannot exceed 1")
        if local_dose_contract["maximum_mechanical_index"] > 1.9:
            raise ProtocolValidationError("maximum_mechanical_index cannot exceed 1.9")
        required_v2_controls = {
            "all_off",
            "sham",
            "auditory_matched",
            "somatosensory_matched",
            "pc_shifted_off_focus",
            "dn_lateral_off_focus",
            "direct_plus_sensory",
        }
        if not required_v2_controls.issubset(controls):
            raise ProtocolValidationError("schema v2 protocol is missing formal confound controls")
    if status in FORMAL_PROTOCOL_STATUSES:
        if len(set(evidence_ids)) < 2:
            raise ProtocolValidationError("Formal DN-TUS protocol requires at least two independent evidence IDs")
        if any(reference.evidence_level != "direct_experimental" for reference in surfaces.values()):
            raise ProtocolValidationError("Formal DN-TUS protocol requires direct experimental response surfaces")
        if schema_version == 2 and (
            formal_evidence_pack is None
            or formal_evidence_pack.evidence_level != "direct_experimental"
        ):
            raise ProtocolValidationError(
                "Formal schema v2 protocol requires a direct experimental evidence pack"
            )
    if verify_assets:
        _verify_reference(field, protocol_path, "field_asset")
        for cell_type, reference in surfaces.items():
            _verify_reference(reference, protocol_path, f"response_surfaces.{cell_type}")
        for cell_type, reference in adapters.items():
            _verify_reference(reference, protocol_path, f"adapters.{cell_type}")
        if formal_evidence_pack is not None:
            _verify_reference(formal_evidence_pack, protocol_path, "formal_evidence_pack")
    return DNStimulationProtocol(
        path=protocol_path,
        schema_version=schema_version,
        protocol_id=protocol_id,
        status=status,
        expected_direction=direction,
        stimulation=point,
        baseline_state_id=baseline_state_id,
        windows_ms=windows,
        field_asset=field,
        response_surfaces=surfaces,
        adapters=adapters,
        controls=controls,
        evidence_ids=evidence_ids,
        formal_evidence_pack=formal_evidence_pack,
        mechanism_identity=mechanism_identity,
        local_dose_contract=local_dose_contract,
    )
