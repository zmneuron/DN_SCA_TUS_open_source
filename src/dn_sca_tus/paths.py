from __future__ import annotations

import os
from pathlib import Path


def package_root() -> Path:
    override = os.environ.get("DNSCA_PACKAGE_ROOT", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def assets_root() -> Path:
    return package_root() / "assets"


def models_root() -> Path:
    return package_root() / "models"


def legacy_root() -> Path:
    return package_root() / "legacy_runtime"


def registry_path() -> Path:
    return package_root() / "model_registry.yaml"

