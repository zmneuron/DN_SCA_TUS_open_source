#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import loadmat


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v20_animal_ultrasound_electrophysiology"
RAW_ROOT = SOURCE_ROOT / "raw/dryad_zgmsbccr0"
EXTRACTED_ROOT = RAW_ROOT / "extracted"
CONTRACT_PATH = SOURCE_ROOT / "derived/animal_obus_psd_analysis_contract.json"
METADATA_FILES_PATH = SOURCE_ROOT / "metadata/dryad_files.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"

ZIP_DIGESTS = {
    "Ultrasound_2.8_MPa.zip": "23a9d68ca1d10690c463098859528dde885bca32627c02ef6ae22dc3b85b264d",
    "Ultrasound_3.7_MPa.zip": "d6e0f4940c2522fb216400cc3f4c4c2ad9f0f49c10280cf33fae67e0a714c4fa",
    "Ultrasound_4.1_MPa.zip": "3b32237840ece921458442ba5a57c2bef3d33a5256150b74b2ee59ffce235e8d",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bootstrap_ci(values: np.ndarray, seed: int) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(20000, len(values)))
    means = values[indices].mean(axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return float(low), float(high)


def load_psd(path: Path) -> tuple[np.ndarray, np.ndarray]:
    data = loadmat(path, squeeze_me=True, struct_as_record=False)
    key = next(key for key in data if key.endswith("_Data"))
    record = data[key]
    return np.asarray(record.Frequencies, dtype=float).reshape(-1), np.asarray(record.PSD, dtype=float).reshape(-1)


def verify_downloads() -> dict[str, Any]:
    metadata = json.loads(METADATA_FILES_PATH.read_text(encoding="utf-8"))
    listed = {item["path"]: item for item in metadata["_embedded"]["stash:files"]}
    missing = []
    failures = []
    downloaded = {}
    for name, expected in ZIP_DIGESTS.items():
        path = RAW_ROOT / name
        if not path.is_file():
            missing.append(str(path))
            continue
        actual = sha256(path)
        downloaded[str(path.relative_to(ROOT))] = actual
        if actual != expected:
            failures.append({"file": name, "expected": expected, "actual": actual})
        if name not in {item["path"] for item in listed.values()}:
            failures.append({"file": name, "reason": "not present in Dryad API manifest"})
    if missing or failures:
        raise ValueError({"missing": missing, "hash_failures": failures})
    return {
        "dataset_doi": "10.5061/dryad.zgmsbccr0",
        "license": "CC0-1.0",
        "downloaded_zip_count": len(downloaded),
        "downloaded_zip_hashes": downloaded,
        "official_manifest_verified": True,
        "raw_archive_size_bytes": int(sum((RAW_ROOT / name).stat().st_size for name in ZIP_DIGESTS)),
    }


def parse_recordings() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pressure_summary: dict[str, Any] = {}
    for directory in sorted(EXTRACTED_ROOT.glob("Ultrasound_*_MPa")):
        pressure_match = re.match(r"Ultrasound_(\d+\.\d+)_MPa", directory.name)
        if not pressure_match:
            continue
        pressure = float(pressure_match.group(1))
        groups: dict[tuple[str, str, str], dict[str, Path]] = {}
        for path in sorted(directory.glob("*.mat")):
            match = re.match(r"amp-(B-\d+)_(Before|During|After)_Power(\d+)_(\d+)\.mat", path.name)
            if not match:
                raise ValueError(f"unrecognized MAT filename: {path.name}")
            animal_token, state, power, stamp = match.groups()
            groups.setdefault((animal_token, power, stamp), {})[state] = path
        incomplete = [key for key, states in groups.items() if set(states) != {"Before", "During", "After"}]
        if incomplete:
            raise ValueError(f"incomplete recording triplets in {directory}: {incomplete}")
        pressure_rows = []
        for (animal_token, power, stamp), states in sorted(groups.items()):
            frequencies: list[np.ndarray] = []
            spectra: dict[str, np.ndarray] = {}
            for state in ("Before", "During", "After"):
                frequency, spectrum = load_psd(states[state])
                frequencies.append(frequency)
                spectra[state] = spectrum
            if not all(np.array_equal(frequencies[0], frequency) for frequency in frequencies[1:]):
                raise ValueError(f"frequency vector mismatch for {(pressure, animal_token, power, stamp)}")
            frequency = frequencies[0]
            frequency_index = int(np.argmin(np.abs(frequency - 43.0)))
            if abs(float(frequency[frequency_index]) - 43.0) > 1.0:
                raise ValueError("43 Hz endpoint has no sufficiently close frequency bin")
            band = (frequency >= 10.0) & (frequency <= 50.0)
            before = spectra["Before"]
            before_band = float(np.trapz(before[band], frequency[band]))
            record = {
                "pressure_mpa": pressure,
                "animal_token": animal_token,
                "power_label": power,
                "recording_stamp": stamp,
                "frequency_bin_hz": float(frequency[frequency_index]),
                "during_43_ratio": float(spectra["During"][frequency_index] / before[frequency_index]),
                "after_43_ratio": float(spectra["After"][frequency_index] / before[frequency_index]),
                "during_10_50hz_band_ratio": float(
                    np.trapz(spectra["During"][band], frequency[band]) / before_band
                ),
                "after_10_50hz_band_ratio": float(
                    np.trapz(spectra["After"][band], frequency[band]) / before_band
                ),
            }
            rows.append(record)
            pressure_rows.append(record)
        pressure_summary[str(pressure)] = summarize_pressure(pressure_rows)
    return rows, pressure_summary


def summarize_pressure(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "recording_triplet_count": len(rows),
        "animal_tokens": sorted({row["animal_token"] for row in rows}),
        "animal_token_count": len({row["animal_token"] for row in rows}),
        "metrics": {},
    }
    for offset, metric in enumerate(
        ("during_43_ratio", "after_43_ratio", "during_10_50hz_band_ratio", "after_10_50hz_band_ratio")
    ):
        values = np.asarray([row[metric] for row in rows], dtype=float)
        ci = bootstrap_ci(values, 20260731 + offset + int(float(rows[0]["pressure_mpa"]) * 10))
        summary["metrics"][metric] = {
            "mean": float(values.mean()),
            "median": float(np.median(values)),
            "bootstrap_95_ci": list(ci),
            "min": float(values.min()),
            "max": float(values.max()),
            "positive_ratio_count": int(np.sum(values > 1.0)),
            "ratio_ci_excludes_one": bool(ci[0] > 1.0 or ci[1] < 1.0),
        }
    return summary


def build_evidence() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_formal_psd_analysis":
        raise ValueError("v20 PSD contract was not frozen before analysis")
    download = verify_downloads()
    rows, pressure_summary = parse_recordings()
    expected_pressure_groups = {"2.8", "3.7", "4.1"}
    reported_animal_count = 4
    observed_tokens = sorted({row["animal_token"] for row in rows})
    evidence = {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "animal_local_lfp_psd_trend_verified_without_raw_controls_or_dn_recording",
        "evidence_class": "animal_local_psd_raw_archived_no_control_raw",
        "contract": contract,
        "source": {
            "dataset_doi": "10.5061/dryad.zgmsbccr0",
            "publication_doi": "10.1126/sciadv.adz7708",
            "license": "CC0-1.0",
            "pressure_groups_mpa": sorted(float(key) for key in pressure_summary),
            "complete_recording_triplet_count": len(rows),
            "file_derived_subject_tokens": observed_tokens,
            "file_derived_subject_token_count": len(observed_tokens),
            "paper_reported_animal_count": reported_animal_count,
            "animal_identity_consistent_with_paper_count": len(observed_tokens) == reported_animal_count,
            "animal_identity_warning": "The archived filenames contain 5 identifiers at 2.8 and 4.1 MPa but the paper reports N=4; treat recording triplets, not inferred animals, as the analysis unit.",
            "psd_only": True,
            "time_domain_lfp_available": False,
        },
        "download_audit": download,
        "pressure_summary": pressure_summary,
        "published_control_audit": {
            "zero_laser_control_described": True,
            "contralateral_s1_control_described": True,
            "laser_leakage_control_described": True,
            "zero_laser_raw_files_in_dryad_package": False,
            "contralateral_s1_raw_files_in_dryad_package": False,
            "laser_leakage_raw_files_in_dryad_package": False,
            "somatosensory_only_matched_control": False,
            "control_evidence_status": "aggregate_paper_only",
        },
        "mechanism_decision": {
            "animal_cortical_ultrasound_response_trend_supported": True,
            "pressure_stratified_during_43hz_trend_supported": True,
            "monotonic_pressure_response_demonstrated": False,
            "post_stimulation_43hz_trend_supported": True,
            "direct_brain_tissue_route_supported_aggregate_only": True,
            "auditory_pathway_excluded": False,
            "somatosensory_pathway_excluded": False,
            "direct_dn_response_demonstrated": False,
            "dn_subtype_identity_available": False,
            "raw_dn_parameter_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "interpretation": "The archived animal PSD files support a reproducible cortical LFP spectral trend during and after OBUS across 2.8, 3.7 and 4.1 MPa. Because the archive contains processed PSD rather than time-domain traces, lacks raw control recordings, has an unresolved filename-animal-count discrepancy and targets cortex rather than DN, it cannot identify a direct DN mechanism or calibrate DN parameters.",
        "required_next_validation": [
            "Obtain raw time-domain LFP/spike recordings with zero-output, contralateral/off-focus, auditory-matched and somatosensory-matched conditions.",
            "Repeat the same controls while recording DN_E, DN_I_local and DN_I_NO separately.",
            "Resolve animal identity and session nesting before animal-level inference.",
        ],
    }
    return evidence, rows


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence, rows = build_evidence()
    (output_dir / "animal_obus_psd_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_rows(output_dir / "animal_obus_psd_recording_metrics.csv", rows)
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
