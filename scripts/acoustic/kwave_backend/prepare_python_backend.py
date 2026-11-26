#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path


RELEASE = "v1.4.2"
BASE_URL = "https://github.com/waltsims/kspacefirstorder-unified/releases/download"


def upstream_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    source = root / "research/kwave_runtime/source/k-wave-python"
    binary_dir = source / "kwave/bin/linux"
    binary_dir.mkdir(parents=True, exist_ok=True)

    for backend in ("OMP", "CUDA"):
        binary = binary_dir / f"kspaceFirstOrder-{backend}"
        binary.write_text(
            "#!/bin/sh\n"
            'echo "Placeholder only: use backend=python, device=cpu" >&2\n'
            "exit 126\n",
            encoding="utf-8",
        )
        os.chmod(binary, 0o755)
        url = f"{BASE_URL}/{RELEASE}/kspaceFirstOrder-{backend}-linux"
        metadata = {
            "url": url,
            "version": RELEASE,
            "file_hash": upstream_md5(binary),
            "purpose": "Suppress import-time binary download; never executed by the Python CPU backend.",
        }
        (binary_dir / f"kspaceFirstOrder-{backend}_metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )

    print(binary_dir)


if __name__ == "__main__":
    main()
