from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

from .assets import sha256_file
from .paths import package_root


class PreregistrationError(ValueError):
    pass


def verify_preregistration_freeze(path: Path | str) -> dict:
    manifest_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PreregistrationError(
            f"Cannot read DN-TUS preregistration freeze: {manifest_path}"
        ) from exc
    if not isinstance(payload, Mapping) or int(payload.get("schema_version", 0)) != 1:
        raise PreregistrationError("Preregistration freeze must be a schema_version 1 object")
    assets = payload.get("assets")
    if not isinstance(assets, list) or not assets:
        raise PreregistrationError("Preregistration freeze requires a non-empty assets list")
    root = package_root()
    checks = []
    for index, row in enumerate(assets):
        if not isinstance(row, Mapping):
            raise PreregistrationError(f"assets[{index}] must be an object")
        relative_path = row.get("path")
        expected = row.get("sha256")
        if not isinstance(relative_path, str) or not relative_path:
            raise PreregistrationError(f"assets[{index}].path must be non-empty")
        if not isinstance(expected, str) or len(expected) != 64:
            raise PreregistrationError(f"assets[{index}].sha256 must be a SHA-256 digest")
        asset_path = root / relative_path
        observed = sha256_file(asset_path) if asset_path.is_file() else None
        checks.append(
            {
                "path": relative_path,
                "exists": asset_path.is_file(),
                "expected_sha256": expected,
                "observed_sha256": observed,
                "hash_matches": observed == expected,
            }
        )
    passed = all(check["exists"] and check["hash_matches"] for check in checks)
    return {
        "schema_version": 1,
        "preregistration_id": payload.get("preregistration_id"),
        "status": "passed" if passed else "failed_frozen_asset_drift",
        "passed": passed,
        "checks": checks,
        "claim_boundary": (
            "Freeze verification detects asset drift only and does not establish biological validity."
        ),
    }
