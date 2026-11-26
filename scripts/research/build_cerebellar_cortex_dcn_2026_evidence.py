#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v43_cerebellar_cortex_dcn_2026"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "cerebellar_cortex_dcn_access_contract.json"
ELSEVIER_PATH = METADATA_ROOT / "api/elsevier_pii.body"
CROSSREF_PATH = METADATA_ROOT / "api/crossref.body"
OPENALEX_PATH = METADATA_ROOT / "api/openalex.body"
PUBMED_PATH = METADATA_ROOT / "api/pubmed.body"
DOAJ_PATH = METADATA_ROOT / "api/doaj_article.json"
SUPPLEMENT_PATH = RAW_ROOT / "S1935861X26000744_mmc1.pdf"
SUPPLEMENT_TEXT_PATH = RAW_ROOT / "S1935861X26000744_mmc1.txt"
DEFAULT_OUTPUT = DERIVED_ROOT / "cerebellar_cortex_dcn_2026_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def pubmed_record() -> dict[str, Any]:
    root = ET.parse(PUBMED_PATH).getroot()
    abstract_sections = [
        {
            "label": node.attrib.get("Label"),
            "text": "".join(node.itertext()).strip(),
        }
        for node in root.findall(".//AbstractText")
    ]
    authors = [
        " ".join(
            value
            for value in (author.findtext("ForeName"), author.findtext("LastName"))
            if value
        )
        for author in root.findall(".//Author")
    ]
    return {"abstract_sections": abstract_sections, "authors": authors}


def repository_search_audit() -> dict[str, Any]:
    search_root = METADATA_ROOT / "search"
    results: dict[str, Any] = {}
    for name in (
        "datacite_relation",
        "datacite_title",
        "github_title",
        "osf_doi",
        "zenodo_doi",
        "zenodo_title",
        "dandi_title",
    ):
        path = search_root / f"{name}.json"
        if not path.is_file():
            results[name] = {"status": "missing", "result_count": None}
            continue
        payload = load_json(path)
        if name.startswith("datacite"):
            count = len(payload.get("data", []))
            status = "ok"
        elif name.startswith("zenodo"):
            count = int(payload.get("hits", {}).get("total", 0))
            status = "ok" if "hits" in payload else "error"
        elif name == "github_title":
            count = int(payload.get("total_count", 0))
            status = "ok" if "total_count" in payload else "error"
        elif name == "dandi_title":
            count = int(payload.get("count", 0))
            status = "ok" if "count" in payload else "error"
        else:
            count = None
            status = "error" if payload.get("errors") else "ok"
        results[name] = {
            "status": status,
            "result_count": count,
            "source_path": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
        }
    figshare_path = search_root / "figshare_search.json"
    results["figshare_search"] = {
        "status": "error",
        "result_count": None,
        "reason": "HTTP 403 response was not valid JSON",
        "source_path": str(figshare_path.relative_to(ROOT)),
        "sha256": sha256(figshare_path) if figshare_path.is_file() else None,
    }
    successful_counts = [
        item["result_count"]
        for item in results.values()
        if item["status"] == "ok" and item["result_count"] is not None
    ]
    return {
        "sources": results,
        "successful_exact_search_count": len(successful_counts),
        "verified_raw_repository_count": sum(successful_counts),
        "raw_repository_verified": False,
    }


