from __future__ import annotations

import json
import importlib.util
import os
import shutil
from pathlib import Path

import yaml

from .assets import sha256_file
from .paths import package_root
from .runtime_compat import apply_runtime_compatibility


CONDITION_CONFIGS = {
    "normal": "models/mainline/normal.yaml",
    "normal-v2": "models/mainline/normal_v2.yaml",
    "sca": "models/mainline/sca.yaml",
}


def _portable_config(condition: str, output_path: Path, work_dir: Path, configuration_path: Path | None = None) -> Path:
    root = package_root()
    source = Path(configuration_path).resolve() if configuration_path is not None else root / CONDITION_CONFIGS[condition]
    payload = yaml.safe_load(source.read_text(encoding="utf-8"))
    payload.setdefault("storage", {})["root"] = str(output_path.resolve())
    for morphology in payload.get("morphologies", []):
        source_name = Path(str(morphology["file"])).name
        morphology["file"] = str((root / "assets" / "morphologies" / source_name).resolve())
    component_spec = importlib.util.find_spec("cerebellar_models.nest_models.build_models")
    if component_spec is None or component_spec.origin is None:
        raise RuntimeError("cerebellar_models.nest_models.build_models is required to compile scaffolds")
    payload["components"] = [component_spec.origin]
    config_path = work_dir / f"{condition}.portable.yaml"
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return config_path


def build_scaffold(condition: str, output_path: Path, *, force: bool = False, configuration_path: Path | None = None) -> dict:
    if condition not in CONDITION_CONFIGS and configuration_path is None:
        raise ValueError(f"condition must be one of {sorted(CONDITION_CONFIGS)}")
    output_path = output_path.expanduser().resolve()
    bundled = (package_root() / "assets" / "scaffolds").resolve()
    if bundled == output_path.parent or bundled in output_path.parents:
        raise ValueError("Refusing to write into bundled assets/scaffolds")
    if output_path.exists() and not force:
        raise FileExistsError(f"Output exists; pass --force to replace: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = output_path.parent / f".{output_path.stem}-build"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    config_path = _portable_config(condition, output_path, work_dir, configuration_path)
    try:
        apply_runtime_compatibility()
        from bsb import Scaffold
        from bsb.config import parse_configuration_file

        config = parse_configuration_file(str(config_path))
        scaffold = Scaffold(config, clear=True)
        scaffold.compile(clear=True, fail_fast=True)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    if not output_path.is_file():
        raise RuntimeError(f"BSB returned without producing {output_path}")
    canonical_names = {
        "normal": "dentate_nucleus_20260107.hdf5",
        "normal-v2": "dentate_nucleus_normal_v2.hdf5",
        "sca": "dentate_nucleus_20260108SCA.hdf5",
    }
    canonical = package_root() / "assets" / "scaffolds" / canonical_names.get(condition, "not_a_canonical_candidate")
    canonical_sha256 = sha256_file(canonical) if configuration_path is None and canonical.is_file() else None
    return {
        "condition": condition,
        "output": str(output_path),
        "sha256": sha256_file(output_path),
        "canonical_sha256": canonical_sha256,
        "matches_bundled_canonical": canonical_sha256 is not None and sha256_file(output_path) == canonical_sha256,
        "boundary": "A rebuilt stochastic scaffold is valid only after structural and scientific regression; successful compilation alone is insufficient.",
    }
