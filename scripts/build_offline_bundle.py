from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAME = "dn-sca-tus-model-v1.0.0-offline"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--internal-rc", action="store_true", help="Build a clearly marked non-public release candidate")
    parser.add_argument("--conda-pack", type=Path, help="Verified conda-pack archive to embed for offline execution")
    args = parser.parse_args()
    if not args.internal_rc:
        gate = subprocess.run([sys.executable, str(ROOT / "scripts" / "release_gate.py")], cwd=ROOT)
        if gate.returncode:
            raise RuntimeError("Public release gate failed; use --internal-rc only for a non-public review artifact")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_manifests.py")], cwd=ROOT, check=True)
    if args.conda_pack is not None:
        conda_pack = args.conda_pack.expanduser().resolve()
        if not conda_pack.is_file():
            raise FileNotFoundError(conda_pack)
        environment_dir = ROOT / "dist" / "environment"
        environment_dir.mkdir(parents=True, exist_ok=True)
        embedded_environment = environment_dir / "dn-sca-tus-conda.tar.gz"
        shutil.copy2(conda_pack, embedded_environment)
        digest = hashlib.sha256(embedded_environment.read_bytes()).hexdigest()
        (environment_dir / "CONDA_PACK_INFO.json").write_text(
            json.dumps({"path": embedded_environment.name, "sha256": digest}, indent=2) + "\n",
            encoding="utf-8",
        )
    elif args.internal_rc:
        print("WARNING: internal RC has no embedded conda-pack environment", file=sys.stderr)
    else:
        raise RuntimeError("Public offline release requires --conda-pack")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    suffix = "-internal-rc" if args.internal_rc else ""
    archive_base = dist / f"{NAME}{suffix}.tar"
    excluded = {".git", "runs", "build", "__pycache__", ".pytest_cache"}
    with tarfile.open(archive_base, "w") as archive:
        for path in sorted(ROOT.rglob("*")):
            relative = path.relative_to(ROOT)
            if any(part in excluded or part.endswith(".egg-info") for part in relative.parts):
                continue
            if relative.parts[:1] == ("dist",) and relative.parts[:2] != ("dist", "environment"):
                continue
            archive.add(path, arcname=Path(NAME) / path.relative_to(ROOT), recursive=False)
    zstd = shutil.which("zstd")
    if zstd:
        target = Path(str(archive_base) + ".zst")
        subprocess.run([zstd, "-19", "--force", str(archive_base), "-o", str(target)], check=True)
        archive_base.unlink()
    else:
        target = Path(str(archive_base) + ".gz")
        with archive_base.open("rb") as source, __import__("gzip").open(target, "wb", compresslevel=9) as output:
            shutil.copyfileobj(source, output)
        archive_base.unlink()
    archive_digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_name(target.name + ".sha256").write_text(
        f"{archive_digest}  {target.name}\n",
        encoding="utf-8",
    )
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
