#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dn_sca_tus.evidence_pack import EvidencePackError, parse_evidence_pack_manifest
from dn_sca_tus.evidence_pack.service import (
    EvidencePackImportError,
    _verify_formal_acoustic_audit,
)
from scripts.research.audit_evidence_pack_local_dose_provenance_gate import (
    complete_manifest,
)


PACK_ROOT = ROOT / "research/open_data_v41_local_dose_asset_registry"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "local_dose_asset_registry_contract.json"
V38_AUDIT_PATH = ROOT / "research/open_data_v38_formal_acoustic_provenance/derived/formal_acoustic_provenance_audit.json"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/evidence_pack/schema.py"
IMPORTER_PATH = ROOT / "src/dn_sca_tus/evidence_pack/service.py"
SCHEMA_PATH = ROOT / "models/schemas/dn_tus_evidence_pack_v2.schema.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "local_dose_asset_registry_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rejection_message(
    base: dict[str, Any], mutation: Callable[[dict[str, Any]], None]
) -> str | None:
    payload = deepcopy(base)
    mutation(payload)
    try:
        parse_evidence_pack_manifest(payload)
    except EvidencePackError as exc:
        return str(exc)
    return None


def build_audit() -> dict[str, Any]:
    for path in (CONTRACT_PATH, V38_AUDIT_PATH, IMPLEMENTATION_PATH, IMPORTER_PATH, SCHEMA_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    base = complete_manifest()
    parsed = parse_evidence_pack_manifest(base)
    rejection_cases = {
        "unknown_asset_id": rejection_message(
            base,
            lambda payload: payload["records"][0]["local_dose"].__setitem__(
                "pressure_evidence_asset_id", "not-registered"
            ),
        ),
        "asset_hash_mismatch": rejection_message(
            base,
            lambda payload: payload["local_dose_assets"][0].__setitem__(
                "sha256", "f" * 64
            ),
        ),
        "asset_protocol_mismatch": rejection_message(
            base,
            lambda payload: payload["local_dose_assets"][0].__setitem__(
                "protocol_id", "wrong-protocol"
            ),
        ),
        "asset_license_not_reusable": rejection_message(
            base,
            lambda payload: payload["local_dose_assets"][0]["license"].__setitem__(
                "redistribution_allowed", False
            ),
        ),
        "asset_type_method_mismatch": rejection_message(
            base,
            lambda payload: payload["local_dose_assets"][0].__setitem__(
                "asset_type", "formal_acoustic_field"
            ),
        ),
    }
    try:
        _verify_formal_acoustic_audit(V38_AUDIT_PATH, "current-v38-field")
    except EvidencePackImportError as exc:
        current_v38_rejection = str(exc)
    else:
        current_v38_rejection = None
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "formal_local_dose_asset_registry_and_acoustic_audit_binding_enforced",
        "contract": contract,
        "complete_registry_structure_case": {
            "accepted": parsed.evidence_mode == "formal",
            "asset_count": len(parsed.local_dose_assets),
            "record_count": len(parsed.records),
        },
        "rejection_cases": rejection_cases,
        "current_v38_acoustic_audit_import_rejection": current_v38_rejection,
        "gates": {
            "unregistered_mismatched_or_nonreusable_assets_rejected": all(
                message is not None for message in rejection_cases.values()
            ),
            "complete_registry_structure_accepted": parsed.evidence_mode == "formal",
            "closed_formal_acoustic_audit_rejected_by_importer": current_v38_rejection is not None,
            "current_verified_formal_local_dose_asset_registry_available": False,
            "formal_dn54_input_allowed": False,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (CONTRACT_PATH, V38_AUDIT_PATH, IMPLEMENTATION_PATH, IMPORTER_PATH, SCHEMA_PATH)
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
