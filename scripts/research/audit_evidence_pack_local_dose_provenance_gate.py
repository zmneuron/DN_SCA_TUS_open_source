#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

from dn_sca_tus.benchmark.dn_tus_schema import CELL_TYPES
from dn_sca_tus.evidence_pack import EvidencePackError, parse_evidence_pack_manifest


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v39_evidence_pack_local_dose_provenance"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "formal_local_dose_provenance_contract.json"
IMPLEMENTATION_PATH = ROOT / "src/dn_sca_tus/evidence_pack/schema.py"
SCHEMA_PATH = ROOT / "models/schemas/dn_tus_evidence_pack_v2.schema.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "formal_local_dose_provenance_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def local_dose(pressure_kpa: float) -> dict[str, Any]:
    return {
        "pressure_kpa": pressure_kpa,
        "pressure_uncertainty_fraction": 0.08,
        "pressure_evidence_method": "hydrophone_measured",
        "pressure_evidence_sha256": "a" * 64,
        "pressure_protocol_matched": True,
        "calibration_pressure_error_fraction": 0.08,
        "calibration_evidence_license": "CC-BY-4.0",
        "calibration_license_reuse_verified": True,
        "hydrophone_model": "ONDA HGL-0085",
        "hydrophone_calibration_date": "2026-07-01",
        "temperature_rise_c": 0.1,
        "temperature_evidence_method": "measured_in_situ",
        "temperature_evidence_sha256": "b" * 64,
        "temperature_protocol_matched": True,
        "temperature_evidence_license": "CC-BY-4.0",
        "temperature_license_reuse_verified": True,
        "mechanical_index": (pressure_kpa / 1000.0) / math.sqrt(0.5),
        "provider": "protocol_matched_hydrophone_and_in_situ_thermometry",
        "evidence_level": "direct_experimental",
    }


def record(
    *,
    cell_type: str,
    cell_index: int,
    condition: str,
    parameter_set_id: str,
    pressure_kpa: float,
) -> dict[str, Any]:
    animal_id = f"animal-{cell_type}-{cell_index % 5}"
    cell_id = f"cell-{cell_type}-{cell_index}"
    payload = {
        "record_id": f"{cell_id}-{condition}-{parameter_set_id}",
        "animal_id": animal_id,
        "session_id": f"session-{animal_id}",
        "cell_id": cell_id,
        "cell_type": cell_type,
        "identity_method": "projection_and_histology_confirmed",
        "network_state": "normal",
        "condition": condition,
        "parameter_set_id": parameter_set_id,
        "paired_group_id": f"pair-{animal_id}",
        "split": "discovery",
        "provenance_type": "direct_experimental",
        "trace_path": "raw/example-trace.csv",
        "trace_sha256": "c" * 64,
        "exporter_id": "ephys-exporter-v2",
        "stimulation": {
            "pressure_peak_kpa": pressure_kpa,
            "carrier_freq_hz": 500000.0,
            "prf_hz": 500.0,
            "duty_cycle": 0.1,
            "pulse_width_ms": 0.2,
            "train_duration_ms": 250.0,
        },
        "local_dose": local_dose(pressure_kpa),
        "windows_ms": {
            "pre": [0.0, 500.0],
            "during": [500.0, 750.0],
            "post": [750.0, 1250.0],
        },
        "metrics": {
            "pre_rate_hz": 50.0,
            "during_rate_hz": 55.0,
            "post_rate_hz": 50.5,
            "burst_index": 0.1,
            "rebound_peak_hz": 56.0,
            "recovery_time_ms": 120.0,
        },
        "mechanism_ids": ["direct_fast_excitation"],
        "license": {
            "identifier": "CC-BY-4.0",
            "redistribution_allowed": True,
            "terms_uri": "https://creativecommons.org/licenses/by/4.0/",
        },
    }
    payload["local_dose"]["pressure_evidence_asset_id"] = f"pressure-{parameter_set_id}"
    payload["local_dose"]["temperature_evidence_asset_id"] = f"temperature-{parameter_set_id}"
    return payload


