#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v40_cerebellar_thermal_behavior"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "cerebellar_thermal_behavior_access_contract.json"
SNAPSHOT_PATH = METADATA_ROOT / "api/mendeley_snapshot_v2.json"
FILES_PATH = METADATA_ROOT / "api/mendeley_files_v2.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "cerebellar_thermal_behavior_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def find_raw_file(index: int, filename: str) -> Path:
    candidate = RAW_ROOT / f"{index:02d}_{filename}"
    if not candidate.is_file():
        raise FileNotFoundError(candidate)
    return candidate


def verify_downloads(file_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    verified = []
    for index, record in enumerate(file_records, 1):
        path = find_raw_file(index, record["filename"])
        observed = sha256(path)
        expected = record["content_details"]["sha256_hash"]
        if observed != expected:
            raise ValueError(f"SHA-256 mismatch for {path.name}")
        verified.append(
            {
                "filename": record["filename"],
                "local_path": str(path.relative_to(ROOT)),
                "size_bytes": path.stat().st_size,
                "sha256": observed,
                "content_type": record["content_details"]["content_type"],
            }
        )
    return verified


def extract_behavior(file_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, record in enumerate(file_records, 1):
        if "day " not in record["filename"].lower():
            continue
        path = find_raw_file(index, record["filename"])
        worksheet = load_workbook(path, data_only=True, read_only=True).worksheets[0]
        for values in worksheet.iter_rows(min_row=2, values_only=True):
            if values[0] is None:
                continue
            rows.append(
                {
                    "animal_id": str(values[0]),
                    "beam_width": str(values[1]),
                    "group_label": str(values[2]),
                    "total_time_s": float(values[3]),
                    "transit_time_s": float(values[4]),
                    "foot_slips": float(values[5]),
                    "measurement_day": str(values[6]),
                    "source_file": str(path.relative_to(ROOT)),
                }
            )
    return rows


def extract_temperature_trace(file_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    record = file_records[0]
    path = find_raw_file(1, record["filename"])
    worksheet = load_workbook(path, data_only=True, read_only=True).worksheets[0]
    rows = []
    for values in worksheet.iter_rows(min_row=2, values_only=True):
        if values[0] is None:
            continue
        rows.append(
            {
                "time_s": float(values[0]),
                "amplitude_reported": float(values[1]),
                "unlabeled_column_c": float(values[2]),
                "temperature_c_reported": float(values[3]),
                "unlabeled_column_e": float(values[4]),
                "source_file": str(path.relative_to(ROOT)),
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def behavior_integrity(rows: list[dict[str, Any]]) -> dict[str, Any]:
    condition_animals: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    group_animals: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        key = (row["measurement_day"], row["beam_width"], row["group_label"])
        condition_animals[key].add(row["animal_id"])
        group_animals[row["group_label"]].add(row["animal_id"])
    group_condition_sets: dict[str, list[set[str]]] = defaultdict(list)
    for (_, _, group), animals in condition_animals.items():
        group_condition_sets[group].append(animals)
    inconsistent_groups = {}
    for group, sets in group_condition_sets.items():
        unique_sets = {tuple(sorted(values)) for values in sets}
        if len(unique_sets) > 1:
            inconsistent_groups[group] = [list(values) for values in sorted(unique_sets)]
    return {
        "row_count": len(rows),
        "condition_count": len(condition_animals),
        "nominal_rows_per_condition": sorted(
            {len(values) for values in condition_animals.values()}
        ),
        "unique_animal_id_count": len({row["animal_id"] for row in rows}),
        "group_animal_ids": {
            group: sorted(values) for group, values in sorted(group_animals.items())
        },
        "groups_with_inconsistent_animal_sets": inconsistent_groups,
        "fully_paired_animal_identity": not inconsistent_groups,
    }


def build_evidence() -> dict[str, Any]:
    for path in (CONTRACT_PATH, SNAPSHOT_PATH, FILES_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    snapshot = load_json(SNAPSHOT_PATH)
    file_records = load_json(FILES_PATH)
    verified_files = verify_downloads(file_records)
    behavior_rows = extract_behavior(file_records)
    temperature_rows = extract_temperature_trace(file_records)
    behavior_csv = DERIVED_ROOT / "animal_level_balance_beam_normalized.csv"
    temperature_csv = DERIVED_ROOT / "bovine_heart_temperature_trace_normalized.csv"
    write_csv(behavior_csv, behavior_rows)
    write_csv(temperature_csv, temperature_rows)
    temperatures = [row["temperature_c_reported"] for row in temperature_rows]
    search_files = sorted((METADATA_ROOT / "search").glob("openalex_*.json"))
    search_results = {str(path.relative_to(ROOT)): len(load_json(path)) for path in search_files}
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "real_CC_BY_cerebellar_engineering_thermal_and_behavior_data_trend_only",
        "contract": contract,
        "repository_metadata": {
            "dataset_id": snapshot["id"],
            "version": snapshot["version"],
            "doi": snapshot["doi"],
            "published_at": snapshot["publish_date"],
            "license": snapshot["licence"]["short_name"],
            "license_url": snapshot["licence"]["url"],
            "is_metadata_only": snapshot["is_metadata_only"],
            "file_count": len(verified_files),
            "total_size_bytes": sum(item["size_bytes"] for item in verified_files),
        },
        "download_verification": {
            "all_repository_hashes_match": len(verified_files) == len(file_records),
            "files": verified_files,
        },
        "temperature_trace": {
            "material": "ex_vivo_bovine_heart",
            "sample_count": len(temperature_rows),
            "time_range_s": [temperature_rows[0]["time_s"], temperature_rows[-1]["time_s"]],
            "reported_temperature_range_c": [min(temperatures), max(temperatures)],
            "maximum_minus_first_reported_temperature_c": max(temperatures) - temperatures[0],
            "unlabeled_columns_preserved_without_interpretation": [
                "unlabeled_column_c",
                "unlabeled_column_e",
            ],
            "normalized_asset": str(temperature_csv.relative_to(ROOT)),
        },
        "behavior_data": {
            **behavior_integrity(behavior_rows),
            "species_reported_in_repository_metadata": None,
            "group_label_mapping_reported": None,
            "normalized_asset": str(behavior_csv.relative_to(ROOT)),
        },
        "protocol_completeness": {
            "dual_frequency_declared": True,
            "imaging_power_w_declared": 20,
            "intervention_power_w_declared": 60,
            "carrier_frequencies_hz": None,
            "local_pressure_kpa": None,
            "duty_cycle": None,
            "pulse_width_ms": None,
            "prf_hz": None,
            "train_duration_ms": None,
            "mechanical_index": None,
            "in_vivo_temperature": None,
            "DN_mask_or_cell_identity": None,
        },
        "control_matrix": {
            "sham": False,
            "auditory_matched": False,
            "somatosensory_matched": False,
            "off_focus": False,
            "direct_DN_recording": False,
        },
        "openalex_search_audit": {
            "query_file_result_counts": search_results,
            "verified_open_direct_DN_ultrasound_dataset_count": 0,
            "scope_note": "OpenAlex discovery is a search layer, not proof that no unpublished or unindexed dataset exists.",
        },
        "evidence_classification": {
            "thermal_engineering_trend": "real_non_DN_non_protocol_matched",
            "animal_behavior": "real_but_group_semantics_and_species_unresolved",
            "direct_DN_mechanism": "absent",
            "direct_vs_sensory_disambiguation": "absent",
            "formal_candidate_safety": "not_eligible",
        },
        "gates": {
            "real_CC_BY_files_downloaded_and_hash_verified": True,
            "animal_level_behavior_rows_available": True,
            "temperature_time_series_available": True,
            "animal_identity_fully_paired": False,
            "candidate_protocol_local_dose_available": False,
            "direct_DN_electrophysiology_available": False,
            "auditory_somatosensory_controls_available": False,
            "formal_local_dose_eligible": False,
            "trend_only_use_allowed": True,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_actions": [
            "Obtain the exact dual carrier frequencies and full pulse/train parameters.",
            "Resolve animal species, group-label meanings and the day-8 12-mm group-10 animal-ID inconsistency.",
            "Obtain local pressure or validated skull-aware field data and protocol-matched in-vivo thermometry.",
            "Add DN-resolved electrophysiology plus sham, auditory, somatosensory and off-focus controls before any neuromodulation interpretation.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (
                CONTRACT_PATH,
                SNAPSHOT_PATH,
                FILES_PATH,
                *[Path(item["local_path"]) if Path(item["local_path"]).is_absolute() else ROOT / item["local_path"] for item in verified_files],
                *search_files,
            )
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_evidence()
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
