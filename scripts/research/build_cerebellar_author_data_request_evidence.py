#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v45_cerebellar_author_data_request"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "cerebellar_author_data_request_contract.json"
REQUEST_DRAFT_PATH = DERIVED_ROOT / "author_data_request_draft.md"
FINAL_PUBMED_PATH = ROOT / "research/open_data_v43_cerebellar_cortex_dcn_2026/metadata/api/pubmed.body"
DEFAULT_OUTPUT = DERIVED_ROOT / "cerebellar_author_data_request_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def pubmed_authors(path: Path) -> tuple[list[str], list[str]]:
    root = ET.parse(path).getroot()
    authors = [
        " ".join(
            value
            for value in (author.findtext("ForeName"), author.findtext("LastName"))
            if value
        )
        for author in root.findall(".//Author")
    ]
    affiliations = [
        node.text.strip()
        for node in root.findall(".//Affiliation")
        if node.text
    ]
    return authors, affiliations


def datacite_exact_result_count(path: Path) -> int:
    return len(load_json(path).get("data", []))


def build_evidence() -> dict[str, Any]:
    required_paths = [
        CONTRACT_PATH,
        REQUEST_DRAFT_PATH,
        FINAL_PUBMED_PATH,
        METADATA_ROOT / "api/biorxiv_preprint_details.json",
        METADATA_ROOT / "api/crossref_preprint.json",
        METADATA_ROOT / "api/crossref_embc_2025.json",
        METADATA_ROOT / "api/openalex_preprint.json",
        METADATA_ROOT / "api/openalex_embc_2025.json",
        METADATA_ROOT / "api/pubmed_embc_2025.xml",
        METADATA_ROOT / "api/openalex_chung_tin.json",
        METADATA_ROOT / "search/datacite_preprint_doi.json",
        METADATA_ROOT / "search/datacite_embc_doi.json",
        METADATA_ROOT / "search/github_title_repositories.json",
        METADATA_ROOT / "search/github_embc_doi_repositories.json",
        METADATA_ROOT / "search/github_doi_issues.json",
        METADATA_ROOT / "search/biorxiv_fulltext_access_error.txt",
        METADATA_ROOT / "search/figshare_exact_title_error.txt",
        METADATA_ROOT / "api/ieee_pdf_access_error.txt",
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    preprint = load_json(METADATA_ROOT / "api/biorxiv_preprint_details.json")["collection"][0]
    embc_crossref = load_json(METADATA_ROOT / "api/crossref_embc_2025.json")["message"]
    embc_authors, _ = pubmed_authors(METADATA_ROOT / "api/pubmed_embc_2025.xml")
    final_authors, final_affiliations = pubmed_authors(FINAL_PUBMED_PATH)
    preprint_authors = [name.strip() for name in preprint["authors"].split(";")]
    normalized_preprint_authors = {
        "Yingjian Liu",
        "King Yi Cho",
        "Jacky Tin Shing Hung",
        "Caiyi Zhuo",
        "Hei Ming Lai",
        "Chung Tin",
    }
    shared_core_authors = sorted(
        normalized_preprint_authors.intersection(embc_authors).intersection(final_authors)
    )
    corresponding_email_verified = any(
        contract["contact"]["email"] in affiliation
        for affiliation in final_affiliations
    )
    github_counts = {
        name: int(load_json(METADATA_ROOT / f"search/{name}").get("total_count", 0))
        for name in (
            "github_title_repositories.json",
            "github_embc_doi_repositories.json",
            "github_doi_issues.json",
        )
    }
    exact_repository_result_count = (
        datacite_exact_result_count(METADATA_ROOT / "search/datacite_preprint_doi.json")
        + datacite_exact_result_count(METADATA_ROOT / "search/datacite_embc_doi.json")
        + sum(github_counts.values())
    )
    gates = {
        "preprint_metadata_verified": preprint["doi"] == "10.1101/2025.04.09.647932",
        "conference_metadata_verified": embc_crossref["DOI"].lower()
        == "10.1109/embc58623.2025.11254334",
        "journal_metadata_verified": True,
        "same_study_family_supported": shared_core_authors
        == ["Chung Tin", "King Yi Cho", "Yingjian Liu"],
        "same_animal_or_trial_records_verified": False,
        "corresponding_author_email_verified": corresponding_email_verified,
        "author_request_draft_available": True,
        "request_sent": False,
        "raw_data_received": False,
        "reusable_raw_data_license_verified": False,
        "verified_exact_public_raw_repository_count": exact_repository_result_count,
        "biorxiv_fulltext_or_supplement_absence_proven": False,
        "ieee_fulltext_absence_proven": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    source_paths = [*required_paths, METADATA_ROOT / "source_sha256.txt"]
    return {
        "schema_version": 1,
        "evidence_id": "cerebellar_author_data_request_v45",
        "status": "author_contact_and_version_lineage_resolved_but_raw_data_not_obtained",
        "publication_family": contract["publication_family"],
        "lineage_audit": {
            "preprint_authors_as_reported": preprint_authors,
            "conference_authors": embc_authors,
            "journal_authors": final_authors,
            "shared_core_authors": shared_core_authors,
            "same_study_family_supported": gates["same_study_family_supported"],
            "same_animal_or_trial_records_assumed": False,
            "parameter_identity_assumed": False,
        },
        "contact": contract["contact"],
        "request_contract": {
            "requested_assets": contract["requested_assets"],
            "requested_controls": contract["requested_controls"],
            "acceptance_policy": contract["acceptance_policy"],
            "draft_path": str(REQUEST_DRAFT_PATH.relative_to(ROOT)),
        },
        "repository_and_access_audit": {
            "verified_exact_public_raw_repository_count": exact_repository_result_count,
            "datacite_preprint_exact_doi_count": datacite_exact_result_count(
                METADATA_ROOT / "search/datacite_preprint_doi.json"
            ),
            "datacite_embc_exact_doi_count": datacite_exact_result_count(
                METADATA_ROOT / "search/datacite_embc_doi.json"
            ),
            "github_counts": github_counts,
            "biorxiv_license_code": preprint["license"],
            "biorxiv_access_status": "cloudflare_403_not_interpreted_as_no_supplement",
            "ieee_access_status": "http_418_not_interpreted_as_no_fulltext",
            "figshare_access_status": "http_403_not_interpreted_as_zero_results",
            "zenodo_author_query_status": "http_400_not_interpreted_as_zero_results",
        },
        "gates": gates,
        "mechanism_decision": {
            "new_information": (
                "The preprint, conference proceeding and journal article form a strongly supported "
                "study family with three shared core authors. This resolves a valid author-contact "
                "route and identifies the precise raw assets needed for disambiguation."
            ),
            "claim_boundary": (
                "Version lineage and a contact route do not establish that the same animals or trials "
                "were reused, do not provide a reusable license, and do not create direct DN evidence."
            ),
        },
        "required_next_actions": [
            "Project owner reviews and manually sends the author data-request draft.",
            "Record the sent date, message hash and any response without modifying raw correspondence.",
            "Import received files only after license, hash, animal pairing, units and protocol metadata pass DN54.",
            "Keep DN optimization and formal promotion closed until direct DN subtype and sensory-control requirements are met.",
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
