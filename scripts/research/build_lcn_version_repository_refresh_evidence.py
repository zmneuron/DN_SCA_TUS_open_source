#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v48_lcn_version_repository_refresh"
API_ROOT = PACK_ROOT / "metadata/api"
SEARCH_ROOT = PACK_ROOT / "metadata/search"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "lcn_version_repository_refresh_contract.json"
QUERY_MANIFEST_PATH = SEARCH_ROOT / "query_manifest.json"
PRIOR_EVIDENCE_PATH = (
    ROOT
    / "research/open_data_v6_lcn_convergent/derived/lcn_auditory_convergent_evidence.json"
)
DEFAULT_OUTPUT = DERIVED_ROOT / "lcn_version_repository_refresh_evidence.json"

API_FILES = (
    "biorxiv_details.json",
    "crossref_biorxiv.json",
    "crossref_researchsquare.json",
    "crossref_title.json",
    "dandi_title.json",
    "datacite_title.json",
    "dryad_title.json",
    "europepmc_biorxiv.json",
    "figshare_title.json",
    "github_biorxiv_issues.json",
    "github_title_repos.json",
    "openalex_biorxiv.json",
    "zenodo_title.json",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalized_title(value: str) -> str:
    return " ".join(value.casefold().split())


def crossref_title(work: dict[str, Any]) -> str:
    titles = work.get("title") or []
    return titles[0] if titles else ""


def author_names(work: dict[str, Any]) -> list[str]:
    return [
        " ".join(part for part in (author.get("given"), author.get("family")) if part)
        for author in work.get("author", [])
    ]


def build_evidence() -> dict[str, Any]:
    source_paths = [
        CONTRACT_PATH,
        QUERY_MANIFEST_PATH,
        PRIOR_EVIDENCE_PATH,
        *(API_ROOT / name for name in API_FILES),
    ]
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    expected_title = contract["publication_identity"]["title"]
    expected_authors = contract["publication_identity"]["authors"]
    biorxiv = load_json(API_ROOT / "biorxiv_details.json")
    biorxiv_crossref = load_json(API_ROOT / "crossref_biorxiv.json")["message"]
    research_square = load_json(API_ROOT / "crossref_researchsquare.json")["message"]
    title_search = load_json(API_ROOT / "crossref_title.json")["message"]
    datacite = load_json(API_ROOT / "datacite_title.json")
    dandi = load_json(API_ROOT / "dandi_title.json")
    dryad = load_json(API_ROOT / "dryad_title.json")
    europe_pmc = load_json(API_ROOT / "europepmc_biorxiv.json")
    github_repositories = load_json(API_ROOT / "github_title_repos.json")
    github_issues = load_json(API_ROOT / "github_biorxiv_issues.json")
    openalex = load_json(API_ROOT / "openalex_biorxiv.json")
    zenodo = load_json(API_ROOT / "zenodo_title.json")
    figshare_text = (API_ROOT / "figshare_title.json").read_text(encoding="utf-8")
    prior_evidence = load_json(PRIOR_EVIDENCE_PATH)

    collection = biorxiv.get("collection", [])
    if len(collection) != 1:
        raise ValueError("Expected exactly one bioRxiv version record")
    biorxiv_record = collection[0]
    exact_title_items = [
        item
        for item in title_search.get("items", [])
        if normalized_title(crossref_title(item)) == normalized_title(expected_title)
    ]
    exact_title_dois = {item.get("DOI", "").lower() for item in exact_title_items}
    exact_title_types = {item.get("type") for item in exact_title_items}
    europe_pmc_results = europe_pmc.get("resultList", {}).get("result", [])

    same_author_order = (
        author_names(biorxiv_crossref) == expected_authors
        and author_names(research_square) == expected_authors
    )
    gates = {
        "biorxiv_v1_metadata_verified": (
            biorxiv_record.get("doi", "").lower() == "10.1101/2025.11.15.688639"
            and biorxiv_record.get("version") == "1"
            and biorxiv_record.get("date") == "2025-11-16"
        ),
        "research_square_v1_metadata_verified": (
            research_square.get("DOI", "").lower() == "10.21203/rs.3.rs-8129088/v1"
            and research_square.get("posted", {}).get("date-parts") == [[2025, 12, 16]]
        ),
        "same_title_verified": all(
            normalized_title(title) == normalized_title(expected_title)
            for title in (
                biorxiv_record.get("title", ""),
                crossref_title(biorxiv_crossref),
                crossref_title(research_square),
            )
        ),
        "same_author_order_verified": same_author_order,
        "dual_preprint_versions_verified": (
            biorxiv_crossref.get("type") == "posted-content"
            and biorxiv_crossref.get("subtype") == "preprint"
            and research_square.get("type") == "posted-content"
            and research_square.get("subtype") == "preprint"
        ),
        "formal_publication_found": False,
        "biorxiv_published_relation_available": biorxiv_record.get("published") not in (None, "", "NA"),
        "crossref_relation_available": bool(biorxiv_crossref.get("relation")) or bool(research_square.get("relation")),
        "exact_title_search_contains_only_known_preprints": (
            exact_title_dois
            == {"10.1101/2025.11.15.688639", "10.21203/rs.3.rs-8129088/v1"}
            and exact_title_types == {"posted-content"}
        ),
        "datacite_verified_zero_results": datacite.get("meta", {}).get("total") == 0 and datacite.get("data") == [],
        "dandi_verified_zero_results": dandi.get("count") == 0 and dandi.get("results") == [],
        "dryad_verified_zero_results": dryad.get("total") == 0 and dryad.get("_embedded", {}).get("stash:datasets") == [],
        "github_repository_verified_zero_results": github_repositories.get("total_count") == 0,
        "github_issue_verified_zero_results": github_issues.get("total_count") == 0,
        "zenodo_query_completed": False,
        "zenodo_error_not_zero": zenodo.get("status") == 400 and bool(zenodo.get("errors")),
        "figshare_query_completed": False,
        "figshare_error_not_zero": "403 Forbidden" in figshare_text,
        "europe_pmc_open_data_links_available": any(
            result.get("hasPDF") == "Y"
            or result.get("hasSuppl") == "Y"
            or result.get("hasDbCrossReferences") == "Y"
            for result in europe_pmc_results
        ),
        "openalex_dataset_link_available": bool(openalex.get("datasets")),
        "verified_open_raw_EEG_repository_count": 0,
        "direct_LCN_or_DN_recording_available": prior_evidence["experimental_design"]["direct_dn_recording"],
        "auditory_route_excluded": prior_evidence["experimental_design"]["cochlear_blockade"],
        "somatosensory_route_excluded": prior_evidence["experimental_design"]["somatosensory_matched_control"],
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    if gates["formal_publication_found"]:
        raise ValueError("Formal publication state changed; refresh the evidence contract")
    if gates["verified_open_raw_EEG_repository_count"] != 0:
        raise ValueError("Open raw EEG repository state changed; refresh the evidence contract")
    if not all(
        gates[name]
        for name in (
            "biorxiv_v1_metadata_verified",
            "research_square_v1_metadata_verified",
            "same_title_verified",
            "same_author_order_verified",
            "dual_preprint_versions_verified",
            "exact_title_search_contains_only_known_preprints",
            "datacite_verified_zero_results",
            "dandi_verified_zero_results",
            "dryad_verified_zero_results",
            "github_repository_verified_zero_results",
            "github_issue_verified_zero_results",
            "zenodo_error_not_zero",
            "figshare_error_not_zero",
        )
    ):
        raise ValueError("Frozen LCN version/repository assumptions no longer hold")

    source_hashes = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in source_paths
    }
    return {
        "schema_version": 1,
        "status": "dual_preprint_versions_verified_no_formal_publication_or_open_raw_EEG_repository",
        "frozen_on": contract["frozen_on"],
        "publication": {
            "title": expected_title,
            "authors": expected_authors,
            "biorxiv_doi": biorxiv_record["doi"],
            "biorxiv_version": biorxiv_record["version"],
            "biorxiv_posted_date": biorxiv_record["date"],
            "biorxiv_license": biorxiv_record["license"],
            "biorxiv_published": biorxiv_record.get("published"),
            "research_square_doi": research_square["DOI"],
            "research_square_posted_date": "2025-12-16",
            "formal_publication_doi": None,
        },
        "version_lineage": {
            "supported": [
                "The bioRxiv and Research Square records have the same title and author order.",
                "Both Crossref records are posted-content preprints.",
            ],
            "not_supported": [
                "No publication relation field links either preprint to a formal journal article.",
                "File identity and animal-data identity between the two preprints are not assumed.",
            ],
        },
        "repository_audit": {
            "verified_zero_result_sources": [
                "DataCite",
                "DANDI",
                "Dryad",
                "GitHub repositories",
                "GitHub issues",
            ],
            "error_sources_not_counted_as_zero": {
                "Zenodo": "HTTP 400 validation response",
                "Figshare": "HTTP 403 HTML response",
            },
            "europe_pmc": {
                "has_pdf": europe_pmc_results[0].get("hasPDF") if europe_pmc_results else None,
                "has_supplement": europe_pmc_results[0].get("hasSuppl") if europe_pmc_results else None,
                "has_database_cross_references": europe_pmc_results[0].get("hasDbCrossReferences") if europe_pmc_results else None,
            },
            "openalex_datasets": openalex.get("datasets"),
            "verified_open_raw_EEG_repository_count": 0,
        },
        "mechanistic_interpretation": {
            "allowed": [
                "Qualitative competition between auditory-only, target-only and convergent local-plus-sensory models.",
                "Design of future same-animal direct, auditory, somatosensory and dose-matched off-focus controls.",
            ],
            "forbidden": [
                "Treat LCN-target remote EEG as a direct LCN or DN cellular recording.",
                "Treat AUD targeting as a dose-matched DN off-focus or somatosensory-only control.",
                "Estimate direct-versus-auditory fractions from aggregate EEG figures.",
                "Transfer the sonication parameters into a formal DN enhancement or suppression window.",
                "Open direct DN optimization or formal candidate promotion.",
            ],
        },
        "gates": gates,
        "next_actions": [
            "Keep the author raw-EEG request route manual and record any response as a new immutable evidence pack.",
            "Repeat failed Zenodo and Figshare searches before claiming an exhaustive repository-negative result.",
            "Require direct DN subtype recordings with local dose and auditory, somatosensory and off-focus controls before DN optimization.",
        ],
        "source_hashes": source_hashes,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_evidence()
    output = (
        args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
        if args.output_dir is not None
        else args.output.expanduser().resolve()
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
