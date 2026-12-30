"""Executable hash-to-source provenance registry.

Digest-shaped strings are not provenance.  This module binds an evidence hash
to a real file, verifies the file at load time, and records the allowed use of
that source.  It is intentionally separate from the transfer dataclasses so
legacy synthetic fixtures remain reproducible while non-synthetic evidence can
be checked before a calibration is admitted.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Mapping


def _digest(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    path: str
    sha256: str
    evidence_label: str
    allowed_uses: tuple[str, ...]

    def validate(self, *, base_dir: Path) -> None:
        if not self.source_id.strip() or Path(self.path).is_absolute():
            raise ValueError("source_id and relative path are required")
        if len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise ValueError(f"invalid SHA-256 for source {self.source_id}")
        if not self.evidence_label.strip() or not self.allowed_uses:
            raise ValueError(f"source {self.source_id} needs evidence label and allowed uses")
        # Evidence registries commonly live below the repository root, so a
        # relative path may legitimately contain ``..`` to reach ``docs`` or
        # ``src``.  Absolute paths remain forbidden above.  The existence and
        # digest checks below provide the binding and prevent silent fallback.
        source_path = (base_dir / self.path).resolve()
        if not source_path.is_file():
            raise FileNotFoundError(f"registered source does not exist: {self.path}")
        actual = _digest(source_path)
        if actual != self.sha256:
            raise ValueError(
                f"source hash mismatch for {self.source_id}: expected {self.sha256}, got {actual}"
            )


@dataclass(frozen=True)
class SourceHashRegistry:
    records: tuple[SourceRecord, ...]
    registry_path: Path | None = None

    @property
    def by_hash(self) -> Mapping[str, SourceRecord]:
        return {record.sha256: record for record in self.records}

    @property
    def by_id(self) -> Mapping[str, SourceRecord]:
        return {record.source_id: record for record in self.records}

    def validate(self) -> None:
        if not self.records:
            raise ValueError("source registry must contain at least one record")
        if len(self.by_hash) != len(self.records) or len(self.by_id) != len(self.records):
            raise ValueError("source registry IDs and hashes must be unique")
        base_dir = self.registry_path.parent if self.registry_path is not None else Path.cwd()
        for record in self.records:
            record.validate(base_dir=base_dir)

    def require(self, source_sha256: str, *, use: str | None = None) -> SourceRecord:
        self.validate()
        record = self.by_hash.get(source_sha256)
        if record is None:
            raise ValueError("source hash is not registered")
        if use is not None and use not in record.allowed_uses:
            raise ValueError(f"source {record.source_id} is not registered for use {use}")
        return record

    @classmethod
    def from_json(cls, path: str | Path) -> "SourceHashRegistry":
        registry_path = Path(path).resolve()
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping) or payload.get("schema") != "source-hash-registry/1":
            raise ValueError("unsupported source registry schema")
        raw_records = payload.get("records")
        if not isinstance(raw_records, list):
            raise ValueError("source registry records must be a list")
        records = tuple(
            SourceRecord(
                source_id=str(item["source_id"]),
                path=str(item["path"]),
                sha256=str(item["sha256"]),
                evidence_label=str(item["evidence_label"]),
                allowed_uses=tuple(str(value) for value in item["allowed_uses"]),
            )
            for item in raw_records
            if isinstance(item, Mapping)
        )
        if len(records) != len(raw_records):
            raise ValueError("each source registry record must be an object")
        registry = cls(records=records, registry_path=registry_path)
        registry.validate()
        return registry


def require_registered_source(
    source_sha256: str,
    registry: SourceHashRegistry | str | Path,
    *,
    use: str | None = None,
) -> SourceRecord:
    """Resolve and verify a source hash before using it as evidence."""
    resolved = registry if isinstance(registry, SourceHashRegistry) else SourceHashRegistry.from_json(registry)
    return resolved.require(source_sha256, use=use)

