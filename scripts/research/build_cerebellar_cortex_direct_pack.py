#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v7_cerebellar_cortex_direct"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_pubmed(path: Path) -> dict[str, Any]:
    article = ET.parse(path).find(".//PubmedArticle")
    if article is None:
        raise ValueError("PubMed article missing")
    title_node = article.find(".//ArticleTitle")
    title = "" if title_node is None else "".join(title_node.itertext())
    abstract = {}
    for node in article.findall(".//AbstractText"):
        abstract[node.get("Label", "UNLABELED")] = "".join(node.itertext())
    identifiers = {
        node.get("EIdType", "unknown"): node.text
        for node in article.findall(".//ELocationID")
    }
    return {"title": title, "abstract": abstract, "identifiers": identifiers}


def repository_counts(path: Path) -> dict[str, int]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    counts = {"DataCite": 0, "Dryad": 0, "DANDI": 0}
    for sources in payload.values():
        for source, row in sources.items():
            if not row.get("ok"):
                continue
            data = row["payload"]
            if source == "datacite":
                counts["DataCite"] += len(data.get("data", []))
            elif source == "dryad":
                counts["Dryad"] += len(data.get("_embedded", {}).get("stash:datasets", []))
            elif source == "dandi":
                counts["DANDI"] += len(data.get("results", []))
    return counts


def build_pack() -> dict[str, Any]:
    pubmed_path = METADATA_ROOT / "pubmed.xml"
    elsevier_path = METADATA_ROOT / "elsevier_api.xml"
    crossref_path = METADATA_ROOT / "crossref.json"
    openalex_path = METADATA_ROOT / "openalex.json"
    ssrn_path = METADATA_ROOT / "ssrn_openalex.json"
    repository_path = METADATA_ROOT / "repository_search.json"
    paths = (pubmed_path, elsevier_path, crossref_path, openalex_path, ssrn_path, repository_path)
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    pubmed = parse_pubmed(pubmed_path)
    if pubmed["identifiers"].get("doi") != "10.1016/j.brs.2023.05.012":
        raise ValueError("unexpected DOI")
    abstract = pubmed["abstract"]
    results_text = abstract.get("RESULTS", "")
    methods_text = abstract.get("METHODS", "")
    if not all(token in methods_text for token in ("granule cells", "Purkinje cells", "awake mice")):
        raise ValueError("required cellular methods not found")
    if "0.1" not in results_text or "off-target" not in results_text:
        raise ValueError("required dose or off-target result not found")

    counts = repository_counts(repository_path)
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "dataset_id": "cerebellar-cortex-direct-cellular-public-metadata-v1",
        "source_doi": "10.1016/j.brs.2023.05.012",
        "source_pmid": "37245844",
        "source_preprint_doi": "10.2139/ssrn.4396940",
        "license": "CC-BY-NC-ND-4.0",
        "evidence_status": "direct_cerebellar_cortex_cellular_aggregate_no_public_cell_table",
        "public_data_search": {
            "repositories": counts,
            "matching_dataset_count": sum(counts.values()),
            "public_trial_or_cell_level_data_located": False,
            "scope_note": "No matching dataset was returned by exact DOI, title or author queries in DataCite, Dryad or DANDI on 2026-07-30.",
        },
        "experimental_evidence": {
            "species": "Mus musculus",
            "state": "awake",
            "measurement": "two-photon calcium imaging",
            "cell_types": ["cerebellar granule cells", "Purkinje cells"],
            "target": "cerebellar cortex",
            "reported_reference_intensity_w_per_cm2": 0.1,
            "targeted_response": "rapidly increased and sustained calcium activity",
            "off_target_response": "no significant calcium-signal change reported",
            "dose_dependence_reported": True,
            "behavioral_validation": "ultrasound-triggered dyskinesia in Prrt2 mutant mice",
        },
        "dn_transfer_boundary": {
            "direct_dn_recording": False,
            "DN_E_identity": False,
            "DN_I_local_identity": False,
            "DN_I_NO_identity": False,
            "absolute_dn_parameter_fit_allowed": False,
        },
        "mechanism_constraints": [
            "Ultrasound can directly alter identified cerebellar cortical GrC and PC activity under awake imaging conditions.",
            "PC-mediated changes must be retained as an upstream competitor for DN inhibition, pause and rebound.",
            "Off-target null responses support focality within that preparation but do not establish skull-aware DN versus PC selectivity.",
        ],
        "allowed_uses": [
            "Qualitative direct-cerebellar-cell mechanism support.",
            "Prior that PC recruitment can mediate indirect DN suppression or biphasic responses.",
            "Direction and focality trend checks without amplitude transfer.",
        ],
        "forbidden_uses": [
            "Copy GrC or PC response amplitudes into DN_E, DN_I_local or DN_I_NO.",
            "Claim a direct DN mechanosensitive mechanism.",
            "Fit DN ultrasound conductance or response surfaces.",
            "Use the publication as a substitute for DN-focus auditory, somatosensory and off-focus controls.",
            "Promote a formal DN-TUS candidate.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in paths},
    }


def main() -> int:
    DERIVED_ROOT.mkdir(parents=True, exist_ok=True)
    payload = build_pack()
    output = DERIVED_ROOT / "cerebellar_cortex_direct_evidence.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "evidence_status": payload["evidence_status"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
