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
URL = "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE246nnn/GSE246183/suppl/GSE246183_211027_mouse.h5ad.gz"
EXPECTED_SIZE = 3_492_796_692
DEFAULT_OUTPUT = ROOT / "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_211027_mouse.h5ad.gz"
DEFAULT_CHUNK_DIR = ROOT / "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_211027_mouse.h5ad.gz.parts"
DEFAULT_MANIFEST = ROOT / "research/open_data_v25_sca1_cell_resolved/metadata/h5ad_chunk_download_manifest.json"


def chunk_plan(total_size: int, chunk_size: int) -> list[dict[str, int]]:
    return [
        {
            "index": index,
            "start": start,
            "end": min(start + chunk_size, total_size) - 1,
        }
        for index, start in enumerate(range(0, total_size, chunk_size))
    ]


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


def valid_chunk(path: Path, start: int, end: int) -> bool:
    return path.is_file() and path.stat().st_size == end - start + 1


def download_chunk(
    item: dict[str, int],
    chunk_dir: Path,
    *,
    retries: int,
    timeout_seconds: int,
) -> dict[str, Any]:
    index = item["index"]
    start = item["start"]
    end = item["end"]
    output = chunk_dir / f"part-{index:05d}.bin"
    if valid_chunk(output, start, end):
        return {**item, "status": "present", "bytes": output.stat().st_size}
    temporary = output.with_suffix(".tmp")
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(
            URL,
            headers={
                "Range": f"bytes={start}-{end}",
                "User-Agent": "dnsca-open-data-audit/1.0",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                status = getattr(response, "status", None)
                content_range = response.headers.get("Content-Range")
                expected_range = f"bytes {start}-{end}/{EXPECTED_SIZE}"
                if status != 206 or content_range != expected_range:
                    raise RuntimeError(f"unexpected range response status={status} content_range={content_range}")
                with temporary.open("wb") as handle:
                    while block := response.read(1024 * 1024):
                        handle.write(block)
            if not valid_chunk(temporary, start, end):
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
    parser.add_argument("--max-chunks", type=int)
    parser.add_argument("--retries", type=int, default=6)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    parser.add_argument("--assemble", action="store_true")
    args = parser.parse_args()

    chunk_size = args.chunk_size_mib * 1024 * 1024
    parts = chunk_plan(EXPECTED_SIZE, chunk_size)
    args.chunk_dir.mkdir(parents=True, exist_ok=True)
    pending = [
        item
        for item in parts
        if not valid_chunk(args.chunk_dir / f"part-{item['index']:05d}.bin", item["start"], item["end"])
    ]
    selected = pending[: args.max_chunks] if args.max_chunks is not None else pending
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                download_chunk,
                item,
                args.chunk_dir,
                retries=args.retries,
                timeout_seconds=args.timeout_seconds,
            ): item
            for item in selected
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)

    completed = sum(
        valid_chunk(args.chunk_dir / f"part-{item['index']:05d}.bin", item["start"], item["end"])
        for item in parts
    )
    downloaded_bytes = sum(
        (args.chunk_dir / f"part-{item['index']:05d}.bin").stat().st_size
        for item in parts
        if (args.chunk_dir / f"part-{item['index']:05d}.bin").is_file()
    )
    payload: dict[str, Any] = {
        "schema_version": 1,
        "source_url": URL,
        "expected_size_bytes": EXPECTED_SIZE,
        "chunk_size_bytes": chunk_size,
        "chunk_count": len(parts),
        "completed_chunk_count": completed,
        "downloaded_bytes": downloaded_bytes,
        "download_complete": completed == len(parts),
        "failed_chunk_indices": sorted(result["index"] for result in results if result["status"] == "failed"),
        "output": str(args.output.resolve()),
        "chunk_dir": str(args.chunk_dir.resolve()),
    }
    if args.assemble and payload["download_complete"]:
        payload["sha256"] = assemble(parts, args.chunk_dir, args.output)
        payload["assembled"] = True
    else:
        payload["assembled"] = args.output.is_file() and args.output.stat().st_size == EXPECTED_SIZE
    write_json_atomic(args.manifest, payload)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if not payload["failed_chunk_indices"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
