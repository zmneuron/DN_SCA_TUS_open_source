import hashlib
import json
from pathlib import Path

import pytest

from dn_sca_tus.full_network.provenance_registry import SourceHashRegistry


def _write_registry(tmp_path: Path, source: Path, digest: str) -> Path:
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({
        "schema": "source-hash-registry/1",
        "records": [{
            "source_id": "evidence-1",
            "path": source.name,
            "sha256": digest,
            "evidence_label": "primary_document",
            "allowed_uses": ["audit", "parameter_trace"],
        }],
    }), encoding="utf-8")
    return registry


def test_registry_binds_hash_to_existing_file_and_use(tmp_path: Path):
    source = tmp_path / "evidence.txt"
    source.write_text("primary evidence\n", encoding="utf-8")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    registry = SourceHashRegistry.from_json(_write_registry(tmp_path, source, digest))
    record = registry.require(digest, use="parameter_trace")
    assert record.source_id == "evidence-1"


def test_registry_rejects_digest_shaped_but_unregistered_hash(tmp_path: Path):
    source = tmp_path / "evidence.txt"
    source.write_text("primary evidence\n", encoding="utf-8")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    registry = SourceHashRegistry.from_json(_write_registry(tmp_path, source, digest))
    with pytest.raises(ValueError, match="not registered"):
        registry.require("0" * 64)


def test_registry_rejects_changed_file(tmp_path: Path):
    source = tmp_path / "evidence.txt"
    source.write_text("primary evidence\n", encoding="utf-8")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    registry_path = _write_registry(tmp_path, source, digest)
    source.write_text("tampered evidence\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        SourceHashRegistry.from_json(registry_path)

