#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v34_s1_artifact_controls"
METADATA_ROOT = PACK_ROOT / "metadata"
API_ROOT = METADATA_ROOT / "api"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "s1_artifact_control_access_contract.json"
SOURCE_RECORD_PATH = METADATA_ROOT / "fens_2026_source_record.json"
PUBMED_XML_PATH = API_ROOT / "pubmed_2026_motor_full.xml"
ELSEVIER_XML_PATHS = {
    "2026_motor": METADATA_ROOT / "fulltext/elsevier_2026_motor.xml",
    "2025_s1": METADATA_ROOT / "fulltext/elsevier_2025_s1.xml",
}
MENDELEY_CHECK_PATHS = {
    "title_query": METADATA_ROOT / "repository_checks/mendeley_title.html",
    "doi_query": METADATA_ROOT / "repository_checks/mendeley_doi.html",
}
DEFAULT_OUTPUT = DERIVED_ROOT / "s1_artifact_control_evidence.json"

SEARCH_FILES = (
    "github_exact_doi.json",
    "github_exact_title.json",
    "zenodo_exact_doi.json",
    "zenodo_exact_title.json",
    "osf_exact_title.json",
    "datacite_exact_doi_relation.json",
    "datacite_exact_title.json",
    "dandi_search.json",
    "figshare_articles.json",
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


def parse_pubmed_abstract() -> dict[str, Any]:
    root = ET.parse(PUBMED_XML_PATH).getroot()
    title_node = root.find(".//ArticleTitle")
    title = "".join(title_node.itertext()) if title_node is not None else ""
    sections = {
        node.attrib.get("Label", "UNLABELED"): "".join(node.itertext())
        for node in root.findall(".//AbstractText")
    }
    methods = sections.get("METHODS", "")
    results = sections.get("RESULTS", "")
    return {
        "title": title,
        "abstract_sections": sections,
        "visual_cortex_control_declared": "visual cortex" in methods.lower(),
        "electrode_holding_bar_control_declared": "electrode holding bar" in methods.lower(),
        "bar_control_no_significant_effect": "no significant effect with the bar control" in results.lower(),
        "raw_data_repository_declared_in_pubmed_record": bool(root.findall(".//DataBank")),
    }


def parse_elsevier_coredata(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    namespace = {"sv": "http://www.elsevier.com/xml/svapi/article/dtd", "prism": "http://prismstandard.org/namespaces/basic/2.0/"}
    coredata = root.find("sv:coredata", namespace)
    if coredata is None:
        return {"status": "missing_coredata"}
    def text(tag: str) -> str | None:
        node = coredata.find(tag, namespace)
        if node is None and tag == "sv:dc:title":
            node = coredata.find("{http://purl.org/dc/elements/1.1/}title")
        return "".join(node.itertext()).strip() if node is not None else None
    links = [node.attrib for node in coredata.findall("sv:link", namespace)]
    return {
        "doi": text("prism:doi"),
        "title": text("sv:dc:title"),
        "open_access": text("sv:openaccess") == "1",
        "open_access_article": text("sv:openaccessArticle") == "true",
        "open_access_type": text("sv:openaccessType"),
        "license": text("sv:openaccessUserLicense"),
        "links": links,
        "payload_scope": "publisher coredata only; full article and supplementary files were not returned by this API response",
        "raw_trace_link_declared": False,
        "data_availability_statement_retrieved": False,
    }


def audit_mendeley_queries() -> dict[str, Any]:
    rows = {}
    for name, path in MENDELEY_CHECK_PATHS.items():
        text = path.read_text(encoding="utf-8", errors="replace")
        rows[name] = {
            "bytes": path.stat().st_size,
            "response_sha256": sha256(path),
            "query_parameter_present": "query=" in text or "search=" in text,
            "server_returned_query_text": "Parameter specific modulation" in text or "10.1016/j.brs.2026.103145" in text,
            "usable_exact_result_count": None,
            "interpretation": "The public HTML shell did not expose a query-resolved, auditable result list; no Mendeley record is accepted as a repository hit.",
        }
    return rows


def build_evidence() -> dict[str, Any]:
    required = [CONTRACT_PATH, SOURCE_RECORD_PATH, PUBMED_XML_PATH, *ELSEVIER_XML_PATHS.values(), *MENDELEY_CHECK_PATHS.values(), *(API_ROOT / name for name in SEARCH_FILES)]
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing v34 sources: {missing}")
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_raw_repository_acceptance":
        raise ValueError("v34 contract must be frozen before raw repository acceptance")
    fens = load_json(SOURCE_RECORD_PATH)
    pubmed = parse_pubmed_abstract()
    publisher_access = {name: parse_elsevier_coredata(path) for name, path in ELSEVIER_XML_PATHS.items()}
    mendeley_access = audit_mendeley_queries()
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
                "error": record.get("error"),
                "verified_target_raw_repository": False,
            }
        )
    exact_successes = [row for row in searches if row["status"] == "ok" and row["source_file"] != "figshare_articles.json"]
    exact_nonzero = [row for row in exact_successes if (row["result_count"] or 0) > 0]
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in required}
    controls = fens["declared_design"]
    results = fens["declared_results"]
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "strong_non_specific_vibration_competitor_without_open_raw_data_or_DN_recording",
        "contract": contract,
        "fens_2026_S1_control_study": fens,
        "peer_reviewed_2026_motor_cortex_control_study": {
            **pubmed,
            "doi": "10.1016/j.brs.2026.103145",
            "pmid": "42341923",
            "species": "rat",
            "DN_recording": False,
            "auditory_matched_or_abolished_control": False,
            "peripheral_somatosensory_matched_or_abolished_control": False,
        },
        "publisher_access_audit": publisher_access,
        "mendeley_access_audit": mendeley_access,
        "repository_access_audit": {
            "searches": searches,
            "successful_exact_search_count": len(exact_successes),
            "nonzero_exact_search_count": len(exact_nonzero),
            "verified_target_raw_repository_count": 0,
            "figshare_access_failure_is_not_evidence_of_absence": True,
            "public_trial_level_raw_data_available": False,
        },
        "mechanism_competition": {
            "target_local_neuromodulation_supported_by_S1_study": False,
            "non_specific_vibration_or_auditory_route_supported": bool(
                results["similar_EP_visual_cortex"]
                and results["similar_EP_earbar"]
                and results["similar_EP_sound"]
            ),
            "generic_tail_somatosensory_route_supported": bool(results["similar_EP_tail"]),
            "auditory_route_isolated": False,
            "bone_conduction_isolated": False,
            "scalp_or_peripheral_mechanoreceptor_route_isolated": False,
            "reason": (
                "A 6-ms evoked potential reproduced during visual-cortex, earbar and sound controls but not tail stimulation. "
                "This is strong evidence for a non-target vibration or auditory competitor, but the controls do not uniquely separate cochlear, bone-conducted and local mechanoreceptive pathways."
            ),
        },
        "evidence_gates": {
            "open_trial_level_artifact_control_data_available": False,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "formal_raw_parameter_fit_allowed": False,
            "direct_DN_optimization_allowed": False,
            "state_dependent_TUS_mechanism_matrix_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_actions": [
            "Obtain animal-level S1 traces for target, visual cortex, earbar, sound and tail conditions.",
            "Add deafened or cochlea-ablated and ultrasound-matched scalp or peripheral controls to separate auditory, bone-conducted and mechanoreceptive routes.",
            "Apply the same controls during DN recording before interpreting any DN-focus effect as direct.",
            "Do not transfer cortical amplitudes, latencies or pressure-response coefficients to DN subtypes.",
        ],
        "source_hashes": source_hashes,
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
