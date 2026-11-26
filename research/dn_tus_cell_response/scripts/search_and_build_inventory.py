#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "research" / "dn_tus_cell_response"
RAW = OUT / "source_data"
CUTOFF = "2026/07/16"
USER_AGENT = "DN-SCA-TUS-literature-audit/1.0 (mailto:research@example.com)"

QUERIES = {
    "direct_dn_ultrasound": '(("Cerebellar Nuclei"[Mesh] OR "deep cerebellar nuclei"[tiab] OR "deep cerebellar nucleus"[tiab] OR "lateral cerebellar nucleus"[tiab] OR "lateral cerebellar nuclei"[tiab] OR "dentate nucleus"[tiab] OR "dentate nuclei"[tiab] OR "fastigial nucleus"[tiab]) AND ("focused ultrasound"[tiab] OR "low-intensity ultrasound"[tiab] OR "transcranial ultrasonic stimulation"[tiab] OR "ultrasound stimulation"[tiab] OR "ultrasonic stimulation"[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
    "dn_cell_type_ephys": '(("Cerebellar Nuclei"[Mesh] OR "cerebellar nuclei"[tiab] OR "lateral cerebellar nucleus"[tiab]) AND (glutamatergic[tiab] OR GABAergic[tiab] OR glycinergic[tiab] OR "nucleo-olivary"[tiab] OR "nucleoolivary"[tiab] OR interneuron*[tiab]) AND (electrophysiolog*[tiab] OR "patch clamp"[tiab] OR firing[tiab] OR excitability[tiab] OR transcriptom*[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
    "ultrasound_mechanosensitivity": '((ultrasound[tiab] OR ultrasonic[tiab]) AND (mechanosensitive[tiab] OR Piezo1[tiab] OR TRP*[tiab] OR ion-channel*[tiab]) AND (neuron*[tiab] OR neural[tiab] OR brain[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
    "ultrasound_cell_type_selectivity": '(("focused ultrasound"[tiab] OR "ultrasound neuromodulation"[tiab] OR "ultrasonic neuromodulation"[tiab]) AND ("cell type"[tiab] OR "cell-type"[tiab] OR excitatory[tiab] OR inhibitory[tiab] OR GABAergic[tiab] OR glutamatergic[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
    "sonic_models": '((SONIC[tiab] OR NICE[tiab] OR MorphoSONIC[tiab] OR PySONIC[tiab] OR "intramembrane cavitation"[tiab]) AND (ultrasound[tiab] OR ultrasonic[tiab] OR neuromodulation[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
    "ultrasound_confounds": '(("focused ultrasound"[tiab] OR "ultrasound neuromodulation"[tiab] OR "ultrasonic stimulation"[tiab]) AND (auditory[tiab] OR cochlear[tiab] OR vestibular[tiab] OR heating[tiab] OR thermal[tiab] OR vibration*[tiab] OR confound*[tiab])) AND ("1900/01/01"[Date - Publication] : "2026/07/16"[Date - Publication])',
}

MANUAL_PMIDS = {
    # Existing decision-package anchors and cell-identity references.
    "32746292", "30157709", "30441409", "40886912", "41962834",
    "19826891", "21116763", "25009273", "25589749", "27851801", "33335034",
    "29804919", "33978511", "34098539", "37254870", "39190585",
    "21300891", "27112990", "30952150", "33947867", "34585122", "35078979",
    "35561960", "36343238", "37098060", "37997163", "39079529", "40340797",
    "35461726", "31377096", "34245158", "28092531", "37155375",
}


def request(url: str, *, attempts: int = 4) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                return response.read()
        except Exception as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"request failed after {attempts} attempts: {url}: {last}")


def write_raw(path: Path, payload: bytes) -> str:
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def text(node, path: str) -> str:
    found = node.find(path)
    return "" if found is None else "".join(found.itertext()).strip()


def article_to_row(article) -> dict:
    medline = article.find("MedlineCitation")
    pubmed = article.find("PubmedData")
    pmid = text(medline, "PMID")
    art = medline.find("Article")
    title = "".join(art.find("ArticleTitle").itertext()).strip() if art is not None and art.find("ArticleTitle") is not None else ""
    abstract = " ".join("".join(x.itertext()).strip() for x in art.findall("Abstract/AbstractText")) if art is not None else ""
    journal = text(art, "Journal/Title") if art is not None else ""
    year = text(art, "Journal/JournalIssue/PubDate/Year") if art is not None else ""
    if not year:
        medline_date = text(art, "Journal/JournalIssue/PubDate/MedlineDate") if art is not None else ""
        match = re.search(r"(?:19|20)\d{2}", medline_date)
        year = match.group(0) if match else ""
    authors = []
    if art is not None:
        for author in art.findall("AuthorList/Author"):
            collective = text(author, "CollectiveName")
            name = collective or " ".join(x for x in [text(author, "ForeName"), text(author, "LastName")] if x)
            if name:
                authors.append(name)
    doi = ""
    for aid in pubmed.findall("ArticleIdList/ArticleId") if pubmed is not None else []:
        if aid.attrib.get("IdType") == "doi":
            doi = (aid.text or "").strip().lower()
    pub_types = ["".join(x.itertext()).strip() for x in art.findall("PublicationTypeList/PublicationType")] if art is not None else []
    return {"pmid": pmid, "doi": doi, "title": title, "authors": "; ".join(authors), "year": year,
            "journal": journal, "abstract": abstract, "publication_types": "; ".join(pub_types)}


