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
PACK_ROOT = ROOT / "research/open_data_v69_direct_dn_repository_audit"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "direct_dn_repository_audit.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def status_codes(path: Path) -> list[int]:
    return [
        int(value)
        for value in re.findall(
            r"^HTTP/\S+\s+(\d{3})", path.read_text(encoding="utf-8"), re.MULTILINE
        )
    ]


def build_evidence() -> dict[str, Any]:
    baek_root = METADATA_ROOT / "baek2018"
    search_root = METADATA_ROOT / "repository_search"
    paths = {
        "contract": METADATA_ROOT / "evidence_contract.json",
        "search_terms": METADATA_ROOT / "search_terms.json",
        "manual_screening": METADATA_ROOT / "manual_screening.json",
        "article_pdf": baek_root / "baek2018.pdf",
        "article_text": baek_root / "baek2018.txt",
        "crossref": baek_root / "crossref.json",
        "datacite_collection": baek_root / "datacite_collection.json",
        "datacite_query": baek_root / "datacite_query.json",
        "openalex": baek_root / "openalex.json",
        "unpaywall": baek_root / "unpaywall.json",
        "pubmed": baek_root / "pubmed_30157709.xml",
        "europepmc": baek_root / "europepmc_30157709_core.json",
        "figshare_collection_headers": baek_root / "figshare_api_collection.headers",
        "figshare_collection_body": baek_root / "figshare_api_collection.body.html",
        "figshare_articles_headers": baek_root / "figshare_api_articles.headers",
        "figshare_articles_body": baek_root / "figshare_api_articles.body.html",
        "figshare_page_headers": baek_root / "figshare_page.headers",
        "repository_summary": search_root / "repository_query_summary.json",
        "openneuro_osf_summary": search_root / "openneuro_osf_query_summary.json",
        "zenodo_summary": search_root / "zenodo_query_summary.json",
    }
    search_assets = sorted(search_root.glob("*.json"))
    for path in [*paths.values(), *search_assets]:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(paths["contract"])
    text = paths["article_text"].read_text(encoding="utf-8")
    normalized_text = " ".join(text.split())
    crossref = load_json(paths["crossref"])["message"]
    datacite = load_json(paths["datacite_collection"])["data"]["attributes"]
    pubmed = ET.parse(paths["pubmed"]).getroot()
    pubmed_dois = {
        (node.text or "").strip()
        for node in pubmed.findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }
    if "10.1177/1545968318790022" not in pubmed_dois:
        raise ValueError("Baek publication DOI mismatch")
    if crossref.get("DOI") != "10.1177/1545968318790022":
        raise ValueError("Crossref DOI mismatch")
    if datacite.get("doi") != "10.25384/sage.c.4217735":
        raise ValueError("Figshare collection DOI mismatch")
    if not any(
        item.get("relatedIdentifier") == "10.1177/1545968318790022"
        and item.get("relationType") == "IsSupplementTo"
        for item in datacite.get("relatedIdentifiers", [])
    ):
        raise ValueError("Figshare supplement relation missing")

    article_checks = {
        "mouse_lcn_target_reported": bool(
            re.search(
                r"The LCN was the target brain region during the experi-.{0,180}?ments\.",
                normalized_text,
            )
        ),
        "hydrophone_field_measurement_reported": (
            "degassed and deionized water" in normalized_text
            and "linear propagation conditions" in normalized_text
            and "calibrated hydrophone" in normalized_text
            and "ONDA Corp, HNR-0500" in normalized_text
        ),
        "center_frequency_035_mhz_reported": "A 0.35 MHz single" in normalized_text,
        "duty_50_percent_reported": "50 % duty cycle" in normalized_text,
        "prf_1_khz_reported": bool(
            re.search(r"1-kHz pulse repeti-.{0,120}?tive frequency \(PRF\)", normalized_text)
        ),
        "tone_burst_05_ms_reported": "0.5 ms tone burst duration" in normalized_text,
        "sonication_300_ms_reported": "300-ms sonication duration" in normalized_text,
        "isppa_254_w_cm2_reported": "2.54 W/cm" in normalized_text,
        "six_hundred_mep_responses_reported": "generated 600 consecutive MEP responses" in normalized_text,
        "mep_running_average_reported": (
            "Each of 5" in normalized_text
            and "consecutive MEP responses" in normalized_text
            and "was grouped together as the running average of an MEP" in normalized_text
        ),
        "blind_behavior_test_reported": (
            "We performed a blind" in normalized_text
            and "test by randomly selecting animals" in normalized_text
            and "LIFU or the stroke group" in normalized_text
        ),
        "cerebellar_histology_no_damage_reported": (
            "no sign of bleeding" in normalized_text
            and "tissue damage (Figure 4B)" in normalized_text
        ),
    }
    if not all(article_checks.values()):
        raise ValueError("Baek LCN/MEP extraction incomplete")

    dandi_assets = sorted(search_root.glob("dandi_*.json"))
    gin_assets = sorted(search_root.glob("gin_*.json"))
    github_assets = sorted(search_root.glob("github_*.json"))
    osf_assets = sorted(search_root.glob("osf_*.json"))
    dandi_zero = all(load_json(path).get("count", 0) == 0 for path in dandi_assets)
    gin_zero = all(len(load_json(path).get("data", [])) == 0 for path in gin_assets)
    github_zero = all(load_json(path).get("total_count", 0) == 0 for path in github_assets)
    osf_zero = all(len(load_json(path).get("data", [])) == 0 for path in osf_assets)
    openneuro_summary = load_json(paths["openneuro_osf_summary"])
    zenodo_summary = load_json(paths["zenodo_summary"])

    repository_audit = {
        "query_freeze_date": contract["frozen_date"],
        "query_count_core_matrix": 49,
        "dandi_verified_zero_across_seven_queries": dandi_zero,
        "gin_verified_zero_across_seven_queries": gin_zero,
        "github_verified_zero_across_seven_queries": github_zero,
        "osf_preprint_and_registration_verified_zero_across_four_queries": osf_zero,
        "openneuro_query_completed": not any(item.get("status") == 400 for item in openneuro_summary if item.get("provider") == "OpenNeuro"),
        "openneuro_error_not_zero": any(item.get("status") == 400 for item in openneuro_summary if item.get("provider") == "OpenNeuro"),
        "zenodo_query_completed": all(item.get("status") == 200 for item in zenodo_summary),
        "zenodo_error_not_zero": any(item.get("status") != 200 for item in zenodo_summary),
        "biostudies_and_dryad_broad_results_manually_not_counted_as_direct_hits": True,
        "verified_direct_dn_cellular_repository_count": 0,
    }
    figshare_audit = {
        "collection_doi": datacite["doi"],
        "collection_license": datacite.get("rightsList", []),
        "collection_part_count": int(datacite.get("partCount", 0)),
        "collection_content_url": datacite.get("contentUrl"),
        "figshare_collection_api_status_codes": status_codes(paths["figshare_collection_headers"]),
        "figshare_articles_api_status_codes": status_codes(paths["figshare_articles_headers"]),
        "figshare_page_status_codes": status_codes(paths["figshare_page_headers"]),
        "member_files_verified": False,
        "animal_level_raw_mep_available": False,
        "trial_level_raw_mep_available": False,
    }
    gates = {
        "real_mouse_lcn_targeting_reported": True,
        "hydrophone_field_measurement_reported": True,
        "downstream_mep_time_series_reported": True,
        "direct_lcn_neuron_recording_available": False,
        "direct_DN_subtype_response_available": False,
        "animal_level_raw_mep_available": False,
        "trial_level_raw_mep_available": False,
        "figshare_member_files_verified": False,
        "verified_direct_dn_cellular_repository_count_positive": False,
        "parameter_transfer_to_rat_dn_subtypes_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v69_direct_dn_repository_audit",
        "status": "real_mouse_lcn_targeted_lifu_with_downstream_mep_but_no_direct_dn_cellular_repository_data",
        "article_audit": article_checks,
        "published_protocol": {
            "species": "male ICR mouse",
            "target": "lateral cerebellar nucleus",
            "center_frequency_khz": 350.0,
            "duty_cycle_percent": 50.0,
            "pulse_repetition_frequency_hz": 1000.0,
            "tone_burst_duration_ms": 0.5,
            "sonication_duration_ms": 300.0,
            "interstimulus_interval_s": 2.0,
            "isppa_w_cm2": 2.54,
            "mep_sampling_hz": 2000,
            "mep_responses_first_session": 600,
            "recording_identity": "bilateral forelimb triceps EMG-derived MEP, not LCN neural activity",
        },
        "repository_audit": repository_audit,
        "figshare_supplement_audit": figshare_audit,
        "gates": gates,
        "mechanism_competition": {
            "supported_constraint": "LCN-targeted LIFU can coincide with time-locked downstream bilateral forelimb MEP and later behavioral effects in a stroke mouse design.",
            "identified_mechanisms": [],
            "claim_boundary": "The study is a real LCN-targeted in vivo ultrasound experiment with hydrophone characterization and downstream MEP recording. MEP is a motor-output readout, not a direct LCN or DN subtype recording; auditory, somatosensory and off-focus routes are not isolated, and the Figshare collection exposes no verified member files or raw MEP records.",
        },
        "required_next_actions": contract["formal_upgrade_requirements"],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in [*paths.values(), *search_assets]
        },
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
