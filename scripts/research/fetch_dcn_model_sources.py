from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "research/open_data_v71_dcn_modeling_code_audit"


def fetch(source_id: str, url: str, suffix: str = ".json") -> dict:
    if not source_id.replace("_", "").replace("-", "").isalnum():
        raise ValueError("source_id must contain only letters, digits, underscores or hyphens")
    if suffix not in {".json", ".xml", ".html", ".txt", ".zip"}:
        raise ValueError("unsupported source suffix")
    target = PACK / "raw" / (source_id + suffix)
    audit_path = PACK / "metadata" / (source_id + ".json")
    if target.is_file() and audit_path.is_file():
        cached = json.loads(audit_path.read_text())
        if cached["url"] != url:
            raise ValueError("source_id already records a different URL")
        if hashlib.sha256(target.read_bytes()).hexdigest() != cached["sha256"]:
            raise ValueError("cached source hash mismatch")
        return cached
    request = Request(url, headers={"User-Agent": "DN-SCA-TUS-evidence-audit/1.0"})
    record = {
        "source_id": source_id,
        "url": url,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "license": "unreviewed; public access does not imply permission to redistribute",
    }
    try:
        with urlopen(request, timeout=35) as response:
            content = response.read()
            record.update(http_status=response.status, final_url=response.url,
                          content_type=response.headers.get("Content-Type"), access_status="retrieved")
    except HTTPError as error:
        content = error.read()
        record.update(http_status=error.code, access_status="http_error", error=str(error))
    except (URLError, TimeoutError, OSError) as error:
        content = b""
        record.update(http_status=None, access_status="transport_error", error=str(error))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    record.update(path=str(target.relative_to(ROOT)), size_bytes=len(content),
                  sha256=hashlib.sha256(content).hexdigest())
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Archive a public DCN evidence source with provenance.")
    parser.add_argument("source_id")
    parser.add_argument("url")
    parser.add_argument("--suffix", default=".json")
    arguments = parser.parse_args()
    print(json.dumps(fetch(arguments.source_id, arguments.url, arguments.suffix), indent=2))


if __name__ == "__main__":
    main()
