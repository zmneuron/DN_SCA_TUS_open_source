#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v63_skull_vibration_control"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "skull_vibration_control_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def abstract_text(path: Path) -> str:
    root = ET.parse(path).getroot()
    return " ".join("".join(node.itertext()) for node in root.findall(".//AbstractText"))


def extract_number(pattern: str, text: str) -> float:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Required aggregate statistic not found: {pattern}")
    return float(match.group(1))


def build_evidence() -> dict[str, Any]:
    contract_path = METADATA_ROOT / "evidence_contract.json"
    pubmed_path = METADATA_ROOT / "pubmed_37254870.xml"
    crossref_path = METADATA_ROOT / "crossref_10.1088_1361-6560_acda0c.json"
    openalex_path = METADATA_ROOT / "openalex_10.1088_1361-6560_acda0c.json"
    datacite_path = METADATA_ROOT / "search/datacite_doi.json"
    dryad_path = METADATA_ROOT / "search/dryad_title.json"
    github_path = METADATA_ROOT / "search/github_repositories.json"
    error_paths = [
        METADATA_ROOT / "search/github_code_access_error.txt",
        METADATA_ROOT / "search/osf_search_access_error.txt",
        METADATA_ROOT / "search/zenodo_search_access_error.txt",
    ]
    required_paths = [
        contract_path,
        pubmed_path,
        crossref_path,
        openalex_path,
        datacite_path,
        dryad_path,
        github_path,
        *error_paths,
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(contract_path)
    text = abstract_text(pubmed_path)
    crossref = load_json(crossref_path)["message"]
    openalex = load_json(openalex_path)
    datacite = load_json(datacite_path)
    dryad = load_json(dryad_path)
    github = load_json(github_path)

    fixed_fus = extract_number(r"FUS \(([0-9.]+)\s*[±&]", text)
    actuator_prf = extract_number(
        r"actuator-induced skull vibrations at the PRF \(([0-9.]+)\s*[±&]", text
    )
    actuator_harmonic = extract_number(
        r"third harmonic \(([0-9.]+)\s*[±&]", text
    )
    sham = extract_number(r"sham \(([0-9.]+)\s*[±&]", text)
    vibration_peak = extract_number(r"peaked at 1\.51 kHz \(([0-9.]+)\s*[±&]", text)
    vibration_low = extract_number(r"0\.54 kHz \(([0-9.]+)\s*[±&]", text)
    random_reduction = extract_number(r"Random PRF reduced amplitude by ([0-9.]+)%", text)

    doi = contract["primary_study"]["doi"]
    pubmed_dois = {
        (identifier.text or "").strip()
        for identifier in ET.parse(pubmed_path).getroot().findall(".//ArticleId")
        if identifier.get("IdType") == "doi"
    }
    if doi not in pubmed_dois:
        raise ValueError("PubMed DOI does not match frozen contract")
    licenses = [license_item.get("URL", "") for license_item in crossref.get("license", [])]
    if not any("creativecommons.org/licenses/by/4.0" in value for value in licenses):
        raise ValueError("CC BY 4.0 license not verified")

    repository_audit = {
        "datacite_exact_doi_result_count": len(datacite.get("data", [])),
        "dryad_title_result_count": int(dryad.get("count", 0)),
        "github_repository_result_count": int(github.get("total_count", 0)),
        "openalex_linked_dataset_count": len(openalex.get("datasets") or []),
        "osf_search_status": "endpoint_http_404_not_interpreted_as_no_dataset",
        "zenodo_search_status": "endpoint_http_400_not_interpreted_as_no_dataset",
        "github_code_search_status": "authentication_required_not_interpreted_as_no_code",
        "independent_open_raw_repository_verified": False,
    }
    comparison = {
        "fixed_fus_motor_response_percent": fixed_fus,
        "actuator_prf_motor_response_percent": actuator_prf,
        "actuator_third_harmonic_motor_response_percent": actuator_harmonic,
        "sham_motor_response_percent": sham,
        "fixed_fus_minus_actuator_prf_percentage_points": fixed_fus - actuator_prf,
        "fixed_fus_minus_actuator_third_harmonic_percentage_points": fixed_fus - actuator_harmonic,
        "actuator_prf_minus_sham_percentage_points": actuator_prf - sham,
        "actuator_third_harmonic_minus_sham_percentage_points": actuator_harmonic - sham,
        "peak_skull_vibration_percent_of_max": vibration_peak,
        "low_prf_skull_vibration_percent_of_max": vibration_low,
        "random_prf_vibration_reduction_percent": random_reduction,
        "source_statistical_unit": "group-level published summary; animal-level records unavailable",
    }
    gates = {
        "publication_and_doi_verified": True,
        "CC_BY_4_0_verified": True,
        "animal_mechanical_vibration_control_available": True,
        "sham_and_air_puff_controls_reported": True,
        "fixed_and_random_prf_FUS_reported": True,
        "actuator_motor_response_lower_than_FUS": fixed_fus > actuator_prf and fixed_fus > actuator_harmonic,
        "actuator_response_reported_not_different_from_sham": True,
        "animal_level_raw_records_available": False,
        "auditory_pathway_isolated": False,
        "somatosensory_pathway_isolated": False,
        "direct_neural_route_identified": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v63_skull_vibration_control",
        "status": "animal_mechanical_vibration_competitor_weakened_without_direct_or_sensory_pathway_identification",
        "study": contract["primary_study"],
        "aggregate_control_comparison": comparison,
        "repository_audit": repository_audit,
        "gates": gates,
        "mechanism_competition": {
            "weakened_model": "skull vibration alone is sufficient to reproduce the reported FUS motor-response rate",
            "retained_models": [
                "auditory pathway activation not reproduced by the actuator waveform",
                "somatosensory or peripheral mechanoreceptor activation not matched by the actuator waveform",
                "direct neural action at a non-DN target",
                "combined direct and sensory routes",
            ],
            "identified_mechanisms": [],
            "claim_boundary": "A piezoelectric skull-vibration actuator produced lower group-level motor responses than FUS and responses reported as not different from sham. This weakens one sufficiency model but does not isolate auditory, somatosensory, or direct neural causality.",
        },
        "required_next_actions": contract["formal_upgrade_requirements"],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in required_paths},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_evidence()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / DEFAULT_OUTPUT.name).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