def build_evidence() -> dict[str, Any]:
    source_paths = (
        CONTRACT_PATH,
        ELSEVIER_PATH,
        CROSSREF_PATH,
        OPENALEX_PATH,
        PUBMED_PATH,
        DOAJ_PATH,
        SUPPLEMENT_PATH,
        SUPPLEMENT_TEXT_PATH,
    )
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    crossref = load_json(CROSSREF_PATH)["message"]
    openalex = load_json(OPENALEX_PATH)
    doaj = load_json(DOAJ_PATH)
    pubmed = pubmed_record()
    elsevier_text = ELSEVIER_PATH.read_text(encoding="utf-8")
    supplement_text = SUPPLEMENT_TEXT_PATH.read_text(encoding="utf-8")
    supplement_reader = PdfReader(str(SUPPLEMENT_PATH))
    abstract = " ".join(section["text"] for section in pubmed["abstract_sections"])
    license_match = re.search(r"<openaccessUserLicense>(.*?)</openaccessUserLicense>", elsevier_text)
    repository_audit = repository_search_audit()
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "target_competition_and_mechanosensitive_prior_without_open_raw_DN_data",
        "contract": contract,
        "supersedes": {
            "artifact": "research/open_data_v29_2026_cerebellar_tus_update/derived/cerebellar_tus_2026_update_evidence.json",
            "field": "sources.rat_cerebellar_tus_article.public_supplement_found",
            "previous_value": False,
            "current_value": True,
            "reason": "Official Elsevier mmc1.pdf was located, downloaded and hashed on 2026-08-01.",
        },
        "publication": {
            "title": crossref["title"][0],
            "doi": "10.1016/j.brs.2026.103097",
            "pmid": "41962834",
            "authors": pubmed["authors"],
            "open_access": bool(openalex.get("open_access", {}).get("is_oa")),
            "license": license_match.group(1) if license_match else None,
            "doaj_record_id": doaj.get("id"),
            "formal_reusable_license": False,
        },
        "reported_protocol": {
            "carrier_frequency_hz": 500000,
            "duty_cycle": 0.50,
            "train_duration_ms": 500,
            "interstimulus_interval_s": 10,
            "prf_conditions_hz": [1000, 10000],
            "local_pressure_kpa": None,
            "mechanical_index": None,
            "temperature_rise_c": None,
            "pressure_calibration_asset": None,
        },
        "reported_biological_system": {
            "species": "rat",
            "primary_recording_target": "hippocampus",
            "ultrasound_targets": ["cerebellar_cortex", "deep_cerebellar_nuclei"],
            "disease_model": "acute_4_AP_seizure",
            "SCA_model": False,
        },
        "reported_directional_findings": {
            "ten_khz_remote_hippocampal_inhibition": True,
            "one_khz_remote_hippocampal_inhibition": False,
            "cerebellar_cortex_pathway_stronger_than_DCN_for_remote_hippocampal_effect": True,
            "direct_DN_cellular_response_measured": False,
            "claim_boundary": (
                "These are remote hippocampal and aggregate pathway results, not direct DN subtype responses."
            ),
        },
        "supplementary_material": {
            "official_asset": str(SUPPLEMENT_PATH.relative_to(ROOT)),
            "sha256": sha256(SUPPLEMENT_PATH),
            "page_count": len(supplement_reader.pages),
            "figure_only_supplement": "Figures S1 to S10" in supplement_text,
            "raw_numeric_tables_present": False,
            "sham_electrode_vibration_artifact_figure": "Electrode vibration-induced artifacts" in supplement_text,
            "EXC_and_PIR_unit_examples_present": "type EXC" in supplement_text and "type PIR" in supplement_text,
            "GsMTx4_cerebellar_cortex_and_DCN_injection_sites_present": (
                "GsMTx4" in supplement_text and "cerebellar cortex and DCN" in supplement_text
            ),
            "whole_brain_cFos_and_atlas_registration_present": (
                "Whole brain imaging" in supplement_text and "BrainGlobe" in supplement_text
            ),
        },
        "control_and_mechanism_matrix": {
            "sham_ultrasound": True,
            "electrode_vibration_artifact_assessed": True,
            "mechanosensitive_blocker_GsMTx4": True,
            "cerebellar_cortex_vs_DCN_target_comparison": True,
            "auditory_matched_control": False,
            "deafened_or_cochlear_ablation": False,
            "somatosensory_matched_control": False,
            "off_focus_control": False,
            "DN_E_DN_I_local_DN_I_NO_identity": False,
        },
        "repository_search_audit": repository_audit,
        "evidence_classification": {
            "cerebellar_target_pathway_competition": "Tier_B_aggregate_experimental",
            "mechanosensitive_channel_competitor": "Tier_B_aggregate_blockade_without_raw_data",
            "remote_PRF_directional_trend": "Tier_B_non_DN_network_trend",
            "direct_DN_cellular_mechanism": "absent",
            "auditory_somatosensory_disambiguation": "absent",
            "SCA_state_evidence": "absent",
            "formal_response_surface_fit": "prohibited",
        },
        "gates": {
            "official_supplement_downloaded_and_hashed": True,
            "cerebellar_cortex_vs_DCN_competition_available": True,
            "mechanosensitive_blockade_direction_available": True,
            "open_trial_or_animal_level_raw_data_available": False,
            "direct_DN_subtype_response_available": False,
            "auditory_somatosensory_confound_excluded": False,
            "formal_local_dose_available": False,
            "parameter_transfer_to_DN_protocol_allowed": False,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_actions": [
            "Obtain trial-level hippocampal units/LFP, animal identifiers, target labels and GsMTx4 pairing from the authors.",
            "Add simultaneous DN_E, DN_I_local and DN_I_NO recordings during cortex-targeted and DCN-targeted stimulation.",
            "Add auditory-matched, deafened or cochlear control, somatosensory-matched and off-focus arms.",
            "Obtain local pressure, hydrophone calibration, skull-aware field, MI and protocol-matched thermometry.",
            "Do not transfer the 10-kHz remote hippocampal inhibition result into the DN suppression response surface."
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in source_paths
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
