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
PACK_ROOT = ROOT / "research/open_data_v70_lcn_author_data_request"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "lcn_author_data_request_evidence.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pubmed_dois(path: Path) -> set[str]:
    return {
        (node.text or "").strip().lower()
        for node in ET.parse(path).getroot().findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }


def bitstream_links(text: str) -> list[str]:
    return re.findall(r'href="([^"]*(?:bitstream|download)[^"]*)"', text, re.I)


def build_evidence() -> dict[str, Any]:
    kist_root = METADATA_ROOT / "kist"
    v69_root = ROOT / "research/open_data_v69_direct_dn_repository_audit/metadata/baek2018"
    paths = {
        "contract": METADATA_ROOT / "evidence_contract.json",
        "pubmed_2020": METADATA_ROOT / "pubmed_32746292.xml",
        "crossref_2020": METADATA_ROOT / "crossref_10.1109_TNSRE.2020.3002207.json",
        "openalex_2020": METADATA_ROOT / "openalex_10.1109_TNSRE.2020.3002207.json",
        "datacite_2020": METADATA_ROOT / "datacite_10.1109_TNSRE.2020.3002207.json",
        "europepmc_2020": METADATA_ROOT / "europepmc_32746292.json",
        "kist_2018": kist_root / "120996_full.html",
        "kist_2020": kist_root / "118228_full.html",
        "kist_conference_1": kist_root / "79028_full.html",
        "kist_conference_2": kist_root / "87847_full.html",
        "kist_conference_3": kist_root / "87122_full.html",
        "article_2018_text": v69_root / "baek2018.txt",
        "pubmed_2018": v69_root / "pubmed_30157709.xml",
        "request_draft": DERIVED_ROOT / "lcn_mep_eeg_data_request_draft.md",
        "manifest_template": DERIVED_ROOT / "requested_data_manifest.template.json",
        "readme": DERIVED_ROOT / "README.md",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(paths["contract"])
    manifest = load_json(paths["manifest_template"])
    article_2018 = paths["article_2018_text"].read_text(encoding="utf-8")
    crossref_2020 = load_json(paths["crossref_2020"])["message"]
    openalex_2020 = load_json(paths["openalex_2020"])
    europepmc_2020 = load_json(paths["europepmc_2020"])["resultList"]["result"][0]

    if "10.1177/1545968318790022" not in pubmed_dois(paths["pubmed_2018"]):
        raise ValueError("2018 DOI mismatch")
    if "10.1109/tnsre.2020.3002207" not in pubmed_dois(paths["pubmed_2020"]):
        raise ValueError("2020 DOI mismatch")
    if crossref_2020.get("DOI", "").lower() != "10.1109/tnsre.2020.3002207":
        raise ValueError("2020 Crossref mismatch")
    if openalex_2020.get("doi", "").lower() != "https://doi.org/10.1109/tnsre.2020.3002207":
        raise ValueError("2020 OpenAlex mismatch")
    if europepmc_2020.get("pmid") != "32746292":
        raise ValueError("2020 Europe PMC mismatch")
    if contract["verified_contact"]["email"] not in article_2018:
        raise ValueError("Verified corresponding email missing from 2018 article")
    if contract["verified_contact"]["request_status"] != "not_sent":
        raise ValueError("Request status must remain not_sent")
    if contract["verified_contact"]["automatic_contact_allowed"]:
        raise ValueError("Automatic contact is prohibited")
    if manifest["request_status"] != "not_received":
        raise ValueError("Unreceived manifest status mismatch")
    if manifest["license"]["research_reuse_allowed"]:
        raise ValueError("Unreceived files cannot have reuse authorization")

    kist_records = {}
    for key in ["kist_2018", "kist_2020", "kist_conference_1", "kist_conference_2", "kist_conference_3"]:
        text = paths[key].read_text(encoding="utf-8")
        kist_records[key] = {
            "metadata_page_available": "DSpace at KIST" in text,
            "anonymous_bitstream_links": bitstream_links(text),
            "anonymous_bitstream_available": bool(bitstream_links(text)),
            "copyright_default_notice_present": "protected by copyright, with all rights reserved" in text,
        }
    if not all(item["metadata_page_available"] for item in kist_records.values()):
        raise ValueError("KIST metadata record missing")
    if any(item["anonymous_bitstream_available"] for item in kist_records.values()):
        raise ValueError("Unexpected anonymous KIST bitstream requires separate license audit")

    gates = {
        "two_lcn_publications_identity_verified": True,
        "verified_corresponding_email_available": True,
        "kist_metadata_records_available": True,
        "kist_anonymous_bitstreams_available": False,
        "joint_request_draft_available": paths["request_draft"].is_file(),
        "acceptance_manifest_available": paths["manifest_template"].is_file(),
        "request_sent": False,
        "raw_mep_received": False,
        "raw_eeg_received": False,
        "raw_hydrophone_scan_received": False,
        "animal_level_records_available": False,
        "trial_level_records_available": False,
        "reusable_license_verified": False,
        "direct_lcn_neuron_recording_available": False,
        "direct_DN_subtype_response_available": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v70_lcn_author_data_request",
        "status": "joint_lcn_mep_eeg_request_package_ready_but_not_sent_and_no_raw_data_received",
        "publications": contract["publications"],
        "contact_audit": {
            **contract["verified_contact"],
            "email_verified_in_2018_article": True,
        },
        "institutional_repository_audit": kist_records,
        "request_and_acceptance": {
            "request_draft_path": str(paths["request_draft"].relative_to(ROOT)),
            "manifest_template_path": str(paths["manifest_template"].relative_to(ROOT)),
            "formal_acceptance_requirements": contract["formal_acceptance_requirements"],
        },
        "gates": gates,
        "mechanism_competition": {
            "identified_mechanisms": [],
            "claim_boundary": "The package requests downstream MEP, qEEG and acoustic-field records from two LCN-targeted mouse studies. No request has been sent and no files have been received. Even if recovered, MEP and qEEG remain network readouts rather than direct DN subtype recordings.",
        },
        "required_next_actions": [
            "Have an authorized investigator review and send the joint request to the verified corresponding email.",
            "On receipt, quarantine files read-only and verify the license before analysis.",
            "Validate animal/trial identity, TTL synchronization, sham pairing and acoustic coordinates.",
            "Keep direct DN subtype optimization blocked unless separate identity-resolved LCN/DN neural recordings are supplied.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in paths.values()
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
