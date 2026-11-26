#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import h5py


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v33_s1_pom_bidirectional"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "s1_pom_bidirectional_access_contract.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "s1_pom_bidirectional_access_evidence.json"
LEGACY_ROOT = ROOT / "research/open_data_v3/raw/dandi-001200-tfus-camkii-pv-s1-pom"

SOURCE_PATHS = (
    CONTRACT_PATH,
    METADATA_ROOT / "dandi/001877_dandiset.json",
    METADATA_ROOT / "dandi/001877_draft_version.json",
    METADATA_ROOT / "dandi/001877_draft_info.json",
    METADATA_ROOT / "dandi/001200_dandiset.json",
    METADATA_ROOT / "dandi/001200_draft_version.json",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def decode(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return str(value)


def scalar(handle: h5py.File, path: str) -> str | None:
    if path not in handle:
        return None
    value = handle[path][()]
    if hasattr(value, "reshape") and getattr(value, "size", 0) == 1:
        value = value.reshape(-1)[0]
    return decode(value)


def audit_legacy_nwb() -> dict[str, Any]:
    files = sorted(LEGACY_ROOT.rglob("*.nwb"))
    if not files:
        raise FileNotFoundError(f"missing legacy DANDI 001200 NWB files under {LEGACY_ROOT}")
    subjects: Counter[str] = Counter()
    actual_values: Counter[str] = Counter()
    descriptions: Counter[str] = Counter()
    notes: Counter[str] = Counter()
    session_types: Counter[str] = Counter()
    aggregate = hashlib.sha256()
    for path in files:
        aggregate.update(str(path.relative_to(LEGACY_ROOT)).encode())
        aggregate.update(bytes.fromhex(sha256(path)))
        with h5py.File(path, "r") as handle:
            subjects[scalar(handle, "general/subject/subject_id") or "missing"] += 1
            note = scalar(handle, "general/notes") or "missing"
            notes[note] += 1
            session_types[scalar(handle, "general/optogenetics/OptogeneticStimulusSite/description") or "missing"] += 1
            if "units/celltype_label" in handle:
                dataset = handle["units/celltype_label"]
                descriptions[decode(dataset.attrs.get("description", ""))] += 1
                actual_values.update(decode(value) for value in dataset[:])
    return {
        "file_count": len(files),
        "aggregate_sha256": aggregate.hexdigest(),
        "subject_file_counts": dict(subjects),
        "unit_column_descriptions": dict(descriptions),
        "actual_unit_label_values": dict(actual_values),
        "session_notes": dict(notes),
        "session_types": dict(session_types),
        "per_unit_optotag_identity_available": False,
        "identity_conflict": (
            set(actual_values) == {"S1", "POm"}
            and any("label 1 = RSU, label 2 = FSU" in description for description in descriptions)
        ),
        "interpretation": (
            "The unit column description declares numeric RSU/FSU labels, but every observed value is a recording-region label (S1 or POm). "
            "CaMKII/PV identity appears only in session notes, so individual units cannot be assigned an optotagged identity."
        ),
    }


def build_evidence() -> dict[str, Any]:
    missing = [path for path in SOURCE_PATHS if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing v33 sources: {missing}")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_repository_scoring":
        raise ValueError("v33 contract must be frozen before repository scoring")

    dandiset = json.loads((METADATA_ROOT / "dandi/001877_dandiset.json").read_text(encoding="utf-8"))
    version = json.loads((METADATA_ROOT / "dandi/001877_draft_version.json").read_text(encoding="utf-8"))
    info = json.loads((METADATA_ROOT / "dandi/001877_draft_info.json").read_text(encoding="utf-8"))
    description = version.get("description", "")
    required_description_tokens = (
        "somatosensory cortex (S1)",
        "posterior medial thalamic nucleus (POm)",
        "with or without concurrent tactile stimulation of the hindpaw",
        "CaMKII-positive",
        "PV-positive",
        "SST-positive",
    )
    missing_tokens = [token for token in required_description_tokens if token not in description]
    if missing_tokens:
        raise ValueError(f"DANDI 001877 description missing tokens: {missing_tokens}")

    legacy = audit_legacy_nwb()
    empty = info.get("asset_count") == 0 and info.get("size") == 0
    invalid = info.get("status") == "Invalid"
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in SOURCE_PATHS}
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "declared_S1_POm_bidirectional_tactile_design_found_but_DANDI001877_empty_and_legacy_unit_identity_unresolved",
        "contract": contract,
        "formal_study": {
            "title": dandiset["draft_version"]["name"],
            "doi": "10.1016/j.brs.2026.103151",
            "first_publication_date": "2026-06-26",
            "DANDI_identifier": "001877",
            "license": version.get("license"),
            "repository_open_access_declared": any(item.get("status") == "dandi:OpenAccess" for item in version.get("access", [])),
            "asset_count": info.get("asset_count"),
            "size_bytes": info.get("size"),
            "repository_status": info.get("status"),
            "empty_repository": empty,
            "invalid_repository": invalid,
            "version_validation_errors": info.get("version_validation_errors", []),
            "declared_design": {
                "S1_recording": True,
                "POm_recording": True,
                "tFUS_without_tactile": True,
                "tFUS_with_hindpaw_tactile": True,
                "CaMKII_optotag": True,
                "PV_optotag": True,
                "SST_optotag": True,
                "auditory_control": False,
                "DN_recording": False,
            },
            "raw_trial_data_available": False,
            "formal_parameter_fit_allowed": False,
        },
        "legacy_DANDI_001200_audit": legacy,
        "route_interpretation": {
            "tactile_input_interaction_design_declared": True,
            "ultrasound_somatosensory_confound_isolated": False,
            "auditory_route_isolated": False,
            "cell_type_bidirectional_raw_effect_verified": False,
            "reason": (
                "A tactile sensory-input interaction arm is not equivalent to an ultrasound-matched peripheral somatosensory-confound arm. "
                "The intended 001877 repository has no assets, and legacy 001200 cannot resolve per-unit cell identity."
            ),
        },
        "evidence_gates": {
            "open_animal_S1_POm_bidirectional_raw_data_available": False,
            "per_unit_optotag_identity_available": False,
            "tactile_interaction_design_declared": True,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "formal_raw_parameter_fit_allowed": False,
            "direct_DN_optimization_allowed": False,
            "state_dependent_TUS_mechanism_matrix_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_actions": [
            "Monitor DANDI 001877 until nonzero validated assets are published, then freeze a new version before analysis.",
            "Require per-unit optotag identity rather than session-level virus annotations.",
            "Add auditory-abolished or auditory-matched controls.",
            "Add ultrasound-matched peripheral somatosensory-only or somatosensory-abolished controls.",
            "Do not transfer S1/POm amplitudes to DN subtypes."
        ],
        "source_hashes": source_hashes,
    }


def write_read_only_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o444)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_evidence()
    write_read_only_json(args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name, payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
