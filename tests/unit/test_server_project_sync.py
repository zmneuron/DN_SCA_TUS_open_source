import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


def load_script(name):
    path = Path(__file__).resolve().parents[2] / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sync(tmp_path, monkeypatch):
    # The service sets Git environment variables. Keep them scoped to each test.
    for k in ("GIT_TERMINAL_PROMPT", "GH_PROMPT_DISABLED", "GIT_LITERAL_PATHSPECS",
              "GIT_HTTP_LOW_SPEED_LIMIT", "GIT_HTTP_LOW_SPEED_TIME"):
        monkeypatch.setenv(k, os.environ.get(k, ""))
    sync = load_script("server_sync")
    monkeypatch.chdir(tmp_path)
    sync.git("init", "-q", "-b", "main")
    sync.git("config", "user.name", "sync test")
    sync.git("config", "user.email", "test@example.invalid")
    Path("tracked.txt").write_text("first\n")
    Path("other.txt").write_text("old\n")
    Path("SHA256SUMS").write_text("".join(
        sync.checksum(n) + "  " + n + "\n" for n in ("other.txt", "tracked.txt")))
    sync.git("add", ".")
    sync.git("commit", "-qm", "snapshot")
    return sync


def test_publish_preserves_unrelated_user_staging_and_uses_indexed_bytes(sync):
    Path("other.txt").write_text("manually staged\n")
    sync.git("add", "other.txt")
    Path("other.txt").write_text("later unstaged change\n")
    Path("tracked.txt").write_text("saved\n")
    Path("new file.txt").write_text("addition\n")
    changes = {"tracked.txt", "new file.txt"}
    sync.check_source(changes, set(), sync.git("rev-parse", "HEAD").decode().strip(),
                      {n: sync.stamp(n) for n in changes}, set())
    assert sync.git("show", "HEAD:tracked.txt") == b"saved\n"
    assert sync.git("show", "HEAD:other.txt") == b"old\n"
    assert sync.git("show", ":other.txt") == b"manually staged\n"
    assert Path("other.txt").read_text() == "later unstaged change\n"
    manifest = sync.git("show", "HEAD:SHA256SUMS")
    assert hashlib.sha256(b"old\n").hexdigest().encode() + b"  other.txt" in manifest
    assert sync.git("show", "HEAD:new file.txt") == b"addition\n"


def test_changed_files_retry_while_user_commits_refresh_source_hashes(sync):
    head = sync.git("rev-parse", "HEAD").decode().strip()
    first = sync.stamp("tracked.txt")
    Path("tracked.txt").write_text("just changed\n")
    sync.check_source({"tracked.txt"}, set(), head, {"tracked.txt": first}, set())
    assert sync.git("rev-parse", "HEAD").decode().strip() == head
    sync.git("commit", "-qam", "manual change")
    manual = sync.git("rev-parse", "HEAD").decode().strip()
    sync.check_source(set(), set(), manual, {}, {"tracked.txt"})
    assert sync.checksum("tracked.txt") in Path("SHA256SUMS").read_text()
    assert sync.git("status", "--porcelain") == b""


def test_oversize_migration_keeps_working_bytes(sync):
    head = sync.git("rev-parse", "HEAD").decode().strip()
    sync.check_source({"tracked.txt"}, {"tracked.txt"}, head, {"tracked.txt": sync.stamp("tracked.txt")}, set())
    assert sync.git("ls-files", "tracked.txt") == b""
    assert Path("tracked.txt").read_text() == "first\n"
    assert "tracked.txt" not in Path("SHA256SUMS").read_text()


def test_archive_discovery_and_retry_publish_the_index_only_after_upload(sync, tmp_path, monkeypatch):
    Path(".gitignore").write_text("# archive-begin\n/outputs/\n# archive-end\n.env\n")
    Path("outputs").mkdir()
    p = "outputs/log.csv"
    Path(p).write_text("n,rate\n")
    Path("outputs/.env").write_text("example\n")
    Path("data").mkdir()
    sync.BASE.write_text("archive\tbytes\tsha256\tpath\n")
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setattr(sync, "STATE", state)
    monkeypatch.setattr(sync, "stable", lambda s: True)
    assert sync.archive_paths({}, {"files": {}}) == [p]

    def offline(*args):
        raise OSError("offline")
    monkeypatch.setattr(sync, "upload_bundle", offline)
    with pytest.raises(OSError):
        sync.sync_data()
    assert not sync.LIVE.exists()
    monkeypatch.setattr(sync, "upload_bundle", lambda *args: ("data-update-test", {"part": "checksum"}))
    sync.sync_data()
    assert json.loads(sync.LIVE.read_bytes())["files"][p]["sha256"] == sync.checksum(p)
    monkeypatch.setattr(sync, "upload_bundle", offline)
    sync.sync_data()
    Path(p).unlink()
    sync.sync_data()
    assert json.loads(sync.LIVE.read_bytes())["files"][p] is None


def test_corrupt_part_is_rejected_before_writing_destination(tmp_path):
    restore = load_script("restore_project_data")
    part = tmp_path / "sample.tar.zst.part-000"
    part.write_bytes(b"damaged")
    dest = tmp_path / "destination"
    with pytest.raises(ValueError, match="Part verification failed"):
        restore.extract("tag", {part.name: "0" * 64}, {"p": ({}, dest)}, tmp_path, False)
    assert not dest.exists()
