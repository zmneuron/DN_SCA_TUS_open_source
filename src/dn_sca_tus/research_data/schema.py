from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Any, Mapping
from urllib.parse import urlparse


SCHEMA_VERSION = "1.0"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
DATASET_TYPES = frozenset(
    {
        "anatomy",
        "dn-cell-response",
        "dn-emg",
        "dn-transcriptomics",
        "dn-auditory-control",
        "normal-dn-ephys",
        "dn-transcriptomics-v2",
        "ultrasound-priors",
        "sensory-controls",
    }
)
APPROVED_LICENSES = frozenset(
    {
        "CC0-1.0",
        "CC-BY-4.0",
        "CC-BY-SA-4.0",
        "ODC-BY-1.0",
        "PDDL-1.0",
    }
)


class ManifestError(ValueError):
    pass


class EvidenceTier(str, Enum):
    A = "tier_a"
    B = "tier_b"
    C = "tier_c"


class SourceType(str, Enum):
    LOCAL_FILE = "local_file"
    HTTPS = "https"


@dataclass(frozen=True)
class LicenseRecord:
    identifier: str
    url: str
    redistribution_allowed: bool

    @property
    def approved(self) -> bool:
        return self.identifier in APPROVED_LICENSES and self.redistribution_allowed


@dataclass(frozen=True)
class DatasetRecord:
    dataset_id: str
    dataset_type: str
    evidence_tier: EvidenceTier
    source_type: SourceType
    source_uri: str
    destination: PurePosixPath
    expected_sha256: str
    license: LicenseRecord
    metadata: Mapping[str, Any]


@dataclass(frozen=True)
class OpenDataManifest:
    schema_version: str
    manifest_id: str
    records: tuple[DatasetRecord, ...]


def _required_string(payload: Mapping[str, Any], key: str, context: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{context}.{key} must be a non-empty string")
    return value.strip()


def _parse_destination(value: str, context: str) -> PurePosixPath:
    destination = PurePosixPath(value)
    if destination.is_absolute() or ".." in destination.parts or value.endswith("/"):
        raise ManifestError(f"{context}.destination must be a safe relative file path")
    if not destination.parts:
        raise ManifestError(f"{context}.destination must not be empty")
    return destination


def _validate_source(source_type: SourceType, source_uri: str, context: str) -> None:
    parsed = urlparse(source_uri)
    if source_type is SourceType.HTTPS:
        if parsed.scheme != "https" or not parsed.netloc:
            raise ManifestError(f"{context}.source_uri must be an absolute HTTPS URL")
        return
    if parsed.scheme or Path(source_uri).is_absolute() or ".." in Path(source_uri).parts:
        raise ManifestError(f"{context}.source_uri must be a safe manifest-relative path")


def _parse_record(payload: Mapping[str, Any], index: int) -> DatasetRecord:
    context = f"records[{index}]"
    dataset_id = _required_string(payload, "dataset_id", context)
    dataset_type = _required_string(payload, "dataset_type", context)
    if dataset_type not in DATASET_TYPES:
        raise ManifestError(f"{context}.dataset_type is unsupported: {dataset_type}")
    try:
        evidence_tier = EvidenceTier(_required_string(payload, "evidence_tier", context))
    except ValueError as exc:
        raise ManifestError(f"{context}.evidence_tier must be tier_a, tier_b, or tier_c") from exc
    try:
        source_type = SourceType(_required_string(payload, "source_type", context))
    except ValueError as exc:
        raise ManifestError(f"{context}.source_type must be local_file or https") from exc
    source_uri = _required_string(payload, "source_uri", context)
    _validate_source(source_type, source_uri, context)
    destination = _parse_destination(_required_string(payload, "destination", context), context)
    expected_sha256 = _required_string(payload, "expected_sha256", context).lower()
    if not SHA256_PATTERN.fullmatch(expected_sha256):
        raise ManifestError(f"{context}.expected_sha256 must be 64 lowercase hex characters")

    license_payload = payload.get("license")
    if not isinstance(license_payload, Mapping):
        raise ManifestError(f"{context}.license must be an object")
    license_record = LicenseRecord(
        identifier=_required_string(license_payload, "identifier", f"{context}.license"),
        url=_required_string(license_payload, "url", f"{context}.license"),
        redistribution_allowed=license_payload.get("redistribution_allowed") is True,
    )
    license_url = urlparse(license_record.url)
    if license_url.scheme != "https" or not license_url.netloc:
        raise ManifestError(f"{context}.license.url must be an absolute HTTPS URL")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, Mapping):
        raise ManifestError(f"{context}.metadata must be an object")
    if evidence_tier is EvidenceTier.A:
        required = {"cell_type", "identity_method", "acoustic_parameters", "response_windows"}
        missing = sorted(required.difference(metadata))
        if missing:
            raise ManifestError(f"{context} tier_a metadata is missing: {', '.join(missing)}")

    return DatasetRecord(
        dataset_id=dataset_id,
        dataset_type=dataset_type,
        evidence_tier=evidence_tier,
        source_type=source_type,
        source_uri=source_uri,
        destination=destination,
        expected_sha256=expected_sha256,
        license=license_record,
        metadata=dict(metadata),
    )


def parse_open_data_manifest(payload: Mapping[str, Any]) -> OpenDataManifest:
    schema_version = _required_string(payload, "schema_version", "manifest")
    if schema_version != SCHEMA_VERSION:
        raise ManifestError(f"Unsupported schema_version: {schema_version}")
    manifest_id = _required_string(payload, "manifest_id", "manifest")
    raw_records = payload.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        raise ManifestError("manifest.records must be a non-empty list")
    records = tuple(_parse_record(record, index) for index, record in enumerate(raw_records))
    dataset_ids = [record.dataset_id for record in records]
    if len(dataset_ids) != len(set(dataset_ids)):
        raise ManifestError("manifest.records contains duplicate dataset_id values")
    destinations = [str(record.destination) for record in records]
    if len(destinations) != len(set(destinations)):
        raise ManifestError("manifest.records contains duplicate destination values")
    return OpenDataManifest(schema_version=schema_version, manifest_id=manifest_id, records=records)
