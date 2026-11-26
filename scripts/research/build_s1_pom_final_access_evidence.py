#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v47_s1_pom_final_access"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "s1_pom_final_access_contract.json"
PUBMED_PATH = METADATA_ROOT / "pubmed.xml"
CROSSREF_PATH = METADATA_ROOT / "crossref.json"
OA_PATH = METADATA_ROOT / "oa_package.xml"
DANDI_INFO_PATH = METADATA_ROOT / "dandi_001877_info.json"
DANDI_DRAFT_PATH = METADATA_ROOT / "dandi_001877_draft.json"
DANDI_ASSETS_PATH = METADATA_ROOT / "dandi_001877_draft_assets.json"
DANDI_VERSIONS_PATH = METADATA_ROOT / "dandi_001877_versions.json"
SUPPLEMENT_PATH = RAW_ROOT / "mmc1.pdf"
SUPPLEMENT_TEXT_PATH = RAW_ROOT / "mmc1.txt"
DEFAULT_OUTPUT = DERIVED_ROOT / "s1_pom_final_access_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence() -> dict[str, Any]:
    source_paths = [
        CONTRACT_PATH,
        PUBMED_PATH,
        CROSSREF_PATH,
        OA_PATH,
        METADATA_ROOT / "openalex.json",
        METADATA_ROOT / "sciencedirect_article.html",
        DANDI_INFO_PATH,
        DANDI_DRAFT_PATH,
        DANDI_ASSETS_PATH,
        DANDI_VERSIONS_PATH,
        SUPPLEMENT_PATH,
        SUPPLEMENT_TEXT_PATH,
    ]
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    pubmed_root = ET.parse(PUBMED_PATH).getroot()
    crossref = load_json(CROSSREF_PATH)["message"]
    oa_root = ET.parse(OA_PATH).getroot()
    oa_error = oa_root.find(".//error")
    dandi_info = load_json(DANDI_INFO_PATH)
    dandi_draft = load_json(DANDI_DRAFT_PATH)
    dandi_assets = load_json(DANDI_ASSETS_PATH)
    dandi_versions = load_json(DANDI_VERSIONS_PATH)
    supplement_text = SUPPLEMENT_TEXT_PATH.read_text(encoding="utf-8")
    supplement_reader = PdfReader(str(SUPPLEMENT_PATH))
    article_title = pubmed_root.findtext(".//ArticleTitle") or ""
    abstract = " ".join(
        "".join(node.itertext()).strip()
        for node in pubmed_root.findall(".//AbstractText")
    )
    licenses = {
        license_item.get("URL")
        for license_item in crossref.get("license", [])
    }
    gates = {
        "final_publication_metadata_verified": crossref.get("DOI", "").lower()
        == "10.1016/j.brs.2026.103151",
        "CC_BY_NC_ND_4_0_license_verified": (
            "http://creativecommons.org/licenses/by-nc-nd/4.0/" in licenses
        ),
        "PMC_identifier_assigned": any(
            node.attrib.get("IdType") == "pmc" and node.text == "PMC13401079"
            for node in pubmed_root.findall(".//ArticleId")
        ),
        "PMC_open_access_package_available": False,
        "official_supplement_downloaded_and_hashed": True,
        "tactile_only_tFUS_only_combined_design_declared": (
            "hind paw vibration-tactile stimulation" in abstract
            and "When tFUS was applied to S1" in abstract
        ),
        "cell_type_bidirectional_direction_available": (
            "excitatory modulation" in abstract
            and "inhibitory effects" in abstract
        ),
        "measured_temperature_method_available": (
            "fiber-optic temperature probe" in supplement_text
            and "measured in three rats" in supplement_text
        ),
        "reported_temperature_table_values_available": False,
        "dead_rat_vibration_recording_artifact_control_available": (
            "dead rat" in supplement_text
            and "3–10 Hz" in supplement_text
            and "10–300 Hz" in supplement_text
        ),
        "biological_vibration_route_excluded": False,
        "auditory_route_excluded": False,
        "tFUS_generated_somatosensory_route_isolated": False,
        "DANDI_001877_valid_nonzero_assets_available": False,
        "animal_level_raw_records_available": False,
        "trial_level_spike_traces_available": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    if oa_error is None or oa_error.attrib.get("code") != "idIsNotOpenAccess":
        raise ValueError("Unexpected PMC OA access state")
    if len(supplement_reader.pages) != contract["official_supplement"]["page_count"]:
        raise ValueError("Unexpected official supplement page count")
    if dandi_info.get("draft_version", {}).get("asset_count") != 0:
        raise ValueError("DANDI 001877 no longer has zero assets; a new audit is required")
    if dandi_info.get("draft_version", {}).get("status") != "Invalid":
        raise ValueError("DANDI 001877 status changed; a new audit is required")
    if dandi_assets.get("count") != 0 or dandi_assets.get("results"):
        raise ValueError("DANDI 001877 assets changed; a new audit is required")
    return {
        "schema_version": 1,
        "evidence_id": "s1_pom_final_access_v47",
        "status": "final_S1_POm_bidirectional_tactile_study_with_official_supplement_but_invalid_empty_DANDI",
        "publication": contract["publication"],
        "experimental_design": contract["experimental_design"],
        "official_supplement_audit": {
            **contract["official_supplement"],
            "sha256": sha256(SUPPLEMENT_PATH),
            "data_class": "figure_and_method_level_supplement_without_raw_trial_tables",
        },
        "repository_snapshot": {
            **contract["repository_snapshot"],
            "observed_draft": dandi_draft,
            "observed_version_count": dandi_versions.get("count"),
        },
        "PMC_access_audit": {
            "assigned_identifier": "PMC13401079",
            "OA_API_error_code": oa_error.attrib.get("code"),
            "OA_API_message": oa_error.text,
            "Europe_PMC_fulltext_available": False,
            "interpretation": "A PMCID assignment is not treated as an open full-text or raw-data grant.",
        },
        "gates": gates,
        "mechanism_decision": {
            "supported": [
                "parameter_dependent_bidirectional_modulation_of_a_tactile_S1_POm_pathway",
                "CaMKII_positive_S1_neurons_as_an_aggregate_directional_competitor",
                "low_frequency_LFP_vibration_recording_artifact",
            ],
            "not_identified": [
                "tFUS_evoked_peripheral_somatosensory_contribution",
                "auditory_contribution",
                "biological_vibration_pathway_after_recording_filter",
                "direct_DN_subtype_response",
            ],
            "claim_boundary": (
                "The final study establishes tactile-pathway interaction and a parameter-dependent bidirectional "
                "trend, while the dead-rat control characterizes a recording artifact. Filtering a dead-rat artifact "
                "does not exclude living peripheral mechanoreceptor or auditory pathways."
            ),
        },
        "required_next_actions": [
            "Monitor DANDI 001877 until a nonzero valid version is published and then freeze new file hashes.",
            "Request the omitted animal/trial-level S1 and POm spike data plus the temperature table values.",
            "Add auditory-abolished and ultrasound-matched peripheral somatosensory-only controls.",
            "Repeat the tactile-only, tFUS-only and combined design during DN subtype recording.",
            "Do not transfer S1 or POm amplitudes into DN response surfaces.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in source_paths
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = (
        args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
        if args.output_dir is not None
        else args.output.expanduser().resolve()
    )
    payload = build_evidence()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
