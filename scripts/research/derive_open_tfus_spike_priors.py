#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

import h5py
import numpy as np


DATASETS = (
    "dandi-000955-tfus-camkii-s1",
    "dandi-001200-tfus-camkii-pv-s1-pom",
    "dandi-000945-awake-s1-tfus",
    "dandi-001199-s1-pom-tfus",
)
WINDOWS_S = {
    "baseline": (-0.067, 0.0),
    "during": (0.0, 0.067),
    "early_post": (0.067, 0.134),
}
EXTREME_RATE_HZ = 300.0


def decode(value: object) -> str:
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value)


def parse_tfus_identifier(
    identifier: str, dataset_id: str | None = None
) -> dict[str, object] | None:
    tokens = identifier.split("_")
    if dataset_id == "dandi-000945-awake-s1-tfus":
        if len(tokens) < 3 or not all(token.isdigit() for token in tokens[1:3]):
            return None
        return {
            "subject_id": tokens[0],
            "prf_hz": int(tokens[1]),
            "pulse_duration_us": int(tokens[2]),
            "ultrasound_duration_ms": 67,
            "drive_voltage_v": None,
            "identifier_region_label": "S1",
            "anesthesia_state": "anesthetized" if "anes" in tokens[3:] else "awake",
        }
    if len(tokens) < 5 or not all(token.isdigit() for token in tokens[1:5]):
        return None
    return {
        "subject_id": tokens[0],
        "prf_hz": int(tokens[1]),
        "pulse_duration_us": int(tokens[2]),
        "ultrasound_duration_ms": int(tokens[3]),
        "drive_voltage_v": int(tokens[4]),
        "identifier_region_label": tokens[5] if len(tokens) >= 6 else "S1",
        "anesthesia_state": "anesthetized"
        if dataset_id in {"dandi-001200-tfus-camkii-pv-s1-pom", "dandi-001199-s1-pom-tfus"}
        else "awake",
    }


def unit_spike_trains(handle: h5py.File):
    spike_times = handle["units/spike_times"][()]
    stop_indices = handle["units/spike_times_index"][()]
    start_index = 0
    for unit_index, stop_index in enumerate(stop_indices):
        yield unit_index, spike_times[start_index:stop_index]
        start_index = int(stop_index)


def window_rate(spike_times: np.ndarray, onsets: np.ndarray, start: float, stop: float) -> float:
    left = np.searchsorted(spike_times, onsets + start, side="left")
    right = np.searchsorted(spike_times, onsets + stop, side="left")
    return float(np.sum(right - left) / (len(onsets) * (stop - start)))


def session_context(handle: h5py.File, dataset_id: str) -> dict[str, str]:
    notes = decode(handle["general/notes"][()]) if "general/notes" in handle else ""
    match = re.search(r"Virus([^;]+);Recording:([^;]+);\s*stim at:(.+)", notes)
    if match:
        return {
            "viral_context": match.group(1),
            "recording_region": match.group(2),
            "stimulation_target": match.group(3),
        }
    alternate = re.search(
        r"recording:([^;]+);\s*stimulation:(.+)", notes, flags=re.IGNORECASE
    )
    if alternate:
        return {
            "viral_context": "not_applicable",
            "recording_region": alternate.group(1),
            "stimulation_target": alternate.group(2),
        }
    if dataset_id == "dandi-000945-awake-s1-tfus":
        return {
            "viral_context": "not_applicable",
            "recording_region": "S1",
            "stimulation_target": "S1",
        }
    if dataset_id == "dandi-000955-tfus-camkii-s1":
        return {
            "viral_context": "CaMKII_dataset_context_only",
            "recording_region": "S1",
            "stimulation_target": "S1",
        }
    return {"viral_context": "unresolved", "recording_region": "unresolved", "stimulation_target": "unresolved"}


def unit_cell_class(label: str) -> str:
    if label in {"1", "1.0"}:
        return "RSU_putative_excitatory"
    if label in {"2", "2.0"}:
        return "FSU_putative_inhibitory"
    return "unknown"


