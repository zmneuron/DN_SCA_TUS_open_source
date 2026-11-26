from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path


_SESSION_ID = os.environ.get("DNSCA_SESSION_ID", "").strip() or f"dnsca-{uuid.uuid4().hex[:12]}"


def current_session_id() -> str:
    return _SESSION_ID


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def append_manifest_entry(*, module: str, stage: str, inputs, outputs, parameters=None, notes=None):
    target = os.environ.get("DNSCA_LEGACY_MANIFEST", "").strip()
    if not target:
        return None
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "session_id": current_session_id(),
        "module": module,
        "stage": stage,
        "inputs": [{"path": str(item), "sha256": _sha256(Path(item))} for item in inputs],
        "outputs": [{"path": str(item), "sha256": _sha256(Path(item))} for item in outputs],
        "parameters": parameters or {},
        "notes": notes or {},
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return payload


def initialize_manifest(overwrite: bool = False):
    target = os.environ.get("DNSCA_LEGACY_MANIFEST", "").strip()
    if target and overwrite:
        Path(target).write_text("", encoding="utf-8")
    return current_session_id()


def list_files_recursive(path):
    root = Path(path)
    return [str(item) for item in sorted(root.rglob("*")) if item.is_file()]

