from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from ..stimulation.dn_tus_protocol import load_dn_stimulation_protocol
from .dn_tus_schema import (
    CELL_TYPES,
    FormalAdapterBlockedError,
    ResponseSurface,
    load_dn_response_surface,
    validate_independent_surfaces,
)


CELL_RESPONSE_PROTOCOLS = {
    "dn-e-cell-response": "dn_excitatory_glutamatergic",
    "dn-i-local-cell-response": "dn_inhibitory_local",
    "dn-i-no-cell-response": "dn_inhibitory_nucleo_olivary",
}
PROTOCOLS = set(CELL_RESPONSE_PROTOCOLS) | {"bidirectional", "confound", "network"}


def _load_surfaces(
    response_assets: Mapping[str, tuple[Path, Path]] | None,
) -> dict[str, ResponseSurface]:
    if response_assets is None:
        raise ValueError("response_assets are required until formal protocol assets are populated")
    surfaces = []
    for cell_type in CELL_TYPES:
        if cell_type not in response_assets:
            raise ValueError(f"Missing response asset for {cell_type}")
        asset, manifest = response_assets[cell_type]
        surfaces.append(load_dn_response_surface(cell_type, asset, manifest))
    return validate_independent_surfaces(surfaces)


def run_hypothesis_only_benchmark(
    surface: ResponseSurface,
    *,
    protocol_asset: Path,
) -> dict:
    protocol = load_dn_stimulation_protocol(protocol_asset, verify_assets=False)
    if not surface.rows:
        return {
            "status": surface.status,
            "protocol_id": protocol.protocol_id,
            "cell_type": surface.cell_type,
            "expected_direction": protocol.expected_direction,
            "response_direction": "unavailable",
            "evidence_level": surface.evidence_level,
            "source_ids": [],
            "target_metrics": {},
            "formal_adapter_allowed": False,
            "block_reason": "No qualifying cell-type-resolved DN ultrasound response rows",
        }
    target = surface.lookup(protocol.stimulation, protocol.baseline_state_id)
    return {
        "status": "hypothesis_only" if not surface.formal_adapter_allowed else "candidate_ready",
        "protocol_id": protocol.protocol_id,
        "cell_type": surface.cell_type,
        "expected_direction": protocol.expected_direction,
        "response_direction": target.response_direction,
        "evidence_level": target.evidence_level,
        "source_ids": list(target.source_ids),
        "target_metrics": dict(target.metrics),
        "formal_adapter_allowed": surface.formal_adapter_allowed,
    }


def run_dn_tus_benchmark(
    protocol: str,
    *,
    protocol_asset: Path,
    response_assets: Mapping[str, tuple[Path, Path]] | None = None,
    output_dir: Path,
    seed: int = 26050800,
    n_runs: int = 10,
) -> dict:
    if protocol not in PROTOCOLS:
        raise ValueError(f"Unknown DN-TUS benchmark protocol: {protocol}")
    if n_runs < 1:
        raise ValueError("n_runs must be positive")
    stimulation = load_dn_stimulation_protocol(protocol_asset, verify_assets=False)
    surfaces = _load_surfaces(response_assets)
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if protocol in CELL_RESPONSE_PROTOCOLS:
        cell_type = CELL_RESPONSE_PROTOCOLS[protocol]
        result = run_hypothesis_only_benchmark(surfaces[cell_type], protocol_asset=protocol_asset)
    else:
        cell_results = {
            cell_type: run_hypothesis_only_benchmark(surface, protocol_asset=protocol_asset)
            for cell_type, surface in surfaces.items()
        }
        formal = all(surface.formal_adapter_allowed for surface in surfaces.values())
        if protocol in {"confound", "network"}:
            status = "blocked_requires_network_runner"
        else:
            status = "candidate_ready" if formal and stimulation.formal_network_allowed else "blocked_hypothesis_only"
        result = {
            "status": status,
            "protocol_id": stimulation.protocol_id,
            "expected_direction": stimulation.expected_direction,
            "cell_results": cell_results,
            "formal_adapter_allowed": formal,
            "network_execution_performed": False,
        }
    manifest = {
        "schema_version": 1,
        "benchmark": protocol,
        "seed": int(seed),
        "n_runs_requested": int(n_runs),
        "result": result,
        "boundary": "This module evaluates DN response assets; network execution is delegated to the runner.",
    }
    output_path = output_dir / f"dn_tus_{protocol}_benchmark.json"
    output_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**result, "manifest": str(output_path)}
