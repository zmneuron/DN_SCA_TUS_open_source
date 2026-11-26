#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
URL = "https://ftp.ncbi.nlm.nih.gov/geo/samples/GSM4873nnn/GSM4873765/suppl/GSM4873765_mouse_data.RData.gz"
EXPECTED_SIZE = 538_095_480
DEFAULT_OUTPUT = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/raw/GSM4873765_mouse_data.RData.gz"
DEFAULT_CHUNK_DIR = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/raw/GSM4873765_mouse_data.RData.gz.parts"
DEFAULT_MANIFEST = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/metadata/GSM4873765_chunk_download_manifest.json"


def chunk_plan(total_size: int, chunk_size: int) -> list[dict[str, int]]:
    return [
        {"index": index, "start": start, "end": min(start + chunk_size, total_size) - 1}
        for index, start in enumerate(range(0, total_size, chunk_size))
    ]


def valid_chunk(path: Path, start: int, end: int) -> bool:
    return path.is_file() and path.stat().st_size == end - start + 1


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def download_chunk(item: dict[str, int], chunk_dir: Path, retries: int, timeout_seconds: int) -> dict[str, Any]:
    output = chunk_dir / f"part-{item['index']:05d}.bin"
    if valid_chunk(output, item["start"], item["end"]):
        return {**item, "status": "present", "bytes": output.stat().st_size}
    temporary = output.with_suffix(".tmp")
    expected_range = f"bytes {item['start']}-{item['end']}/{EXPECTED_SIZE}"
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(
            URL,
            headers={
                "Range": f"bytes={item['start']}-{item['end']}",
                "User-Agent": "dnsca-open-data-audit/1.0",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                if response.status != 206 or response.headers.get("Content-Range") != expected_range:
                    raise RuntimeError(
                        f"unexpected range response status={response.status} content_range={response.headers.get('Content-Range')}"
                    )
                with temporary.open("wb") as handle:
                    while block := response.read(1024 * 1024):
                        handle.write(block)
            if not valid_chunk(temporary, item["start"], item["end"]):
                raise RuntimeError(f"invalid chunk size {temporary.stat().st_size}")
            os.replace(temporary, output)
            return {**item, "status": "downloaded", "bytes": output.stat().st_size, "attempts": attempt}
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            temporary.unlink(missing_ok=True)
            if attempt == retries:
                return {**item, "status": "failed", "error": str(exc), "attempts": attempt}
            time.sleep(min(60, 5 * (2 ** (attempt - 1))))
    raise AssertionError("unreachable")


def assemble(parts: list[dict[str, int]], chunk_dir: Path, output: Path) -> str:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".assembling")
    with temporary.open("wb") as destination:
        for item in parts:
            source = chunk_dir / f"part-{item['index']:05d}.bin"
            if not valid_chunk(source, item["start"], item["end"]):
                raise ValueError(f"missing or invalid chunk {item['index']}")
            with source.open("rb") as handle:
                while block := handle.read(8 * 1024 * 1024):
                    destination.write(block)
    if temporary.stat().st_size != EXPECTED_SIZE:
        raise ValueError(f"assembled size mismatch {temporary.stat().st_size}")
    os.replace(temporary, output)
    return sha256(output)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--chunk-size-mib", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--retries", type=int, default=6)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    args = parser.parse_args()
    parts = chunk_plan(EXPECTED_SIZE, args.chunk_size_mib * 1024 * 1024)
    args.chunk_dir.mkdir(parents=True, exist_ok=True)
    pending = [
        item
        for item in parts
        if not valid_chunk(args.chunk_dir / f"part-{item['index']:05d}.bin", item["start"], item["end"])
    ]
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(download_chunk, item, args.chunk_dir, args.retries, args.timeout_seconds): item
            for item in pending
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
    completed = sum(
        valid_chunk(args.chunk_dir / f"part-{item['index']:05d}.bin", item["start"], item["end"])
        for item in parts
    )
    failed = sorted(result["index"] for result in results if result["status"] == "failed")
    payload: dict[str, Any] = {
        "schema_version": 1,
        "source_url": URL,
        "expected_size_bytes": EXPECTED_SIZE,
        "chunk_size_bytes": args.chunk_size_mib * 1024 * 1024,
        "chunk_count": len(parts),
        "completed_chunk_count": completed,
        "download_complete": completed == len(parts),
        "failed_chunk_indices": failed,
        "output": str(args.output.resolve()),
    }
    if payload["download_complete"]:
        payload["sha256"] = assemble(parts, args.chunk_dir, args.output)
        payload["assembled"] = True
    else:
        payload["assembled"] = False
    write_json_atomic(args.manifest, payload)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
