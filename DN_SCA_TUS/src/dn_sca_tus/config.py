from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    payload = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"configuration must be a mapping: {source}")
    payload["_path"] = str(source)
    return payload


def resolve_relative(base: str | Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else Path(base).resolve().parent / path
