from __future__ import annotations

import hashlib
import json
import urllib.error
from pathlib import Path

import pytest

from dn_sca_tus.research_data import OpenDataSyncError, load_open_data_manifest, sync_open_data


def _write_manifest(
    root: Path,
    records: list[dict],
    *,
    manifest_id: str = "sync-test",
) -> Path:
    path = root / "manifest.json"
    path.write_text(
        json.dumps({"schema_version": "1.0", "manifest_id": manifest_id, "records": records}),
        encoding="utf-8",
    )
    return path


def _record(dataset_id: str, source: str, destination: str, digest: str) -> dict:
    return {
        "dataset_id": dataset_id,
        "dataset_type": "anatomy",
        "evidence_tier": "tier_c",
        "source_type": "local_file",
        "source_uri": source,
        "destination": destination,
        "expected_sha256": digest,
        "license": {
            "identifier": "CC0-1.0",
            "url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "redistribution_allowed": True,
        },
        "metadata": {"fixture_only": True},
    }


def test_local_fixture_sync_is_reproducible_and_content_deduplicated(tmp_path: Path):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    content = b"same-open-data-content\n"
    (fixtures / "one.bin").write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    manifest_path = _write_manifest(
        tmp_path,
        [
            _record("first", "fixtures/one.bin", "anatomy/first.bin", digest),
            _record("second", "fixtures/one.bin", "anatomy/second.bin", digest),
        ],
    )
    output = tmp_path / "output"

    report = sync_open_data(manifest_path, output)
    repeated = sync_open_data(manifest_path, output)

    assert [row.status for row in report.records] == ["synced", "deduplicated"]
    assert report.to_dict() == repeated.to_dict()
    assert (output / "anatomy/first.bin").read_bytes() == content
    assert (output / "anatomy/second.bin").read_bytes() == content
    assert len(list((output / ".content").iterdir())) == 1


def test_unknown_license_blocks_before_copy(tmp_path: Path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"data")
    record = _record("blocked", "source.bin", "blocked.bin", hashlib.sha256(b"data").hexdigest())
    record["license"]["identifier"] = "UNKNOWN"
    manifest_path = _write_manifest(tmp_path, [record])
    output = tmp_path / "output"

    with pytest.raises(OpenDataSyncError, match="License audit failed"):
        sync_open_data(manifest_path, output)

    assert not (output / "blocked.bin").exists()


def test_hash_failure_is_transactional_and_leaves_no_published_dataset(tmp_path: Path):
    (tmp_path / "good.bin").write_bytes(b"good")
    (tmp_path / "bad.bin").write_bytes(b"bad")
    records = [
        _record("good", "good.bin", "published/good.bin", hashlib.sha256(b"good").hexdigest()),
        _record("bad", "bad.bin", "published/bad.bin", "0" * 64),
    ]
    manifest_path = _write_manifest(tmp_path, records)
    output = tmp_path / "output"

    with pytest.raises(OpenDataSyncError, match="SHA-256 mismatch"):
        sync_open_data(manifest_path, output)

    assert not (output / "published/good.bin").exists()
    assert not (output / "published/bad.bin").exists()
    assert not (output / "sync_report.json").exists()


def test_https_source_requires_explicit_network_permission(tmp_path: Path):
    digest = hashlib.sha256(b"unused").hexdigest()
    record = _record("remote", "unused", "remote.bin", digest)
    record["source_type"] = "https"
    record["source_uri"] = "https://example.invalid/data.bin"
    manifest_path = _write_manifest(tmp_path, [record])

    with pytest.raises(OpenDataSyncError, match="Network access is disabled"):
        sync_open_data(manifest_path, tmp_path / "output")


def test_network_failure_is_fail_closed_and_transactional(tmp_path: Path, monkeypatch):
    (tmp_path / "local.bin").write_bytes(b"local")
    local = _record("local", "local.bin", "published/local.bin", hashlib.sha256(b"local").hexdigest())
    remote = _record("remote", "unused", "published/remote.bin", hashlib.sha256(b"remote").hexdigest())
    remote["source_type"] = "https"
    remote["source_uri"] = "https://example.invalid/remote.bin"
    manifest_path = _write_manifest(tmp_path, [local, remote])
    output = tmp_path / "output"

    def fail_download(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("dn_sca_tus.research_data.service.urllib.request.urlopen", fail_download)
    with pytest.raises(OpenDataSyncError, match="Download failed"):
        sync_open_data(manifest_path, output, allow_network=True)

    assert not (output / "published/local.bin").exists()
    assert not (output / "published/remote.bin").exists()
    assert not (output / "sync_report.json").exists()


def test_invalid_manifest_is_exposed_as_sync_error(tmp_path: Path):
    manifest_path = _write_manifest(tmp_path, [_record("bad", "data.bin", "../bad.bin", "0" * 64)])
    with pytest.raises(OpenDataSyncError, match="manifest validation failed"):
        load_open_data_manifest(manifest_path)


def test_bundled_fixture_manifest_hash_is_valid(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    manifest_path = root / "research/open_data/local_fixture_manifest.json"
    manifest = load_open_data_manifest(manifest_path)
    report = sync_open_data(manifest_path, tmp_path / "fixture-output")
    assert manifest.records[0].metadata["scientific_use_allowed"] is False
    assert report.status == "complete"
