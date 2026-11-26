from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__import__("os").environ.get("DNSCA_SOURCE_ROOT", str(ROOT.parent / "DN_SCA_TUS"))).resolve()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def asset_role(path: Path) -> str:
    parts = path.relative_to(ROOT).parts
    return parts[1] if len(parts) > 1 else "asset"


def generate_asset_manifest() -> None:
    rows = []
    for path in sorted((ROOT / "assets").rglob("*")):
        if not path.is_file() or path.name == "ASSET_MANIFEST.json":
            continue
        rows.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "sha256": sha256(path),
                "size_bytes": path.stat().st_size,
                "role": asset_role(path),
                "redistribution_status": "blocked_pending_review" if path.suffix.lower() in {".swc", ".hdf5"} else "internal_release_candidate",
            }
        )
    payload = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "asset_count": len(rows),
        "assets": rows,
    }
    (ROOT / "assets" / "ASSET_MANIFEST.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def generate_source_snapshot() -> None:
    mappings = {
        "run_batch_tus.py": "legacy_runtime/run_batch_tus.py",
        "auto_tune.py": "legacy_runtime/auto_tune.py",
        "tus_mechanisms.py": "legacy_runtime/tus_mechanisms.py",
        "sonic_calibration.py": "legacy_runtime/sonic_calibration.py",
        "dentate_nucleus_20260107.hdf5": "assets/scaffolds/dentate_nucleus_20260107.hdf5",
        "dentate_nucleus_20260108SCA.hdf5": "assets/scaffolds/dentate_nucleus_20260108SCA.hdf5",
    }
    rows = []
    for source_rel, target_rel in mappings.items():
        source = SOURCE / source_rel
        target = ROOT / target_rel
        rows.append(
            {
                "source_relative_path": source_rel,
                "target_relative_path": target_rel,
                "source_exists_at_snapshot": source.is_file(),
                "source_size_bytes": source.stat().st_size if source.is_file() else None,
                "source_sha256": sha256(source) if source.is_file() else None,
                "target_sha256": sha256(target) if target.is_file() else None,
                "modified_during_portabilization": source.is_file() and target.is_file() and sha256(source) != sha256(target),
            }
        )
    payload = {
        "schema_version": 1,
        "source_workspace_record": "Original DN_SCA_TUS workspace; absolute path intentionally omitted from public artifact",
        "rows": rows,
    }
    (ROOT / "SOURCE_SNAPSHOT.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def generate_sha256sums() -> None:
    excluded = {"SHA256SUMS"}
    excluded_parts = {"dist", "build", ".git", "runs", "__pycache__", ".pytest_cache"}
    paths = [
        path for path in sorted(ROOT.rglob("*"))
        if path.is_file()
        and path.name not in excluded
        and not any(part in excluded_parts or part.endswith(".egg-info") for part in path.parts)
    ]
    lines = [f"{sha256(path)}  {path.relative_to(ROOT).as_posix()}" for path in paths]
    (ROOT / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    generate_asset_manifest()
    generate_source_snapshot()
    generate_sha256sums()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
