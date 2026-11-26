#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v68_nociceptive_fiber_control"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "nociceptive_fiber_control_evidence.json"


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_text(path: Path) -> str:
    parser = _HTMLText()
    parser.feed(path.read_text(encoding="utf-8"))
    return " ".join(" ".join(parser.parts).split())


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
    probe_root = METADATA_ROOT / "access_probes"
    paths = {
        "contract": METADATA_ROOT / "evidence_contract.json",
        "pubmed": METADATA_ROOT / "pubmed_42244643.xml",
        "europepmc": METADATA_ROOT / "europepmc_42244643_core.json",
        "article": METADATA_ROOT / "PMC13232150_article.html",
        "oa_listing": METADATA_ROOT / "PMC13232150_oa_file.xml",
        "crossref": METADATA_ROOT / "crossref_10.64898_2026.05.21.727004.json",
        "openalex": METADATA_ROOT / "openalex_10.64898_2026.05.21.727004.json",
        "biostudies": METADATA_ROOT / "search/biostudies.json",
        "zenodo": METADATA_ROOT / "search/zenodo.json",
        "github": METADATA_ROOT / "search/github.json",
        "pmc_pdf_headers": probe_root / "pmc_pdf.headers",
        "pmc_pdf_body": probe_root / "pmc_pdf.body.html",
        "oa_pdf_headers": probe_root / "oa_pdf_https.headers",
        "oa_pdf_body": probe_root / "oa_pdf_https.body",
        "oa_package_headers": probe_root / "oa_package_https.headers",
        "oa_package_body": probe_root / "oa_package_https.body",
        "biorxiv_headers": probe_root / "biorxiv_pdf.headers",
        "biorxiv_body": probe_root / "biorxiv_pdf.body.html",
        "highwire_headers": probe_root / "highwire.headers",
        "highwire_body": probe_root / "highwire.body.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(paths["contract"])
    article_text = html_text(paths["article"])
    pubmed = ET.parse(paths["pubmed"]).getroot()
    europepmc = load_json(paths["europepmc"])["resultList"]["result"][0]
    pubmed_dois = {
        (node.text or "").strip()
        for node in pubmed.findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }
    if contract["publication"]["doi"] not in pubmed_dois:
        raise ValueError("Publication DOI mismatch")
    if europepmc.get("pmid") != "42244643" or europepmc.get("doi") != contract["publication"]["doi"]:
        raise ValueError("Europe PMC PMID/DOI identity mismatch")
    if "PMCID: PMC13232150" not in article_text:
        raise ValueError("PMC article identity mismatch")
    if "Attribution-NonCommercial-NoDerivatives 4.0 International License" not in article_text:
        raise ValueError("Article license not verified")

    abstract_checks = {
        "rat_hindpaw_incision_model_reported": "in vivo rat hindpaw incisional (HPI) pain model" in article_text,
        "sciatic_nerve_target_reported": "sciatic nerve was located with dUS" in article_text,
        "parameters_iteratively_adjusted_reported": "FUS parameters were iteratively adjusted" in article_text,
        "six_randomized_groups_reported": "Animals were randomized into six groups" in article_text,
        "nociceptive_behavior_inhibition_reported": "selective, reversible inhibition of Aδ and C nociceptive fiber mediated behaviors" in article_text,
        "motor_and_nonpain_sparing_reported": "sparing Aα motor and Aβ sensory behaviors" in article_text,
        "full_text_pdf_only_notice_present": "The Full Text of this preprint is available as a PDF" in article_text,
    }
    if not all(abstract_checks.values()):
        raise ValueError("Abstract-level extraction incomplete")

    access_audit = {
        "pmc_oa_listing_declares_pdf_and_tgz": "format=\"pdf\"" in paths["oa_listing"].read_text(encoding="utf-8") and "format=\"tgz\"" in paths["oa_listing"].read_text(encoding="utf-8"),
        "pmc_pdf_status_codes": status_codes(paths["pmc_pdf_headers"]),
        "pmc_pdf_response_is_pdf": paths["pmc_pdf_body"].read_bytes().startswith(b"%PDF"),
        "oa_pdf_https_status_codes": status_codes(paths["oa_pdf_headers"]),
        "oa_pdf_response_is_pdf": paths["oa_pdf_body"].read_bytes().startswith(b"%PDF"),
        "oa_package_https_status_codes": status_codes(paths["oa_package_headers"]),
        "oa_package_response_is_gzip": paths["oa_package_body"].read_bytes().startswith(b"\x1f\x8b"),
        "biorxiv_pdf_status_codes": status_codes(paths["biorxiv_headers"]),
        "biorxiv_response_is_pdf": paths["biorxiv_body"].read_bytes().startswith(b"%PDF"),
        "highwire_status_codes": status_codes(paths["highwire_headers"]),
        "complete_full_text_retrieved": False,
    }
    repository_audit = {
        "biostudies_result_count": int(load_json(paths["biostudies"]).get("totalHits", 0)),
        "zenodo_result_count": int(load_json(paths["zenodo"]).get("hits", {}).get("total", 0)),
        "github_repository_result_count": int(load_json(paths["github"]).get("total_count", 0)),
        "animal_level_raw_repository_verified": False,
    }
    gates = {
        "publication_identity_verified": True,
        "abstract_level_selective_nociceptive_inhibition_reported": True,
        "motor_and_nonpain_behavior_sparing_reported": True,
        "parameters_iteratively_adjusted": True,
        "preregistered_parameter_window_verified": False,
        "complete_methods_retrieved": False,
        "animal_level_raw_records_available": False,
        "protocol_matched_somatosensory_only_control_available": False,
        "all_somatosensory_routes_excluded": False,
        "direct_neural_route_identified": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v68_nociceptive_fiber_control",
        "status": "abstract_level_nociceptive_fiber_selectivity_reported_without_full_methods_raw_data_or_dn_transfer",
        "publication": contract["publication"],
        "abstract_audit": abstract_checks,
        "access_audit": access_audit,
        "repository_audit": repository_audit,
        "gates": gates,
        "mechanism_competition": {
            "retained_constraint": "Somatosensory confounding must be decomposed by fiber class; A-delta/C nociceptive, A-beta non-nociceptive and A-alpha motor pathways cannot be represented as one interchangeable sensory scalar.",
            "identified_mechanisms": [],
            "claim_boundary": "The preprint abstract reports selective behavioral inhibition of peripheral nociceptive fibers while sparing motor and non-pain sensory behaviors, but parameters were iteratively adjusted. Complete methods, exact waveform values, animal-level raw records and a protocol-matched DN experiment were not retrieved, so the result is a control-design prior only.",
        },
        "required_next_actions": contract["formal_upgrade_requirements"],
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
