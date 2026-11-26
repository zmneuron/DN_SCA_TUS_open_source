from pathlib import Path


def test_sha256_manifest_excludes_generated_artifacts():
    root = Path(__file__).resolve().parents[2]
    entries = [line.split("  ", 1)[1] for line in (root / "SHA256SUMS").read_text().splitlines()]
    for entry in entries:
        parts = Path(entry).parts
        assert parts[0] not in {"dist", "build", "runs", "results", "outputs", ".mamba", ".micromamba", ".local"}
        assert not any(part in {".git", "__pycache__", ".pytest_cache"} or part.endswith(".egg-info")
                       for part in parts)
    # Frozen research reanalyses retain their historical runs/ subdirectory.
    assert all((root / entry).is_file() for entry in entries)