def classify(row: dict, query_hits: list[str]) -> dict:
    blob = f"{row['title']} {row['abstract']}".lower()
    dn_terms = ("cerebellar nuclei", "cerebellar nucleus", "lateral cerebellar", "dentate nucleus", "dentate nuclei", "fastigial nucleus")
    ultrasound_terms = ("focused ultrasound", "low-intensity ultrasound", "ultrasound stimulation", "ultrasonic stimulation", "transcranial ultrasonic")
    is_dn = any(term in blob for term in dn_terms)
    is_us = any(term in blob for term in ultrasound_terms)
    cell_identity = []
    if any(term in blob for term in ("glutamatergic", "slc17a6", "vglut2", "excitatory neuron")):
        cell_identity.append("DN_E_or_excitatory")
    if any(term in blob for term in ("local inhibitory", "inhibitory interneuron", "glycinergic", "glyt2", "slc6a5")):
        cell_identity.append("DN_I_local_candidate")
    if any(term in blob for term in ("nucleo-olivary", "nucleoolivary", "inferior olive-projecting", "inferior olivary-projecting")):
        cell_identity.append("DN_I_NO")
    acoustic_complete = all(any(term in blob for term in group) for group in [
        ("mpa", "kpa", "intensity", "w/cm", "pressure"),
        ("khz", "mhz", "frequency"),
        ("duty cycle", "pulse", "sonication", "stimulat"),
    ])
    direct_cell_resolved = bool(is_dn and is_us and cell_identity and acoustic_complete and any(term in blob for term in ("electrophysi", "patch-clamp", "patch clamp", "single-unit", "single unit")))
    if direct_cell_resolved:
        evidence_class = "direct_experimental_candidate_manual_fulltext_check"
    elif is_dn and is_us:
        evidence_class = "direct_region_unclassified"
    elif is_dn and cell_identity:
        evidence_class = "cell_identity_or_intrinsic_ephys"
    elif "sonic" in blob or "intramembrane cavitation" in blob or "nice model" in blob:
        evidence_class = "computational_hypothesis"
    elif any(term in blob for term in ("auditory", "cochlear", "vestibular", "thermal", "heating", "skull vibration", "confound")):
        evidence_class = "confound_or_safety"
    elif any(term in blob for term in ("mechanosensitive", "piezo1", "trpc", "ion channel")) and is_us:
        evidence_class = "mechanism_proxy_other_region"
    elif is_us:
        evidence_class = "ultrasound_proxy_other_region"
    else:
        evidence_class = "background"
    return {
        "query_hits": ";".join(sorted(query_hits)),
        "evidence_class": evidence_class,
        "cell_identity": ";".join(cell_identity) or "unclassified",
        "acoustic_parameters_abstract_complete": str(acoustic_complete).lower(),
        "direct_experimental": "false",  # only manual full-text adjudication may change this
        "candidate_use": "blocked_parameter_transfer" if evidence_class != "cell_identity_or_intrinsic_ephys" else "baseline_cell_constraints_only",
    }


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    query_records = []
    pmid_hits: dict[str, set[str]] = {}
    for name, query in QUERIES.items():
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode({
            "db": "pubmed", "retmode": "json", "retmax": 300, "sort": "relevance", "term": query,
        })
        payload = request(url)
        sha = write_raw(RAW / f"pubmed_esearch_{name}.json", payload)
        parsed = json.loads(payload)
        ids = parsed["esearchresult"]["idlist"]
        for pmid in ids:
            pmid_hits.setdefault(pmid, set()).add(name)
        query_records.append({"source": "PubMed", "query_id": name, "query": query, "retrieved_on": str(date.today()), "result_count": parsed["esearchresult"]["count"], "retained_ids": len(ids), "raw_file": f"source_data/pubmed_esearch_{name}.json", "sha256": sha})
        time.sleep(0.4)
    for pmid in MANUAL_PMIDS:
        pmid_hits.setdefault(pmid, set()).add("manual_anchor")

    ids = sorted(pmid_hits, key=int)
    articles = []
    for index in range(0, len(ids), 150):
        batch = ids[index:index + 150]
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(batch)})
        payload = request(url)
        write_raw(RAW / f"pubmed_efetch_{index//150:02d}.xml", payload)
        root = ET.fromstring(payload)
        articles.extend(article_to_row(article) for article in root.findall("PubmedArticle"))
        time.sleep(0.4)

    by_pmid = {r["pmid"]: r for r in articles if r["pmid"]}
    rows = []
    for pmid, row in by_pmid.items():
        row.update(classify(row, sorted(pmid_hits.get(pmid, ()))))
        rows.append(row)
    rows.sort(key=lambda r: (int(r["year"] or 0), r["title"]))

    fields = ["pmid", "doi", "title", "authors", "year", "journal", "publication_types", "query_hits", "evidence_class", "cell_identity", "acoustic_parameters_abstract_complete", "direct_experimental", "candidate_use", "abstract"]
    with (OUT / "literature_inventory_raw.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    with (OUT / "search_log.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(query_records[0]))
        w.writeheader(); w.writerows(query_records)
    manifest = {
        "schema_version": 1,
        "retrieved_on": str(date.today()),
        "cutoff_date": "2026-07-16",
        "sources": ["PubMed E-utilities"],
        "queries": query_records,
        "records_fetched": len(rows),
        "classification_note": "Automated inventory is screening-only. direct_experimental remains false until manual full-text adjudication confirms cell identity and sufficient acoustic parameters.",
    }
    (OUT / "search_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"records": len(rows), "queries": len(query_records)}, indent=2))

if __name__ == "__main__":
    main()
