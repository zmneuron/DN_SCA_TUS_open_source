#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path


USER_AGENT = "DN-SCA-TUS-open-data-audit/1.0"
DRYAD_API = "https://datadryad.org/api/v2"
DANDI_API = "https://api.dandiarchive.org/api"
API_CACHE_ROOT = Path("research/open_data_v3/api_cache")


@dataclass(frozen=True)
class FileSpec:
    relative_path: str
    url: str
    size: int | None = None
    sha256: str | None = None
    md5: str | None = None


def request_json(url: str, retries: int = 5) -> dict:
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=300) as response:
                return json.load(response)
        except (TimeoutError, OSError, http.client.HTTPException, urllib.error.URLError):
            if attempt + 1 == retries:
                raise
            time.sleep(2**attempt)
    raise RuntimeError(f"Unable to retrieve JSON: {url}")


def file_digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(spec: FileSpec, root: Path) -> dict:
    destination = root / spec.relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        observed_sha256 = file_digest(destination, "sha256")
        if spec.sha256 is None or observed_sha256 == spec.sha256:
            if spec.size is None or destination.stat().st_size == spec.size:
                return {
                    "path": spec.relative_path,
                    "size": destination.stat().st_size,
                    "sha256": observed_sha256,
                    "status": "existing_verified",
                    "source_url": spec.url,
                }
    partial = destination.with_name(f".{destination.name}.part")
    for attempt in range(6):
        current_size = partial.stat().st_size if partial.exists() else 0
        if spec.size is not None and current_size > spec.size:
            partial.unlink()
            current_size = 0
        headers = {"User-Agent": USER_AGENT}
        if current_size:
            headers["Range"] = f"bytes={current_size}-"
        request = urllib.request.Request(spec.url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                resumed = current_size > 0 and response.status == 206
                mode = "ab" if resumed else "wb"
                with partial.open(mode) as handle:
                    shutil.copyfileobj(response, handle, length=1024 * 1024)
            break
        except (TimeoutError, OSError, http.client.HTTPException, urllib.error.URLError):
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    if spec.size is not None and partial.stat().st_size != spec.size:
        raise RuntimeError(
            f"Size mismatch for {spec.relative_path}: {partial.stat().st_size} != {spec.size}"
        )
    observed_sha256 = file_digest(partial, "sha256")
    if spec.sha256 is not None and observed_sha256 != spec.sha256:
        raise RuntimeError(f"SHA-256 mismatch for {spec.relative_path}")
    if spec.md5 is not None and file_digest(partial, "md5") != spec.md5:
        raise RuntimeError(f"MD5 mismatch for {spec.relative_path}")
    partial.replace(destination)
    os.chmod(destination, 0o444)
    return {
        "path": spec.relative_path,
        "size": destination.stat().st_size,
        "sha256": observed_sha256,
        "status": "downloaded_verified",
        "source_url": spec.url,
    }


def dryad_specs(doi: str) -> tuple[dict, list[FileSpec]]:
    encoded = urllib.parse.quote(f"doi:{doi}", safe="")
    dataset = request_json(f"{DRYAD_API}/datasets/{encoded}")
    version_url = "https://datadryad.org" + dataset["_links"]["stash:version"]["href"]
    files = request_json(version_url + "/files")
    specs = []
    for row in files.get("_embedded", {}).get("stash:files", []):
        digest = str(row.get("digest", ""))
        specs.append(
            FileSpec(
                relative_path=str(row["path"]),
                url="https://datadryad.org"
                + row["_links"]["stash:download"]["href"],
                size=int(row["size"]),
                sha256=digest if len(digest) == 64 else None,
                md5=digest if len(digest) == 32 else None,
            )
        )
    metadata = {
        "repository": "Dryad",
        "identifier": dataset["identifier"],
        "title": dataset["title"],
        "license": dataset["license"],
        "publication_date": dataset["publicationDate"],
        "related_works": dataset.get("relatedWorks", []),
        "storage_size": dataset.get("storageSize"),
    }
    return metadata, specs


def dandi_specs(identifier: str, version: str) -> tuple[dict, list[FileSpec]]:
    cache_path = API_CACHE_ROOT / f"dandi-{identifier}-{version.replace('.', '_')}.json"
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        return cached["metadata"], [FileSpec(**row) for row in cached["specs"]]
    version_url = f"{DANDI_API}/dandisets/{identifier}/versions/{version}/"
    dataset = request_json(version_url)
    page_url = version_url + "assets/?page_size=200"
    rows = []
    while page_url:
        page = request_json(page_url)
        rows.extend(page.get("results", []))
        page_url = page.get("next")
    def asset_spec(row: dict) -> FileSpec:
        detail = request_json(f"{DANDI_API}/assets/{row['asset_id']}/")
        return FileSpec(
            relative_path=str(row["path"]),
            url=str(detail["contentUrl"][-1]),
            size=int(row["size"]),
            sha256=str(detail["digest"]["dandi:sha2-256"]),
        )
    with ThreadPoolExecutor(max_workers=8) as executor:
        specs = list(executor.map(asset_spec, rows))
    metadata = {
        "repository": "DANDI",
        "identifier": dataset["identifier"],
        "version": dataset["version"],
        "doi": dataset.get("doi"),
        "title": dataset["name"],
        "license": dataset["license"],
        "access": dataset["access"],
        "description": dataset["description"],
        "asset_count": len(specs),
        "storage_size": sum(spec.size or 0 for spec in specs),
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps(
            {
                "metadata": metadata,
                "specs": [spec.__dict__ for spec in specs],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return metadata, specs


def static_specs(dataset: str) -> tuple[dict, list[FileSpec]]:
    if dataset == "geo-gse184385-counts":
        return (
            {
                "repository": "NCBI GEO",
                "identifier": "GSE184385",
                "title": "Mouse cerebellar nuclei VGLUT2 transcriptomic count matrix",
                "license": "NCBI GEO public repository terms; downstream article rights unchanged",
                "evidence_use": "DN excitatory cell identity and channel-expression prior only",
            },
            [
                FileSpec(
                    relative_path="GSE184385_rnacountsmatrix_vglut2_allgenes.csv.gz",
                    url=(
                        "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE184nnn/GSE184385/"
                        "suppl/GSE184385_rnacountsmatrix_vglut2_allgenes.csv.gz"
                    ),
                )
            ],
        )
    if dataset == "dryad-macaque-dentate-readme":
        return dryad_specs("10.5061/dryad.1rn8pk14s")
    raise ValueError(f"Unknown static dataset: {dataset}")


def resolve_dataset(dataset: str) -> tuple[dict, list[FileSpec]]:
    if dataset == "dryad-rat-dcn-synchrony":
        return dryad_specs("10.5061/dryad.61pt552")
    if dataset == "dryad-obus":
        return dryad_specs("10.5061/dryad.zgmsbccr0")
    if dataset == "dandi-000173-tfus-s1":
        return dandi_specs("000173", "0.220927.0404")
    if dataset == "dandi-000955-tfus-camkii-s1":
        return dandi_specs("000955", "draft")
    if dataset == "dandi-001200-tfus-camkii-pv-s1-pom":
        return dandi_specs("001200", "draft")
    if dataset == "dandi-000945-awake-s1-tfus":
        return dandi_specs("000945", "0.250829.1250")
    if dataset == "dandi-001199-s1-pom-tfus":
        return dandi_specs("001199", "0.250829.1250")
    metadata, specs = static_specs(dataset)
    if dataset == "dryad-macaque-dentate-readme":
        specs = [spec for spec in specs if spec.relative_path == "README.md"]
        metadata["download_scope"] = "README only; 3.75 GB MAT archive deferred"
    return metadata, specs


def fetch_dataset(dataset: str, raw_root: Path, manifest_root: Path, workers: int) -> dict:
    metadata, specs = resolve_dataset(dataset)
    dataset_root = raw_root / dataset
    dataset_root.mkdir(parents=True, exist_ok=True)
    manifest_root.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_root / f"{dataset}.json"
    results = []

    def write_manifest(status: str) -> dict:
        ordered = sorted(results, key=lambda row: row["path"])
        manifest = {
            "schema_version": 1,
            "dataset_id": dataset,
            "status": status,
            "metadata": metadata,
            "download_root": str(dataset_root),
            "expected_file_count": len(specs),
            "file_count": len(ordered),
            "downloaded_size": sum(row["size"] for row in ordered),
            "files": ordered,
        }
        temporary = manifest_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(manifest_path)
        return manifest

    write_manifest("downloading_partial")
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {executor.submit(download_file, spec, dataset_root): spec for spec in specs}
        for future in as_completed(futures):
            results.append(future.result())
            write_manifest("downloading_partial")
    return write_manifest("completed")


def main() -> int:
    datasets = (
        "dryad-rat-dcn-synchrony",
        "dryad-obus",
        "dandi-000173-tfus-s1",
        "dandi-000955-tfus-camkii-s1",
        "dandi-001200-tfus-camkii-pv-s1-pom",
        "dandi-000945-awake-s1-tfus",
        "dandi-001199-s1-pom-tfus",
        "geo-gse184385-counts",
        "dryad-macaque-dentate-readme",
    )
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=("all", *datasets), default="all")
    parser.add_argument("--raw-root", type=Path, default=Path("research/open_data_v3/raw"))
    parser.add_argument(
        "--manifest-root",
        type=Path,
        default=Path("research/open_data_v3/manifests"),
    )
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    selected = datasets if args.dataset == "all" else (args.dataset,)
    reports = [
        fetch_dataset(
            dataset,
            args.raw_root.expanduser().resolve(),
            args.manifest_root.expanduser().resolve(),
            args.workers,
        )
        for dataset in selected
    ]
    print(
        json.dumps(
            {
                "status": "completed",
                "datasets": [report["dataset_id"] for report in reports],
                "total_files": sum(report["file_count"] for report in reports),
                "total_bytes": sum(report["downloaded_size"] for report in reports),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
