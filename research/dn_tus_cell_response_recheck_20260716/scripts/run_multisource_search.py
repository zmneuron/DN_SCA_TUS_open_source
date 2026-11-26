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


OUT = Path(__file__).resolve().parents[1]
RAW = OUT / "source_data"
USER_AGENT = "DN-SCA-TUS-independent-recheck/1.0 (mailto:research@example.com)"
AS_OF_DATE = "2026-07-16"

PUBMED_QUERIES = {
    "dn_region_tus": '(("Cerebellar Nuclei"[Mesh] OR "deep cerebellar nuclei"[tiab] OR "deep cerebellar nucleus"[tiab] OR "lateral cerebellar nucleus"[tiab] OR "lateral cerebellar nuclei"[tiab] OR "dentate nucleus"[tiab] OR "dentate nuclei"[tiab] OR "fastigial nucleus"[tiab]) AND ("focused ultrasound"[tiab] OR "low intensity ultrasound"[tiab] OR "low-intensity ultrasound"[tiab] OR tFUS[tiab] OR LIFU[tiab] OR "ultrasonic stimulation"[tiab] OR "ultrasound stimulation"[tiab])) AND ("1900/01/01"[dp] : "2026/07/16"[dp])',
    "dn_tus_cell_identity": '(("deep cerebellar"[tiab] OR "lateral cerebellar nucleus"[tiab] OR "dentate nucleus"[tiab]) AND (ultrasound[tiab] OR ultrasonic[tiab] OR tFUS[tiab] OR LIFU[tiab]) AND (glutamatergic[tiab] OR GABAergic[tiab] OR glycinergic[tiab] OR inhibitory[tiab] OR excitatory[tiab] OR interneuron*[tiab] OR nucleoolivary[tiab] OR "nucleo-olivary"[tiab] OR Vglut2[tiab] OR Gad2[tiab] OR GlyT2[tiab])) AND ("1900/01/01"[dp] : "2026/07/16"[dp])',
    "dn_tus_electrophysiology": '(("deep cerebellar"[tiab] OR "lateral cerebellar nucleus"[tiab] OR "dentate nucleus"[tiab]) AND (ultrasound[tiab] OR ultrasonic[tiab] OR tFUS[tiab] OR LIFU[tiab]) AND (electrophysiolog*[tiab] OR "patch clamp"[tiab] OR "single unit"[tiab] OR single-unit[tiab] OR spike*[tiab] OR firing[tiab] OR calcium[tiab] OR EEG[tiab])) AND ("1900/01/01"[dp] : "2026/07/16"[dp])',
    "cerebellar_tus_supplement": '((cerebellum[tiab] OR cerebellar[tiab]) AND (ultrasound[tiab] OR ultrasonic[tiab] OR tFUS[tiab] OR LIFU[tiab]) AND (supplement*[tiab] OR dataset[tiab] OR electrophysiolog*[tiab] OR recording*[tiab])) AND ("1900/01/01"[dp] : "2026/07/16"[dp])',
    "authors_lcn_tus": '((Baek H[au] OR Sariev A[au] OR Kim H[au]) AND (cerebellar[tiab] OR "lateral cerebellar nucleus"[tiab]) AND (ultrasound[tiab] OR tFUS[tiab] OR LIFU[tiab])) AND ("1900/01/01"[dp] : "2026/07/16"[dp])',
}

DISCOVERY_QUERIES = {
    "deep_dn_tus": '"deep cerebellar nuclei" focused ultrasound',
    "lcn_tus": '"lateral cerebellar nucleus" ultrasound',
    "dentate_tus_cell": '"dentate nucleus" ultrasound electrophysiology neuron',
    "dn_tus_subtype": '("deep cerebellar" OR "lateral cerebellar nucleus") ultrasound GABAergic glutamatergic',
    "dn_tus_prepost": '("deep cerebellar" OR "dentate nucleus") ultrasound pre during post electrophysiology',
    "authors_lcn": 'Sariev Baek Kim deep cerebellar tFUS',
}


def fetch(url: str, attempts: int = 4) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read()
        except Exception as exc:
            error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"request failed: {url}: {error}")


def save_raw(path: Path, payload: bytes) -> str:
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def text(element: ET.Element | None) -> str:
    return "" if element is None else "".join(element.itertext()).strip()


def parse_pubmed(xml_payload: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(xml_payload)
    rows = []
    for item in root.findall("PubmedArticle"):
        citation = item.find("MedlineCitation")
        article = citation.find("Article") if citation is not None else None
        journal = article.find("Journal") if article is not None else None
        ids = {node.attrib.get("IdType", ""): text(node) for node in item.findall("PubmedData/ArticleIdList/ArticleId")}
        abstract = " ".join(text(node) for node in article.findall("Abstract/AbstractText")) if article is not None else ""
        authors = []
        if article is not None:
            for author in article.findall("AuthorList/Author"):
                name = " ".join(part for part in [text(author.find("ForeName")), text(author.find("LastName"))] if part)
                if name:
                    authors.append(name)
        pub_date = journal.find("JournalIssue/PubDate") if journal is not None else None
        year = text(pub_date.find("Year")) if pub_date is not None else ""
        if not year and pub_date is not None:
            match = re.search(r"\b(19|20)\d{2}\b", text(pub_date.find("MedlineDate")))
            year = match.group(0) if match else ""
        rows.append({
            "source": "PubMed",
            "source_id": text(citation.find("PMID")) if citation is not None else "",
            "pmid": ids.get("pubmed", ""),
            "doi": ids.get("doi", "").lower(),
            "title": text(article.find("ArticleTitle")) if article is not None else "",
            "authors": "; ".join(authors),
            "year": year,
            "journal": text(journal.find("Title")) if journal is not None else "",
            "abstract": abstract,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{ids.get('pubmed', '')}/" if ids.get("pubmed") else "",
        })
    return rows


def normalize_doi(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value)
    return value.rstrip(".,;)")


def normalize_title(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value.lower())).strip()


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    search_log: list[dict[str, str | int]] = []
    records: list[dict[str, str]] = []
    pubmed_hits: dict[str, set[str]] = {}

    for query_id, query in PUBMED_QUERIES.items():
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode({
            "db": "pubmed", "retmode": "json", "retmax": 500, "sort": "relevance", "term": query,
        })
        payload = fetch(url)
        raw_path = RAW / f"pubmed_esearch_{query_id}.json"
        sha = save_raw(raw_path, payload)
        result = json.loads(payload)["esearchresult"]
        for pmid in result["idlist"]:
            pubmed_hits.setdefault(pmid, set()).add(query_id)
        search_log.append({"source": "PubMed", "query_id": query_id, "query": query, "result_count": int(result["count"]), "retrieved_count": len(result["idlist"]), "raw_file": str(raw_path.relative_to(OUT)), "sha256": sha, "retrieved_on": AS_OF_DATE})
        time.sleep(0.4)

    pmids = sorted(pubmed_hits, key=int)
    for index in range(0, len(pmids), 150):
        batch = pmids[index:index + 150]
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(batch)})
        payload = fetch(url)
        raw_path = RAW / f"pubmed_efetch_{index // 150:02d}.xml"
        save_raw(raw_path, payload)
        batch_rows = parse_pubmed(payload)
        for row in batch_rows:
            row["query_hits"] = ";".join(sorted(pubmed_hits.get(row["pmid"], set())))
        records.extend(batch_rows)
        time.sleep(0.4)

    for source in ("CrossRef", "OpenAlex"):
        for query_id, query in DISCOVERY_QUERIES.items():
            if source == "CrossRef":
                url = "https://api.crossref.org/works?" + urllib.parse.urlencode({"query.bibliographic": query, "rows": 100, "filter": "from-pub-date:1900-01-01,until-pub-date:2026-07-16", "mailto": "research@example.com"})
            else:
                url = "https://api.openalex.org/works?" + urllib.parse.urlencode({"search": query, "per-page": 100, "filter": "from_publication_date:1900-01-01,to_publication_date:2026-07-16", "mailto": "research@example.com"})
            payload = fetch(url)
            raw_path = RAW / f"{source.lower()}_{query_id}.json"
            sha = save_raw(raw_path, payload)
            parsed = json.loads(payload)
            items = parsed["message"]["items"] if source == "CrossRef" else parsed["results"]
            search_log.append({"source": source, "query_id": query_id, "query": query, "result_count": len(items), "retrieved_count": len(items), "raw_file": str(raw_path.relative_to(OUT)), "sha256": sha, "retrieved_on": AS_OF_DATE})
            for item in items:
                if source == "CrossRef":
                    title = " ".join(item.get("title") or [])
                    authors = "; ".join(" ".join(part for part in [a.get("given", ""), a.get("family", "")] if part) for a in item.get("author", []))
                    dates = item.get("published-print") or item.get("published-online") or item.get("issued") or {}
                    parts = dates.get("date-parts", [[""]])
                    year = str(parts[0][0]) if parts and parts[0] else ""
                    row = {"source": source, "source_id": item.get("DOI", ""), "pmid": "", "doi": normalize_doi(item.get("DOI", "")), "title": title, "authors": authors, "year": year, "journal": " ".join(item.get("container-title") or []), "abstract": re.sub(r"<[^>]+>", " ", item.get("abstract", "") or ""), "url": item.get("URL", ""), "query_hits": query_id}
                else:
                    auth = item.get("authorships") or []
                    authors = "; ".join(a.get("author", {}).get("display_name", "") for a in auth if a.get("author", {}).get("display_name"))
                    ids = item.get("ids") or {}
                    row = {"source": source, "source_id": item.get("id", ""), "pmid": (ids.get("pmid", "").rstrip("/").split("/")[-1] if ids.get("pmid") else ""), "doi": normalize_doi(ids.get("doi", "")), "title": item.get("display_name", "") or "", "authors": authors, "year": str(item.get("publication_year", "") or ""), "journal": ((item.get("primary_location") or {}).get("source") or {}).get("display_name", "") or "", "abstract": "", "url": (item.get("primary_location") or {}).get("landing_page_url", "") or item.get("id", ""), "query_hits": query_id}
                records.append(row)
            time.sleep(0.3)

    merged: dict[str, dict[str, str]] = {}
    for row in records:
        doi = normalize_doi(row.get("doi", ""))
        key = f"doi:{doi}" if doi else f"title:{normalize_title(row.get('title', ''))}"
        if not key.strip() or key.endswith(":"):
            continue
        if key not in merged:
            merged[key] = row.copy()
            merged[key]["sources"] = row["source"]
        else:
            current = merged[key]
            current["sources"] = ";".join(sorted(set(current["sources"].split(";")) | {row["source"]}))
            current["query_hits"] = ";".join(sorted(set(current.get("query_hits", "").split(";")) | set(row.get("query_hits", "").split(";"))))
            for field in ("pmid", "doi", "authors", "year", "journal", "abstract", "url"):
                if not current.get(field) and row.get(field):
                    current[field] = row[field]

    fields = ["sources", "pmid", "doi", "title", "authors", "year", "journal", "query_hits", "abstract", "url"]
    with (OUT / "multisource_candidates.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(merged.values(), key=lambda r: (r.get("year", ""), r.get("title", "")), reverse=True))
    with (OUT / "search_log.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(search_log[0]))
        writer.writeheader()
        writer.writerows(search_log)
    (OUT / "search_manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "as_of_date": AS_OF_DATE,
        "sources": ["PubMed", "CrossRef", "OpenAlex"],
        "query_count": len(search_log),
        "pubmed_unique_ids": len(pubmed_hits),
        "deduplicated_candidate_count": len(merged),
        "deduplication": "normalized DOI; fallback normalized title",
        "note": "Automated discovery is screening-only; subtype and outcome qualification requires full-text manual adjudication.",
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"queries": len(search_log), "pubmed_ids": len(pubmed_hits), "candidates": len(merged)}, indent=2))


if __name__ == "__main__":
    main()
