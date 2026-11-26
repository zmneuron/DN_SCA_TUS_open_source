from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import BinaryIO

from dn_sca_tus.assets import sha256_file

from .schema import DatasetRecord, ManifestError, OpenDataManifest, SourceType, parse_open_data_manifest


DEFAULT_MAX_BYTES = 5 * 1024 * 1024 * 1024


class OpenDataSyncError(RuntimeError):
    pass


@dataclass(frozen=True)
class SyncRecord:
    dataset_id: str
    destination: str
    sha256: str
    evidence_tier: str
    license_identifier: str
    status: str
    duplicate_of: str | None


@dataclass(frozen=True)
class SyncReport:
    schema_version: str
    manifest_id: str
    status: str
    records: tuple[SyncRecord, ...]

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "manifest_id": self.manifest_id,
            "status": self.status,
            "records": [asdict(record) for record in self.records],
        }


def load_open_data_manifest(path: str | Path) -> OpenDataManifest:
    manifest_path = Path(path).resolve()
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise OpenDataSyncError(f"Cannot read open-data manifest: {manifest_path}") from exc
    if not isinstance(payload, dict):
        raise OpenDataSyncError("Open-data manifest root must be an object")
    try:
        return parse_open_data_manifest(payload)
    except ManifestError as exc:
        raise OpenDataSyncError(f"Open-data manifest validation failed: {exc}") from exc


def audit_open_data_manifest(manifest: OpenDataManifest) -> dict:
    records = []
    for record in manifest.records:
        records.append(
            {
                "dataset_id": record.dataset_id,
                "dataset_type": record.dataset_type,
                "evidence_tier": record.evidence_tier.value,
                "license_identifier": record.license.identifier,
                "license_approved": record.license.approved,
                "expected_sha256": record.expected_sha256,
            }
        )
    return {
        "schema_version": manifest.schema_version,
        "manifest_id": manifest.manifest_id,
        "status": "approved" if all(record.license.approved for record in manifest.records) else "blocked",
        "records": records,
    }


def _copy_limited(source: BinaryIO, destination: BinaryIO, max_bytes: int) -> None:
    copied = 0
    while True:
        chunk = source.read(1024 * 1024)
        if not chunk:
            break
        copied += len(chunk)
        if copied > max_bytes:
            raise OpenDataSyncError(f"Source exceeds configured maximum size of {max_bytes} bytes")
        destination.write(chunk)


def _fetch_to_path(
    record: DatasetRecord,
    manifest_dir: Path,
    target: Path,
    allow_network: bool,
    timeout_seconds: float,
    max_bytes: int,
) -> None:
    if record.source_type is SourceType.LOCAL_FILE:
        source = (manifest_dir / record.source_uri).resolve()
        try:
            source.relative_to(manifest_dir)
        except ValueError as exc:
            raise OpenDataSyncError(f"Local source escapes manifest directory: {record.dataset_id}") from exc
        if not source.is_file():
            raise OpenDataSyncError(f"Local source is missing: {source}")
        with source.open("rb") as source_handle, target.open("wb") as target_handle:
            _copy_limited(source_handle, target_handle, max_bytes)
        return

    if not allow_network:
        raise OpenDataSyncError(
            f"Network access is disabled for dataset {record.dataset_id}; rerun with allow_network=True"
        )
    request = urllib.request.Request(
        record.source_uri,
        headers={"User-Agent": "dn-sca-tus-open-data-sync/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            with target.open("wb") as target_handle:
                _copy_limited(response, target_handle, max_bytes)
    except (OSError, urllib.error.URLError) as exc:
        raise OpenDataSyncError(f"Download failed for dataset {record.dataset_id}") from exc


def _atomic_link_or_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        os.link(source, temporary)
    except OSError:
        shutil.copy2(source, temporary)
    os.replace(temporary, destination)


def sync_open_data(
    manifest_path: str | Path,
    output_dir: str | Path,
    *,
    allow_network: bool = False,
    timeout_seconds: float = 30.0,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> SyncReport:
    manifest_file = Path(manifest_path).resolve()
    manifest = load_open_data_manifest(manifest_file)
    audit = audit_open_data_manifest(manifest)
    if audit["status"] != "approved":
        blocked = [row["dataset_id"] for row in audit["records"] if not row["license_approved"]]
        raise OpenDataSyncError(f"License audit failed for: {', '.join(blocked)}")
    if timeout_seconds <= 0 or max_bytes <= 0:
        raise OpenDataSyncError("timeout_seconds and max_bytes must be positive")

    output_root = Path(output_dir).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    content_store = output_root / ".content"
    content_store.mkdir(parents=True, exist_ok=True)
    records: list[SyncRecord] = []
    first_dataset_by_hash: dict[str, str] = {}
    staging_root = Path(tempfile.mkdtemp(prefix=".sync-staging-", dir=output_root))
    try:
        for record in manifest.records:
            destination = (output_root / record.destination).resolve()
            try:
                destination.relative_to(output_root)
            except ValueError as exc:
                raise OpenDataSyncError(f"Destination escapes output directory: {record.dataset_id}") from exc

            content_path = content_store / record.expected_sha256
            duplicate_of = first_dataset_by_hash.get(record.expected_sha256)
            if content_path.is_file() and sha256_file(content_path) != record.expected_sha256:
                raise OpenDataSyncError(f"Content-store hash mismatch: {content_path}")
            if not content_path.is_file():
                file_descriptor, temporary_name = tempfile.mkstemp(prefix="download-", dir=content_store)
                os.close(file_descriptor)
                temporary_path = Path(temporary_name)
                try:
                    _fetch_to_path(
                        record,
                        manifest_file.parent,
                        temporary_path,
                        allow_network,
                        timeout_seconds,
                        max_bytes,
                    )
                    observed_sha256 = sha256_file(temporary_path)
                    if observed_sha256 != record.expected_sha256:
                        raise OpenDataSyncError(
                            f"SHA-256 mismatch for {record.dataset_id}: "
                            f"expected {record.expected_sha256}, observed {observed_sha256}"
                        )
                    os.replace(temporary_path, content_path)
                finally:
                    temporary_path.unlink(missing_ok=True)
            staged_destination = staging_root / record.destination
            _atomic_link_or_copy(content_path, staged_destination)
            first_dataset_by_hash.setdefault(record.expected_sha256, record.dataset_id)
            records.append(
                SyncRecord(
                    dataset_id=record.dataset_id,
                    destination=str(record.destination),
                    sha256=record.expected_sha256,
                    evidence_tier=record.evidence_tier.value,
                    license_identifier=record.license.identifier,
                    status="deduplicated" if duplicate_of else "synced",
                    duplicate_of=duplicate_of,
                )
            )

        for record in manifest.records:
            staged_destination = staging_root / record.destination
            final_destination = output_root / record.destination
            _atomic_link_or_copy(staged_destination, final_destination)
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)

    report = SyncReport(
        schema_version=manifest.schema_version,
        manifest_id=manifest.manifest_id,
        status="complete",
        records=tuple(records),
    )
    report_path = output_root / "sync_report.json"
    report_path.write_text(json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