def derive_file(path: Path, dataset_id: str, dataset_root: Path) -> list[dict[str, object]]:
    with h5py.File(path, "r") as handle:
        identifier = decode(handle["identifier"][()])
        parameters = parse_tfus_identifier(identifier, dataset_id)
        if parameters is None:
            return []
        if "general/subject/subject_id" in handle:
            parameters["subject_id"] = decode(handle["general/subject/subject_id"][()])
        onsets = handle["intervals/trials/start_time"][()]
        labels = (
            [decode(value) for value in handle["units/celltype_label"][()]]
            if "units/celltype_label" in handle
            else []
        )
        context = session_context(handle, dataset_id)
        rows = []
        for unit_index, spike_times in unit_spike_trains(handle):
            label = labels[unit_index] if unit_index < len(labels) else ""
            rates = {
                name: window_rate(spike_times, onsets, start, stop)
                for name, (start, stop) in WINDOWS_S.items()
            }
            during_delta = rates["during"] - rates["baseline"]
            post_delta = rates["early_post"] - rates["baseline"]
            rows.append(
                {
                    "dataset_id": dataset_id,
                    "source_file": str(path.relative_to(dataset_root)),
                    "identifier": identifier,
                    **parameters,
                    **context,
                    "unit_index": unit_index,
                    "unit_region_label": context["recording_region"],
                    "source_celltype_label": label,
                    "unit_cell_class": unit_cell_class(label),
                    "trial_count": len(onsets),
                    "baseline_rate_hz": rates["baseline"],
                    "during_rate_hz": rates["during"],
                    "early_post_rate_hz": rates["early_post"],
                    "during_delta_hz": during_delta,
                    "early_post_delta_hz": post_delta,
                    "during_direction": "enhancement" if during_delta > 0 else "suppression" if during_delta < 0 else "no_change",
                    "extreme_rate_flag": max(rates.values()) > EXTREME_RATE_HZ or abs(during_delta) > EXTREME_RATE_HZ,
                    "formal_eligible": False,
                }
            )
        return rows


def median(values: list[float]) -> float:
    return float(np.median(np.asarray(values, dtype=float)))


def summarize_sessions(unit_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str], list[dict[str, object]]] = {}
    for row in unit_rows:
        grouped.setdefault(
            (
                str(row["dataset_id"]),
                str(row["source_file"]),
                str(row["unit_cell_class"]),
            ),
            [],
        ).append(row)
    summaries = []
    for _, rows in sorted(grouped.items()):
        first = rows[0]
        directions = Counter(str(row["during_direction"]) for row in rows)
        summaries.append(
            {
                key: first[key]
                for key in (
                    "dataset_id",
                    "source_file",
                    "identifier",
                    "subject_id",
                    "prf_hz",
                    "pulse_duration_us",
                    "ultrasound_duration_ms",
                    "drive_voltage_v",
                    "viral_context",
                    "recording_region",
                    "stimulation_target",
                    "anesthesia_state",
                    "unit_cell_class",
                    "trial_count",
                )
            }
            | {
                "unit_count": len(rows),
                "median_baseline_rate_hz": median([float(row["baseline_rate_hz"]) for row in rows]),
                "median_during_rate_hz": median([float(row["during_rate_hz"]) for row in rows]),
                "median_early_post_rate_hz": median([float(row["early_post_rate_hz"]) for row in rows]),
                "median_during_delta_hz": median([float(row["during_delta_hz"]) for row in rows]),
                "median_early_post_delta_hz": median([float(row["early_post_delta_hz"]) for row in rows]),
                "enhancement_unit_count": directions["enhancement"],
                "suppression_unit_count": directions["suppression"],
                "no_change_unit_count": directions["no_change"],
                "extreme_rate_unit_count": sum(bool(row["extreme_rate_flag"]) for row in rows),
                "qc_pass_for_descriptive_prior": not any(
                    bool(row["extreme_rate_flag"]) for row in rows
                ),
                "formal_eligible": False,
            }
        )
    return summaries


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise RuntimeError(f"No rows available for {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, default=Path("research/open_data_v3/raw"))
    parser.add_argument("--output-root", type=Path, default=Path("research/open_data_v3/derived"))
    args = parser.parse_args()
    raw_root = args.raw_root.resolve()
    output_root = args.output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    unit_rows = []
    for dataset_id in DATASETS:
        dataset_root = raw_root / dataset_id
        for path in sorted(dataset_root.rglob("*.nwb")):
            unit_rows.extend(derive_file(path, dataset_id, dataset_root))
    session_rows = summarize_sessions(unit_rows)

    write_csv(output_root / "open_tfus_unit_response_priors.csv", unit_rows)
    write_csv(output_root / "open_tfus_session_response_priors.csv", session_rows)
    summary = {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "windows_seconds_relative_to_trial_start": WINDOWS_S,
        "extreme_rate_threshold_hz": EXTREME_RATE_HZ,
        "datasets": list(DATASETS),
        "unit_rows": len(unit_rows),
        "session_rows": len(session_rows),
        "subjects": sorted({str(row["subject_id"]) for row in unit_rows}),
        "extreme_rate_unit_count": sum(bool(row["extreme_rate_flag"]) for row in unit_rows),
        "qc_failed_session_count": sum(
            not bool(row["qc_pass_for_descriptive_prior"]) for row in session_rows
        ),
        "formal_parameter_transfer": False,
        "limitations": [
            "S1 and POm are not dentate nucleus",
            "no DN_E, DN_I_local, or DN_I_NO labels",
            "viral context is session-level and is not a per-unit subtype assignment",
            "no matched DN sensory/off-focus control matrix",
            "descriptive windows are not animal-level inferential statistics",
        ],
    }
    (output_root / "open_tfus_response_prior_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