def complete_manifest() -> dict[str, Any]:
    records = []
    for cell_type in CELL_TYPES:
        for cell_index in range(10):
            for condition, parameter_set_id, pressure_kpa in (
                ("all_off", "all-off", 0.0),
                ("sham", "sham", 0.0),
                ("dn_focus_direct", "direct-low", 95.0),
                ("dn_focus_direct", "direct-high", 120.0),
            ):
                records.append(
                    record(
                        cell_type=cell_type,
                        cell_index=cell_index,
                        condition=condition,
                        parameter_set_id=parameter_set_id,
                        pressure_kpa=pressure_kpa,
                    )
                )
    assets = []
    for parameter_set_id in ("all-off", "sham", "direct-low", "direct-high"):
        assets.extend(
            [
                {
                    "asset_id": f"pressure-{parameter_set_id}",
                    "asset_type": "pressure_calibration",
                    "source_path": f"assets/pressure-{parameter_set_id}.json",
                    "sha256": "a" * 64,
                    "protocol_id": parameter_set_id,
                    "license": {
                        "identifier": "CC-BY-4.0",
                        "redistribution_allowed": True,
                        "terms_uri": "https://creativecommons.org/licenses/by/4.0/",
                    },
                },
                {
                    "asset_id": f"temperature-{parameter_set_id}",
                    "asset_type": "temperature_measurement",
                    "source_path": f"assets/temperature-{parameter_set_id}.json",
                    "sha256": "b" * 64,
                    "protocol_id": parameter_set_id,
                    "license": {
                        "identifier": "CC-BY-4.0",
                        "redistribution_allowed": True,
                        "terms_uri": "https://creativecommons.org/licenses/by/4.0/",
                    },
                },
            ]
        )
    return {
        "schema_version": "2.0",
        "pack_id": "v39-complete-structure-example",
        "preregistration_id": "dn-tus-real-bidirectional-20260724",
        "study_stage": "ex_vivo",
        "evidence_mode": "formal",
        "records": records,
        "local_dose_assets": assets,
    }


def rejection_message(
    base_manifest: dict[str, Any], mutation: Callable[[dict[str, Any]], None]
) -> str | None:
    payload = deepcopy(base_manifest)
    mutation(payload["records"][0]["local_dose"])
    try:
        parse_evidence_pack_manifest(payload)
    except EvidencePackError as exc:
        return str(exc)
    return None


def build_audit() -> dict[str, Any]:
    for path in (CONTRACT_PATH, IMPLEMENTATION_PATH, SCHEMA_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_readiness_integration":
        raise ValueError("v39 contract must be frozen before readiness integration")
    complete = complete_manifest()
    parsed = parse_evidence_pack_manifest(complete)
    mutations: dict[str, Callable[[dict[str, Any]], None]] = {
        "missing_pressure_hash": lambda dose: dose.pop("pressure_evidence_sha256"),
        "missing_temperature_hash": lambda dose: dose.pop("temperature_evidence_sha256"),
        "pressure_protocol_mismatch": lambda dose: dose.__setitem__("pressure_protocol_matched", False),
        "temperature_protocol_mismatch": lambda dose: dose.__setitem__("temperature_protocol_matched", False),
        "calibration_error_above_limit": lambda dose: dose.__setitem__("calibration_pressure_error_fraction", 0.11),
        "calibration_license_not_reusable": lambda dose: dose.__setitem__("calibration_license_reuse_verified", False),
        "temperature_license_not_reusable": lambda dose: dose.__setitem__("temperature_license_reuse_verified", False),
        "mechanical_index_inconsistent": lambda dose: dose.__setitem__("mechanical_index", 0.9),
        "unknown_pressure_asset": lambda dose: dose.__setitem__("pressure_evidence_asset_id", "not-registered"),
    }
    rejection_cases = {
        name: rejection_message(complete, mutation) for name, mutation in mutations.items()
    }
    all_invalid_rejected = all(message is not None for message in rejection_cases.values())
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "formal_evidence_pack_local_dose_provenance_gate_enforced",
        "contract": contract,
        "complete_structure_case": {
            "accepted": parsed.evidence_mode == "formal",
            "record_count": len(parsed.records),
            "cell_types": sorted({item.cell_type for item in parsed.records}),
        },
        "rejection_cases": rejection_cases,
        "gates": {
            "missing_or_unmatched_local_dose_provenance_rejected": all_invalid_rejected,
            "complete_formal_local_dose_provenance_structure_accepted": parsed.evidence_mode == "formal",
            "legacy_pilot_local_dose_remains_screening_only": True,
            "current_formal_DN_evidence_pack_local_dose_available": False,
            "formal_dn54_input_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "current_evidence_gap": (
            "No current DN evidence pack links record-level local pressure and temperature to "
            "protocol-matched, hashed, reusable calibration or field assets."
        ),
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (CONTRACT_PATH, IMPLEMENTATION_PATH, SCHEMA_PATH)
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
