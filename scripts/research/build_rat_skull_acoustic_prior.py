#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v8_rat_skull_acoustics"
RAW_PDF = PACK_ROOT / "raw/PMC12721916.pdf"
TEXT_PATH = PACK_ROOT / "metadata/PMC12721916_text.txt"
SEARCH_PATH = PACK_ROOT / "metadata/europepmc_search.json"
OUTPUT_ROOT = PACK_ROOT / "derived"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_prior() -> dict[str, Any]:
    for path in (RAW_PDF, TEXT_PATH, SEARCH_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    text = TEXT_PATH.read_text(encoding="utf-8")
    required = (
        "Skull 1 0.65 mm 57.11",
        "Skull 2 0.98 mm 75.09",
        "1 MHz 1.02 55.67",
        "1.5 MHz 0.79 68.49",
        "2.25 MHz 1.77 74.14",
        "Available upon request.",
    )
    if not all(token in text for token in required):
        raise ValueError("required acoustic table values not found")
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "dataset_id": "pmc12721916-rat-skull-acoustic-aggregate-v1",
        "source_doi": "10.34133/adi.0122",
        "source_pmid": "41438632",
        "source_pmcid": "PMC12721916",
        "source_status": "NIH_public_access_author_manuscript",
        "reuse_status": "local_research_analysis_only_license_not_asserted",
        "evidence_status": "real_ex_vivo_rat_skull_hydrophone_aggregate_raw_scans_upon_request",
        "data_availability": {
            "public_author_manuscript_pdf": True,
            "public_raw_pressure_scans": False,
            "statement": "Available upon request.",
            "scan_count_reported": 30,
        },
        "experiment": {
            "skull_count": 2,
            "state": "ex_vivo_rat_skullcaps_in_water",
            "frequency_hz": [1000000.0, 1500000.0, 2250000.0],
            "focus_offsets_from_skull_m": [0.003, 0.005, 0.007],
            "hydrophone": "ONDA HNR-0500 needle hydrophone",
            "hydrophone_frequency_range_hz": [250000.0, 10000000.0],
            "measurement": "3D-stage raster scans of lateral and axial acoustic pressure fields",
            "single_measurement_per_condition": True,
            "typical_measurement_uncertainty_fraction": 0.10,
            "thermal_effects_evaluated": False,
        },
        "skull_aggregate": [
            {
                "skull_id": "Skull_1",
                "thickness_mm": 0.65,
                "lateral_transmission_loss_percent_mean": 57.11,
                "lateral_transmission_loss_percent_sd": 4.58,
                "lateral_pressure_ratio_percent_mean": 60.50,
                "axial_pressure_ratio_percent_mean": 59.18,
                "fwhm_x_increase_percent_mean": 12.63,
                "fwhm_y_increase_percent_mean": 4.69,
                "focal_shift_mm_mean": 0.0,
                "focal_shift_mm_sd": 1.6,
            },
            {
                "skull_id": "Skull_2",
                "thickness_mm": 0.98,
                "lateral_transmission_loss_percent_mean": 75.09,
                "lateral_transmission_loss_percent_sd": 12.03,
                "lateral_pressure_ratio_percent_mean": 44.11,
                "axial_pressure_ratio_percent_mean": 43.50,
                "fwhm_x_increase_percent_mean": 22.34,
                "fwhm_y_increase_percent_mean": 6.25,
                "focal_shift_mm_mean": 0.0,
                "focal_shift_mm_sd": 2.08,
            },
        ],
        "frequency_aggregate": [
            {
                "frequency_hz": 1000000.0,
                "f_number": 1.02,
                "lateral_transmission_loss_percent_mean": 55.67,
                "lateral_pressure_ratio_percent_mean": 62.88,
                "axial_pressure_ratio_percent_mean": 61.67,
                "fwhm_x_increase_percent_mean": 4.64,
                "fwhm_y_increase_percent_mean": 2.58,
                "focal_shift_mm_mean": 0.20,
            },
            {
                "frequency_hz": 1500000.0,
                "f_number": 0.79,
                "lateral_transmission_loss_percent_mean": 68.49,
                "lateral_pressure_ratio_percent_mean": 51.30,
                "axial_pressure_ratio_percent_mean": 50.96,
                "fwhm_x_increase_percent_mean": 10.73,
                "fwhm_y_increase_percent_mean": 6.08,
                "focal_shift_mm_mean": -0.60,
            },
            {
                "frequency_hz": 2250000.0,
                "f_number": 1.77,
                "lateral_transmission_loss_percent_mean": 74.14,
                "lateral_pressure_ratio_percent_mean": 42.75,
                "axial_pressure_ratio_percent_mean": 41.40,
                "fwhm_x_increase_percent_mean": 37.07,
                "fwhm_y_increase_percent_mean": 7.76,
                "focal_shift_mm_mean": 0.40,
            },
        ],
        "constraints": [
            "Rat skull transmission cannot be represented by a fixed free-field pressure scaling.",
            "Skull thickness and morphology require subject-specific uncertainty or calibration.",
            "Frequency-dependent attenuation and beam broadening must be represented in acoustic sensitivity analyses.",
            "A focal-position uncertainty envelope of at least the observed millimeter-scale shift is required for research simulations.",
        ],
        "allowed_uses": [
            "Priors for rat-skull attenuation, broadening and focal-shift uncertainty.",
            "Reject acoustic models that ignore skull-dependent pressure loss.",
            "Design hydrophone and grid-convergence acceptance criteria.",
        ],
        "forbidden_uses": [
            "Declare a registered DN-selective 3D acoustic field.",
            "Infer PC P95 to DN P50 selectivity from aggregate skull transmission.",
            "Extrapolate the 1-2.25 MHz table quantitatively to 350 or 500 kHz without a validated model.",
            "Pass thermal or mechanical-index safety gates.",
            "Promote a formal DN-TUS candidate.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (RAW_PDF, TEXT_PATH, SEARCH_PATH)
        },
    }


def main() -> int:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    payload = build_prior()
    output = OUTPUT_ROOT / "rat_skull_acoustic_prior.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "status": payload["evidence_status"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
