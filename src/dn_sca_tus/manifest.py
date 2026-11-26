from __future__ import annotations

import importlib.metadata
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .assets import sha256_file
from .config import RunSpec


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def software_versions() -> dict[str, str]:
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for package in ("dn-sca-tus-model", "numpy", "h5py", "bsb", "bsb-nest", "NESTML"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not-installed"
    try:
        import nest

        versions["nest"] = str(getattr(nest, "__version__", "installed"))
    except Exception:
        versions["nest"] = "not-importable"
    return versions


def initialize_run_directory(spec: RunSpec, run_id: str) -> Path:
    run_dir = spec.output_dir.expanduser().resolve() / run_id
    if run_dir.exists() and any(run_dir.iterdir()):
        raise FileExistsError(f"Run directory already exists and is non-empty: {run_dir}")
    for name in ("data", "metrics", "figures", "logs"):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    (run_dir / "resolved_config.yaml").write_text(
        yaml.safe_dump(spec.to_dict(), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    (run_dir / "software_versions.json").write_text(
        json.dumps(software_versions(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return run_dir


def finalize_provenance(run_dir: Path, *, model_id: str, status: str, inputs: list[Path]) -> dict:
    output_hashes = {
        str(path.relative_to(run_dir)): sha256_file(path)
        for path in sorted(run_dir.rglob("*"))
        if path.is_file() and path.name != "provenance.json"
    }
    payload = {
        "model_id": model_id,
        "status": status,
        "completed_at_utc": utc_now(),
        "input_hashes": {str(path): sha256_file(path) for path in inputs if path.is_file()},
        "output_hashes": output_hashes,
    }
    (run_dir / "provenance.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload

