#!/usr/bin/env python3
"""Live, fail-closed audit of repositories linked to the 2026 S1/POm tFUS study."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "research/open_data_v33_s1_pom_bidirectional/derived/s1_pom_live_repository_audit.json"
DOI = "10.1016/j.brs.2026.103151"
TITLE = "Cell-Type-Specific Bidirectional Modulation of the Cortico–Thalamo–Cortical Sensory Pathway by Transcranial Focused Ultrasound"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def fetch_json(url: str, *, method: str = "GET", body: bytes | None = None) -> dict:
    request = Request(
        url,
        data=body,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "DN-SCA-TUS-open-source-live-audit/1.0",
        },
    )
    with urlopen(request, timeout=30) as response:
        raw = response.read()
    return {"http_status": 200, "sha256": sha256_bytes(raw), "payload": json.loads(raw)}


def safe_fetch(name: str, url: str, *, method: str = "GET", body: bytes | None = None) -> dict:
    try:
        return {"name": name, "url": url, "status": "ok", **fetch_json(url, method=method, body=body)}
    except Exception as exc:
        return {"name": name, "url": url, "status": "error", "error": f"{type(exc).__name__}: {exc}"}


def dandi_gate(result: dict) -> dict:
    info = result.get("payload", {})
    draft = info.get("draft_version") or {}
    assets = int(draft.get("asset_count") or 0)
    size = int(draft.get("size") or 0)
    status = draft.get("status")
    return {
        "identifier": info.get("identifier"),
        "contact_person": info.get("contact_person"),
        "status": status,
        "asset_count": assets,
        "size_bytes": size,
        "nonempty_validated_assets": assets > 0 and size > 0 and status in {"Valid", "Published"},
    }


def candidate_summary(result: dict) -> dict:
    payload = result.get("payload") or {}
    text = json.dumps(payload, ensure_ascii=False).lower()
    if isinstance(payload.get("hits"), dict):
        result_count = len(payload["hits"].get("hits", []))
    elif isinstance(payload.get("data"), list):
        result_count = len(payload["data"])
    elif isinstance(payload.get("results"), list):
        result_count = len(payload["results"])
    elif isinstance(payload.get("items"), list):
        result_count = len(payload["items"])
    elif isinstance(payload.get("total_count"), int):
        result_count = payload["total_count"]
    elif isinstance(payload.get("count"), int):
        result_count = payload["count"]
    else:
        result_count = None
    return {
        "name": result["name"],
        "url": result["url"],
        "status": result["status"],
        "error": result.get("error"),
        "sha256": result.get("sha256"),
        "result_count": result_count,
        "contains_target_terms": all(term in text for term in ("tfus", "s1")) and ("pom" in text or "posterior medial" in text),
        "raw_trace_verified": False,
        "actionable_for_formal_fit": False,
        "reason": "Discovery metadata only; raw trial traces and control completeness remain unverified.",
    }


def build_audit() -> dict:
    encoded_title = quote(TITLE)
    github_query = quote(f'"{DOI}" OR "Cell-Type-Specific Bidirectional Modulation"')
    zenodo_query = urlencode({"q": f'"{DOI}" OR "{TITLE}"', "size": 10})
    osf_query = urlencode({"q": TITLE, "page[size]": 10})
    figshare_body = json.dumps({"search_for": TITLE, "limit": 10}).encode()
    requests = [
        safe_fetch("dandi_001877_dandiset", "https://api.dandiarchive.org/api/dandisets/001877/"),
        safe_fetch("dandi_001877_draft_info", "https://api.dandiarchive.org/api/dandisets/001877/versions/draft/info/"),
        safe_fetch("dandi_001877_draft_assets_sample", "https://api.dandiarchive.org/api/dandisets/001877/versions/draft/assets/?page_size=5"),
        safe_fetch("crossref_doi", f"https://api.crossref.org/works/{DOI}"),
        safe_fetch("openalex_doi", f"https://api.openalex.org/works/https://doi.org/{DOI}"),
        safe_fetch("github_repository_search", f"https://api.github.com/search/repositories?q={github_query}&per_page=10"),
        safe_fetch("zenodo_search", f"https://zenodo.org/api/records?{zenodo_query}"),
        safe_fetch("osf_search", f"https://api.osf.io/v2/nodes/?{osf_query}"),
        safe_fetch("figshare_search", "https://api.figshare.com/v2/articles/search", method="POST", body=figshare_body),
        safe_fetch("dandi_title_search", f"https://api.dandiarchive.org/api/dandisets/?search={encoded_title}&page_size=20"),
    ]
    dandi_result = next(item for item in requests if item["name"] == "dandi_001877_dandiset")
    dandi = dandi_gate(dandi_result) if dandi_result["status"] == "ok" else {"nonempty_validated_assets": False}
    summaries = [candidate_summary(item) for item in requests if item["name"] != "dandi_001877_dandiset"]
    target_hits = [item for item in summaries if item["contains_target_terms"]]
    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "query": {"doi": DOI, "title": TITLE},
        "dandi_001877_live_gate": dandi,
        "repository_searches": summaries,
        "confirmed_raw_repository_found": bool(dandi.get("nonempty_validated_assets")),
        "formal_raw_parameter_fit_allowed": False,
        "direct_dn_optimization_allowed": False,
        "targeted_search_hit_count": len(target_hits),
        "fail_closed_reason": "No repository discovery result is accepted as formal evidence without non-empty raw traces, animal-level provenance, per-unit identity, and auditory/somatosensory controls.",
        "required_manual_checks": [
            "Download a small NWB/trace sample only after a repository reports non-empty valid assets.",
            "Verify per-unit cell identity and animal/session identifiers.",
            "Verify tFUS-only, auditory-matched or auditory-abolished, somatosensory-matched or abolished, sham, and off-focus conditions.",
            "Verify local pressure, frequency, duty, pulse duration, temperature, MI, and trace timing.",
            "Keep S1/POm results as pathway evidence; never transfer them to DN subtype parameters.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
