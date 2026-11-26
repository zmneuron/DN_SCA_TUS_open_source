#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

import h5py
import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from derive_open_tfus_spike_priors import (  # noqa: E402
    DATASETS,
    EXTREME_RATE_HZ,
    WINDOWS_S,
    decode,
    parse_tfus_identifier,
    session_context,
    unit_cell_class,
    unit_spike_trains,
    window_rate,
)


PSTH_START_S = -0.2
PSTH_STOP_S = 0.4
PSTH_BIN_S = 0.01
BOOTSTRAP_SAMPLES = 2000
BOOTSTRAP_SEED = 260728


def percentile_ci(values: np.ndarray) -> tuple[float, float]:
    low, high = np.percentile(values, [2.5, 97.5])
    return float(low), float(high)


def subject_bootstrap(
    rows: list[dict[str, object]], metric: str, rng: np.random.Generator
) -> dict[str, object]:
    by_subject: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_subject[str(row["subject_id"])].append(float(row[metric]))
    subject_values = np.asarray(
        [np.median(values) for values in by_subject.values()], dtype=float
    )
    estimate = float(np.median(subject_values))
    if len(subject_values) < 2:
        return {
            "estimate": estimate,
            "ci95_low": None,
            "ci95_high": None,
            "subject_count": len(subject_values),
            "inferential_eligible": False,
        }
    sampled = rng.choice(
        subject_values,
        size=(BOOTSTRAP_SAMPLES, len(subject_values)),
        replace=True,
    )
    low, high = percentile_ci(np.median(sampled, axis=1))
    return {
        "estimate": estimate,
        "ci95_low": low,
        "ci95_high": high,
        "subject_count": len(subject_values),
        "inferential_eligible": True,
    }


def classify_response(during: dict[str, object], post: dict[str, object]) -> str:
    during_low = during["ci95_low"]
    during_high = during["ci95_high"]
    post_low = post["ci95_low"]
    post_high = post["ci95_high"]
    if None not in (during_low, during_high, post_low, post_high):
        if during_low > 0 and post_high < 0:
            return "biphasic_supported"
        if during_low > 0:
            return "enhancement_supported"
        if during_high < 0:
            return "suppression_supported"
        return "uncertain"
    if during["estimate"] > 0 and post["estimate"] < 0:
        return "biphasic_descriptive_only"
    if during["estimate"] > 0:
        return "enhancement_descriptive_only"
    if during["estimate"] < 0:
        return "suppression_descriptive_only"
    return "no_change_descriptive_only"


