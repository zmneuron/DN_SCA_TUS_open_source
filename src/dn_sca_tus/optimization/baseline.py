from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Iterable, Mapping

from ..assets import sha256_file
from ..paths import package_root


DEFAULT_NORMAL_V2_PATHS = (
    Path("models/mainline/normal_v2.yaml"),
    Path("models/mainline/normal_v2_parameters.json"),
    Path("models/mainline/normal_v2_benchmarks.yaml"),
    Path("assets/scaffolds/dentate_nucleus_normal_v2.hdf5"),
)


class BaselineMutationError(RuntimeError):
    pass


@dataclass(frozen=True)
class NormalV2Snapshot:
    root: Path
    file_hashes: Mapping[str, str]
    combined_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "file_hashes", MappingProxyType(dict(self.file_hashes)))

    def verify(self) -> None:
        changed: list[str] = []
        for relative_path, expected_hash in self.file_hashes.items():
            path = self.root / relative_path
            if not path.is_file() or sha256_file(path) != expected_hash:
                changed.append(relative_path)
        if changed:
            raise BaselineMutationError(
                "Frozen normal V2 baseline changed during optimization: " + ", ".join(changed)
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "asset_type": "normal_v2_frozen_snapshot",
            "root": str(self.root),
            "combined_sha256": self.combined_sha256,
            "file_hashes": dict(self.file_hashes),
        }


def capture_normal_v2_snapshot(
    *,
    root: Path | None = None,
    relative_paths: Iterable[Path | str] = DEFAULT_NORMAL_V2_PATHS,
) -> NormalV2Snapshot:
    resolved_root = (root or package_root()).expanduser().resolve()
    hashes: dict[str, str] = {}
    for relative in relative_paths:
        relative_path = Path(relative)
        path = resolved_root / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"Normal V2 baseline asset is missing: {path}")
        hashes[relative_path.as_posix()] = sha256_file(path)
    digest = hashlib.sha256()
    for relative_path, file_hash in sorted(hashes.items()):
        digest.update(relative_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return NormalV2Snapshot(
        root=resolved_root,
        file_hashes=hashes,
        combined_sha256=digest.hexdigest(),
    )
