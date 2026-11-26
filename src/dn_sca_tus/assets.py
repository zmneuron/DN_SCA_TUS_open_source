from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .paths import package_root


@dataclass(frozen=True)
class AssetCheck:
    path: str
    exists: bool
    hash_matches: bool
    expected_sha256: str
    observed_sha256: str | None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_asset_manifest() -> dict:
    path = package_root() / "assets" / "ASSET_MANIFEST.json"
    return json.loads(path.read_text(encoding="utf-8"))


def verify_assets() -> list[AssetCheck]:
    root = package_root()
    checks: list[AssetCheck] = []
    for row in load_asset_manifest().get("assets", []):
        rel = str(row["path"])
        expected = str(row["sha256"])
        path = root / rel
        observed = sha256_file(path) if path.is_file() else None
        checks.append(
            AssetCheck(
                path=rel,
                exists=path.is_file(),
                hash_matches=observed == expected,
                expected_sha256=expected,
                observed_sha256=observed,
            )
        )
    return checks


def require_assets_valid() -> None:
    failed = [row for row in verify_assets() if not row.exists or not row.hash_matches]
    if failed:
        details = ", ".join(f"{row.path}:exists={row.exists}:hash={row.hash_matches}" for row in failed)
        raise RuntimeError(f"Asset verification failed: {details}")