def read_session_rows(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            row["qc_pass_for_descriptive_prior"] = (
                row["qc_pass_for_descriptive_prior"] == "True"
            )
            for key in (
                "prf_hz",
                "pulse_duration_us",
                "ultrasound_duration_ms",
                "drive_voltage_v",
                "trial_count",
                "unit_count",
                "extreme_rate_unit_count",
            ):
                row[key] = int(row[key]) if row[key] else None
            for key in (
                "median_baseline_rate_hz",
                "median_during_rate_hz",
                "median_early_post_rate_hz",
                "median_during_delta_hz",
                "median_early_post_delta_hz",
            ):
                row[key] = float(row[key])
            rows.append(row)
    return rows


def build_response_surface(session_rows: list[dict[str, object]]) -> dict[str, object]:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    valid = [row for row in session_rows if row["qc_pass_for_descriptive_prior"]]
    group_specs = (
        (
            "context_specific",
            (
                "dataset_id",
                "prf_hz",
                "pulse_duration_us",
                "ultrasound_duration_ms",
                "drive_voltage_v",
                "recording_region",
                "stimulation_target",
                "viral_context",
                "anesthesia_state",
                "unit_cell_class",
            ),
        ),
        (
            "cross_viral_context_sensitivity",
            (
                "dataset_id",
                "prf_hz",
                "pulse_duration_us",
                "ultrasound_duration_ms",
                "drive_voltage_v",
                "recording_region",
                "stimulation_target",
                "anesthesia_state",
                "unit_cell_class",
            ),
        ),
    )
    groups = []
    for pooling_level, keys in group_specs:
        grouped: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
        for row in valid:
            grouped[tuple(row[key] for key in keys)].append(row)
        for key_values, rows in sorted(grouped.items(), key=lambda item: str(item[0])):
            identity = dict(zip(keys, key_values))
            during = subject_bootstrap(rows, "median_during_delta_hz", rng)
            post = subject_bootstrap(rows, "median_early_post_delta_hz", rng)
            groups.append(
                {
                    "pooling_level": pooling_level,
                    **identity,
                    "viral_contexts": sorted({str(row["viral_context"]) for row in rows}),
                    "session_count": len(rows),
                    "during_delta_hz": during,
                    "early_post_delta_hz": post,
                    "response_class": classify_response(during, post),
                    "formal_parameter_transfer": False,
                }
            )
    return {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "statistical_unit": "animal after within-animal session median",
        "bootstrap_samples": BOOTSTRAP_SAMPLES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "qc_exclusion": f"session excluded if any unit exceeds {EXTREME_RATE_HZ:g} Hz",
        "groups": groups,
        "formal_parameter_transfer": False,
        "limitations": [
            "S1 and POm are not dentate nucleus",
            "context-specific groups usually contain one animal",
            "cross-viral-context groups are sensitivity analyses and are biologically confounded",
            "confidence intervals with two animals are descriptive and unstable",
        ],
    }


def session_psth(path: Path, dataset_id: str, dataset_root: Path) -> list[dict[str, object]]:
    edges = np.arange(PSTH_START_S, PSTH_STOP_S + PSTH_BIN_S / 2, PSTH_BIN_S)
    centers = (edges[:-1] + edges[1:]) / 2
    with h5py.File(path, "r") as handle:
        identifier = decode(handle["identifier"][()])
        parameters = parse_tfus_identifier(identifier, dataset_id)
        if parameters is None:
            return []
        if "general/subject/subject_id" in handle:
            parameters["subject_id"] = decode(handle["general/subject/subject_id"][()])
        context = session_context(handle, dataset_id)
        onsets = handle["intervals/trials/start_time"][()]
        labels = (
            [decode(value) for value in handle["units/celltype_label"][()]]
            if "units/celltype_label" in handle
            else []
        )
        unit_deltas: dict[str, list[np.ndarray]] = defaultdict(list)
        for unit_index, spikes in unit_spike_trains(handle):
            window_rates = [
                window_rate(spikes, onsets, start, stop)
                for start, stop in WINDOWS_S.values()
            ]
            if max(window_rates) > EXTREME_RATE_HZ:
                continue
            rates = np.empty(len(centers), dtype=float)
            for index, (start, stop) in enumerate(zip(edges[:-1], edges[1:])):
                rates[index] = window_rate(spikes, onsets, float(start), float(stop))
            baseline = float(np.mean(rates[centers < 0]))
            label = labels[unit_index] if unit_index < len(labels) else ""
            unit_deltas[unit_cell_class(label)].append(rates - baseline)
        if not unit_deltas:
            return []
        rows = []
        for cell_class, class_deltas in sorted(unit_deltas.items()):
            session_delta = np.median(np.vstack(class_deltas), axis=0)
            rows.extend(
                {
                    "dataset_id": dataset_id,
                    "source_file": str(path.relative_to(dataset_root)),
                    "identifier": identifier,
                    **parameters,
                    **context,
                    "unit_cell_class": cell_class,
                    "bin_center_s": float(center),
                    "session_median_delta_hz": float(delta),
                    "included_unit_count": len(class_deltas),
                }
                for center, delta in zip(centers, session_delta)
            )
        return rows


def aggregate_psth(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    rng = np.random.default_rng(BOOTSTRAP_SEED + 1)
    keys = (
        "dataset_id",
        "prf_hz",
        "pulse_duration_us",
        "ultrasound_duration_ms",
        "drive_voltage_v",
        "recording_region",
        "stimulation_target",
        "viral_context",
        "anesthesia_state",
        "unit_cell_class",
        "bin_center_s",
    )
    grouped: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[tuple(row[key] for key in keys)].append(row)
    output = []
    for key_values, group in sorted(grouped.items(), key=lambda item: str(item[0])):
        estimate = subject_bootstrap(group, "session_median_delta_hz", rng)
        output.append(
            {
                **dict(zip(keys, key_values)),
                "session_count": len(group),
                "animal_count": estimate["subject_count"],
                "median_delta_hz": estimate["estimate"],
                "bootstrap_ci95_low": estimate["ci95_low"],
                "bootstrap_ci95_high": estimate["ci95_high"],
                "inferential_eligible": estimate["inferential_eligible"],
                "formal_eligible": False,
            }
        )
    return output


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise RuntimeError(f"No rows generated for {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def label_audit(sample_root: Path) -> dict[str, object]:
    values: Counter[str] = Counter()
    declared_descriptions: Counter[str] = Counter()
    files = 0
    for path in sorted(sample_root.rglob("*.nwb")):
        files += 1
        with h5py.File(path, "r") as handle:
            if "units/celltype_label" not in handle:
                continue
            dataset = handle["units/celltype_label"]
            values.update(decode(value) for value in dataset[()])
            declared_descriptions[str(dataset.attrs.get("description", ""))] += 1
    return {
        "sample_file_count": files,
        "observed_label_counts": dict(sorted(values.items())),
        "declared_descriptions": dict(sorted(declared_descriptions.items())),
        "resolved_rsu_fsu_units": sum(values[label] for label in ("1", "1.0", "2", "2.0")),
    }


def artifact_report(
    unit_rows_path: Path,
    session_rows: list[dict[str, object]],
    sample_audit: dict[str, object],
) -> str:
    with unit_rows_path.open(encoding="utf-8", newline="") as handle:
        unit_rows = list(csv.DictReader(handle))
    extreme = [row for row in unit_rows if row["extreme_rate_flag"] == "True"]
    extreme_sessions = sorted({row["identifier"] for row in extreme})
    failed_sessions = [row for row in session_rows if not row["qc_pass_for_descriptive_prior"]]
    return "\n".join(
        [
            "# Open tFUS artifact and label audit",
            "",
            "Date: 2026-07-28",
            "",
            "## Automated spike-rate QC",
            "",
            f"- Extreme-rate threshold: {EXTREME_RATE_HZ:g} Hz in baseline/during/early-post windows.",
            f"- Flagged units: {len(extreme)}.",
            f"- Failed sessions: {len(failed_sessions)}.",
            f"- Affected identifiers: {', '.join(f'`{value}`' for value in extreme_sessions) or 'none'}.",
            "- Flagged sessions remain in raw outputs but are excluded from response-surface fitting.",
            "",
            "## Label resolution",
            "",
            "- DANDI 000173 remains unresolved: all 118 local NWB identifiers contain `sham`, despite the repository description mentioning true and sham conditions.",
            "- DANDI 000955 contains no per-unit optotag or CaMKII/PV label in its downloaded NWB unit tables.",
            "- DANDI 001200 uses `celltype_label` for S1/POm recording-region labels; viral identity is session-level metadata.",
            "- DANDI 000945 contains declared waveform-based labels with observed values 1.0=RSU and 2.0=FSU; these remain putative cortical classes and are not mapped to DN subtypes.",
            "- DANDI 001199 contains predominantly 0.0/S1/POm values; 0.0 is unknown and S1/POm are region labels.",
            f"- DANDI 000946 audit sample: {sample_audit['sample_file_count']} files; observed labels {sample_audit['observed_label_counts']}.",
            "- Although the DANDI 000946 column description declares label 1=RSU and 2=FSU, sampled value `0.0` is treated as unknown and is never coerced to either class.",
            "",
            "## Metadata discrepancies",
            "",
            "- DANDI 000955 description lists a 400-us pulse-duration condition, while downloaded identifiers contain 600 us instead.",
            "- The S1-POm publication points to DANDI 000946, whereas the smaller DANDI 001199 asset is treated as a separate spike-focused derivative until provenance equivalence is demonstrated.",
            "",
            "## Evidence boundary",
            "",
            "- No label resolution in this audit creates DN_E, DN_I_local, or DN_I_NO evidence.",
            "- All generated response surfaces remain hypothesis-only with `formal_parameter_transfer=false`.",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, default=Path("research/open_data_v3/raw"))
    parser.add_argument("--derived-root", type=Path, default=Path("research/open_data_v3/derived"))
    parser.add_argument("--audit-root", type=Path, default=Path("research/open_data_v3/audits"))
    args = parser.parse_args()
    raw_root = args.raw_root.resolve()
    derived_root = args.derived_root.resolve()
    audit_root = args.audit_root.resolve()
    derived_root.mkdir(parents=True, exist_ok=True)
    audit_root.mkdir(parents=True, exist_ok=True)

    session_path = derived_root / "open_tfus_session_response_priors.csv"
    unit_path = derived_root / "open_tfus_unit_response_priors.csv"
    session_rows = read_session_rows(session_path)
    surface = build_response_surface(session_rows)
    (derived_root / "open_tfus_parameter_response_surface.json").write_text(
        json.dumps(surface, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    psth_sessions = []
    for dataset_id in DATASETS:
        dataset_root = raw_root / dataset_id
        for path in sorted(dataset_root.rglob("*.nwb")):
            psth_sessions.extend(session_psth(path, dataset_id, dataset_root))
    psth_rows = aggregate_psth(psth_sessions)
    write_csv(derived_root / "open_tfus_psth_and_bootstrap.csv", psth_rows)

    sample_audit = label_audit(raw_root / "dandi-000946-small-waveform-audit")
    (audit_root / "open_tfus_artifact_audit.md").write_text(
        artifact_report(unit_path, session_rows, sample_audit), encoding="utf-8"
    )
    summary = {
        "status": "completed",
        "response_surface_groups": len(surface["groups"]),
        "psth_rows": len(psth_rows),
        "psth_session_rows": len(psth_sessions),
        "label_audit": sample_audit,
        "formal_parameter_transfer": False,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
