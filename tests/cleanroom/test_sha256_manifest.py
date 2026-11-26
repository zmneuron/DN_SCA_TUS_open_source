from pathlib import Path


def test_sha256_manifest_excludes_generated_artifacts():
    root = Path(__file__).resolve().parents[2]
    entries = [line.split("  ", 1)[1] for line in (root / "SHA256SUMS").read_text().splitlines()]
    assert not any(
        part in {"dist", "build", ".git", "runs", "__pycache__", ".pytest_cache"}
        or part.endswith(".egg-info")
        for entry in entries
        for part in Path(entry).parts
    )
