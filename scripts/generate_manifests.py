from __future__ import annotations

import hashlib
import json
import os
import subprocess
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
    manifest = ROOT / "SHA256SUMS"
    if (ROOT / ".git").exists():
        listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        names = {os.fsdecode(item) for item in listed.split(b"\0") if item}
    else:
        # Offline bundles carry the source inventory from the checkout used to build them.
        names = {line.split("  ", 1)[1] for line in manifest.read_text().splitlines()}
    lines = [f"{sha256(ROOT / name)}  {name}" for name in sorted(names - {"SHA256SUMS"})]
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    generate_asset_manifest()
    generate_source_snapshot()
    generate_sha256sums()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
