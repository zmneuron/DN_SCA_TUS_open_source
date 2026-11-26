#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v35_rat_skull_sonogenetic_acoustics"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
API_ROOT = METADATA_ROOT / "api"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "rat_skull_sonogenetic_acoustic_contract.json"
FULLTEXT_XML = RAW_ROOT / "PMC12712913_fulltext.xml"
FULLTEXT_PDF = RAW_ROOT / "v16p2447.pdf"
SUPPLEMENT_PDF = RAW_ROOT / "v16p2447s1.pdf"
FIGURE_1 = RAW_ROOT / "thnov16p2447g001.jpg"
FULLTEXT_TEXT = METADATA_ROOT / "PMC12712913_fulltext.txt"
SUPPLEMENT_TEXT = METADATA_ROOT / "v16p2447s1_text.txt"
OA_MANIFEST = METADATA_ROOT / "pmc_oa_manifest.xml"
DEFAULT_OUTPUT = DERIVED_ROOT / "rat_skull_sonogenetic_acoustic_evidence.json"

SEARCH_FILES = (
    "crossref_doi.json",
    "openalex_doi.json",
    "github_exact_doi.json",
    "github_exact_title.json",
    "zenodo_exact_doi.json",
    "zenodo_exact_title.json",
    "osf_exact_title.json",
    "datacite_exact_relation.json",
    "dandi_exact_title.json",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def result_count(record: dict[str, Any]) -> int | None:
    payload = record.get("payload") or {}
    if isinstance(payload.get("total_count"), int):
        return payload["total_count"]
    if isinstance(payload.get("count"), int):
        return payload["count"]
    if isinstance(payload.get("data"), list):
        return len(payload["data"])
    hits = payload.get("hits")
    if isinstance(hits, dict):
        total = hits.get("total")
        return total if isinstance(total, int) else len(hits.get("hits", []))
    return None


def article_metadata() -> dict[str, Any]:
    root = ET.parse(FULLTEXT_XML).getroot()
    ids = {node.attrib.get("pub-id-type"): node.text for node in root.findall(".//article-id")}
    license_text = " ".join("".join(node.itertext()) for node in root.findall(".//license-p"))
    return {
        "doi": ids.get("doi"),
        "pmid": ids.get("pmid"),
        "pmcid": ids.get("pmcid"),
        "license": "CC BY 4.0" if "creativecommons.org/licenses/by/4.0" in license_text else "unresolved",
    }


def build_evidence() -> dict[str, Any]:
    required = [
        CONTRACT_PATH,
        FULLTEXT_XML,
        FULLTEXT_PDF,
        SUPPLEMENT_PDF,
        FIGURE_1,
        FULLTEXT_TEXT,
        SUPPLEMENT_TEXT,
        OA_MANIFEST,
        *(API_ROOT / name for name in SEARCH_FILES),
    ]
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing v35 sources: {missing}")
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_model_integration":
        raise ValueError("v35 contract must be frozen before model integration")
    fulltext = FULLTEXT_TEXT.read_text(encoding="utf-8")
    supplement = SUPPLEMENT_TEXT.read_text(encoding="utf-8")
    required_fulltext = (
        "Forty male Sprague-Dawley rats",
        "calibrated hydrophone (HGL0800; ONDA, USA)",
        "fresh rat skulls",
        "0.2 mm step sizes",
        "fundamental frequency (FF) of 1.0 MHz",
        "maximum mechanical index (MI) of 0.35",
        "available upon request from the corresponding author",
    )
    required_supplement = (
        "0.15 100 0.00096 0.046",
        "0.25 250 0.00240 0.114",
        "0.35 400 0.00384 0.182",
        "0.15 100 0.1",
        "0.25 250 0.1",
        "0.35 400 0.2",
        "TTL-on & Transducer-off",
        "post-mortem control",
    )
    if not all(token in fulltext for token in required_fulltext):
        raise ValueError("required v35 full-text facts missing")
    if not all(token in supplement for token in required_supplement):
        raise ValueError("required v35 supplementary facts missing")
    searches = []
    for name in SEARCH_FILES:
        record = load_json(API_ROOT / name)
        searches.append(
            {
                "source_file": name,
                "status": record.get("status"),
                "http_status": record.get("http_status"),
                "result_count": result_count(record),
                "response_sha256": record.get("response_sha256"),
                "verified_raw_repository": False,
            }
        )
    exact_repository_rows = [row for row in searches if row["source_file"] not in {"crossref_doi.json", "openalex_doi.json"}]
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "open_rat_skull_calibration_and_safety_trends_without_raw_field_or_native_DN_mechanism",
        "contract": contract,
        "article": {
            **article_metadata(),
            "title": "Channel-specific differential effects of bacterial mechanosensitive channels for ultrasound neuromodulation in precision sonogenetics",
            "animal_count": 40,
            "species": "male Sprague-Dawley rat",
            "target": "hippocampus",
            "recording": "LFP",
            "engineered_channels": ["MscL-G22S", "MscL-G22N", "MscS"],
            "DN_recording": False,
            "native_DN_cell_response": False,
        },
        "acoustic_calibration": {
            "fresh_rat_skull_calibration_declared": True,
            "hydrophone": "ONDA HGL0800",
            "frequency_hz": 1000000,
            "open_field_step_mm": 0.2,
            "pressure_MPa": [0.15, 0.25, 0.35],
            "Ispta_mW_cm2": [100, 250, 400],
            "duty_cycle_fraction": 0.5,
            "pulse_repetition_frequency_hz": 1000,
            "tone_burst_duration_ms": 0.5,
            "sonication_duration_s": 0.3,
            "inter_stimulation_interval_s": 3.0,
            "numeric_skull_transmission_ratio_reported_in_accessible_text": False,
            "raw_pressure_matrix_public": False,
            "skull_CT_public": False,
            "subject_specific_skull_identity_available": False,
            "registered_DN_or_PC_mask_available": False,
        },
        "safety_trends": {
            "maximum_MI": 0.35,
            "simulated_temperature_rise_C": {"0.15_MPa": 0.046, "0.25_MPa": 0.114, "0.35_MPa": 0.182},
            "water_tank_measured_temperature_rise_C": {"0.15_MPa": 0.1, "0.25_MPa": 0.1, "0.35_MPa": 0.2},
            "pulse_count": 50,
            "total_protocol_time_s": 150,
            "in_situ_brain_temperature_measured": False,
            "active_cavitation_monitoring_performed": False,
        },
        "artifact_controls": {
            "post_mortem_control": True,
            "TTL_on_transducer_off_control": True,
            "electrical_trigger_artifact_constrained": True,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
        },
        "repository_access_audit": {
            "exact_searches": searches,
            "exact_repository_search_count": len(exact_repository_rows),
            "verified_raw_repository_count": 0,
            "article_data_availability": "available upon request from the corresponding author",
            "public_animal_level_raw_LFP_available": False,
            "public_raw_pressure_field_available": False,
        },
        "allowed_uses": [
            "Validate MI and temperature-calculation code against reported 1 MHz protocol-level values.",
            "Require submillimeter field sampling in acoustic convergence studies.",
            "Represent electrical-trigger artifact controls separately from auditory and somatosensory controls.",
            "Retain engineered mechanosensitive-channel responses as a non-native mechanism comparator.",
        ],
        "forbidden_uses": [
            "Fit 500 kHz DN pressure-response parameters from the 1 MHz hippocampal study.",
            "Treat engineered bacterial-channel effects as native DN_E, DN_I_local or DN_I_NO responses.",
            "Declare a skull-aware registered DN-selective 3D field.",
            "Pass in-situ thermal, cavitation, DN-to-PC selectivity or formal promotion gates.",
        ],
        "evidence_gates": {
            "formal_registered_DN_acoustic_field_available": False,
            "public_raw_pressure_field_available": False,
            "native_direct_DN_response_identified": False,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "formal_raw_parameter_fit_allowed": False,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in required},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_evidence()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
