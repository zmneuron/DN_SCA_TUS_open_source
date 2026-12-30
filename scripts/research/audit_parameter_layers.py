"""Audit the three normal-v2 parameter layers without changing any asset.

The repository contains two intentionally different parameter contracts:

* ``models/mainline/normal_v2_parameters.json`` belongs to the legacy
  normal-v2 benchmark/scaffold entry points.
* ``src/dn_sca_tus/full_network/backend/neural_parameters.json`` belongs to
  the reconstructed reduced full-network backend and is pinned by the
  full-network manifest.

This script checks the boundary between those contracts.  It is a provenance
audit, not a calibration or biological validation procedure.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml


GLOBAL_BOUNDARY = {
    "SCA_unspecified": True,
    "real_samples": 0,
    "animal_count": 0,
    "biological_validation": False,
    "scientific_completion": False,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def source_references(root: Path, needle: str, roots: tuple[str, ...]) -> list[str]:
    """Return source files containing *needle*, excluding generated caches."""
    hits: list[str] = []
    for rel_root in roots:
        base = root / rel_root
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if needle in text:
                hits.append(path.relative_to(root).as_posix())
    return hits


def syntax_ok(root: Path, relative_paths: list[str]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for rel in relative_paths:
        path = root / rel
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError):
            result[rel] = False
        else:
            result[rel] = True
    return result


def audit(root: Path) -> dict[str, Any]:
    legacy_cfg = root / "models/mainline/normal_v2.yaml"
    legacy_params = root / "models/mainline/normal_v2_parameters.json"
    backend_params = root / "src/dn_sca_tus/full_network/backend/neural_parameters.json"
    manifest_path = root / "src/dn_sca_tus/full_network/manifest_v2.json"
    registry_path = root / "model_registry.yaml"

    legacy_config = yaml.safe_load(legacy_cfg.read_text(encoding="utf-8"))
    legacy_payload = load_json(legacy_params)
    backend_payload = load_json(backend_params)
    manifest = load_json(manifest_path)
    registry = yaml.safe_load(registry_path.read_text(encoding="utf-8"))

    legacy_consumers = source_references(
        root,
        "models/mainline/normal_v2_parameters.json",
        ("src", "scripts", "tests"),
    )
    backend_consumers = source_references(
        root,
        "neural_parameters.json",
        ("src/dn_sca_tus/full_network", "scripts/research", "tests"),
    )
    full_network_legacy_refs = [
        rel for rel in legacy_consumers if rel.startswith("src/dn_sca_tus/full_network/")
    ]
    benchmark_backend_refs = [
        rel for rel in backend_consumers if rel.startswith("src/dn_sca_tus/benchmark/")
    ]

    normal_entries = {
        key: value
        for key, value in (registry.get("models") or registry).items()
        if isinstance(value, dict)
        and (
            "normal_v2" in key
            or "normal_v2" in str(value.get("configuration", ""))
            or "normal_v2" in str(value.get("parameters", ""))
        )
    }
    registry_contracts = {
        key: {
            "configuration": value.get("configuration"),
            "parameters": value.get("parameters"),
            "scaffold": value.get("scaffold"),
            "evidence_level": value.get("evidence_level"),
        }
        for key, value in normal_entries.items()
    }

    build_copy = root / "build/lib/dn_sca_tus/full_network/backend/neural_parameters.json"
    checks = {
        "legacy_config_exists": legacy_cfg.is_file(),
        "legacy_parameters_exists": legacy_params.is_file(),
        "backend_parameters_exists": backend_params.is_file(),
        "manifest_exists": manifest_path.is_file(),
        "legacy_schema": {
            "model_id": legacy_payload.get("model_id") == "mainline.normal_v2_candidate",
            "has_params": isinstance(legacy_payload.get("params"), dict),
            "has_bounds": isinstance(legacy_payload.get("parameter_bounds"), dict),
            "has_sources": isinstance(legacy_payload.get("sources"), list),
            "evidence_level": legacy_payload.get("evidence_level"),
        },
        "legacy_config_schema": {
            "cell_types": isinstance(legacy_config.get("cell_types"), dict),
            "storage_root": legacy_config.get("storage", {}).get("root")
            == "dentate_nucleus_normal_v2.hdf5",
        },
        "backend_schema": {
            "schema": backend_payload.get("schema") == "healthy-rung-neural/1",
            "populations": isinstance(backend_payload.get("populations"), dict),
            "scaffold_paths": isinstance(backend_payload.get("scaffold_paths"), dict),
            "new_paths": isinstance(backend_payload.get("new_paths"), dict),
        },
        "manifest_backend_hash_pin": sha256_file(backend_params)
        == manifest.get("default_parameters_sha256"),
        "legacy_and_backend_are_distinct_assets": sha256_file(legacy_params)
        != sha256_file(backend_params),
        "full_network_does_not_import_legacy_parameter_file": not full_network_legacy_refs,
        "benchmark_does_not_import_full_network_parameter_file": not benchmark_backend_refs,
        "build_copy_matches_canonical_backend": (
            not build_copy.exists() or sha256_file(build_copy) == sha256_file(backend_params)
        ),
        "registry_normal_v2_contracts_use_legacy_parameter_file": all(
            c["parameters"] == "models/mainline/normal_v2_parameters.json"
            for c in registry_contracts.values()
        ),
        "global_boundary": GLOBAL_BOUNDARY,
    }
    passed = [
        key
        for key, value in checks.items()
        if isinstance(value, bool) and value
        or isinstance(value, dict)
        and key in {"legacy_schema", "legacy_config_schema", "backend_schema"}
        and all(bool(v) for v in value.values() if isinstance(v, bool))
    ]
    failed = [
        key
        for key, value in checks.items()
        if isinstance(value, bool) and not value
        or isinstance(value, dict)
        and key in {"legacy_schema", "legacy_config_schema", "backend_schema"}
        and not all(bool(v) for v in value.values() if isinstance(v, bool))
    ]
    source_files = sorted(set(legacy_consumers + backend_consumers))
    return {
        "schema": "parameter-layer-provenance-audit/1",
        "claim_boundary": "Read-only runtime-boundary audit; no calibration and no biological validation.",
        "global_boundary": GLOBAL_BOUNDARY,
        "assets": {
            "legacy_configuration": {
                "path": legacy_cfg.relative_to(root).as_posix(),
                "sha256": sha256_file(legacy_cfg),
                "role": "legacy normal-v2 configuration and scaffold contract",
            },
            "legacy_parameters": {
                "path": legacy_params.relative_to(root).as_posix(),
                "sha256": sha256_file(legacy_params),
                "model_id": legacy_payload.get("model_id"),
                "role": "legacy normal-v2 benchmark/calibration parameters",
            },
            "full_network_parameters": {
                "path": backend_params.relative_to(root).as_posix(),
                "sha256": sha256_file(backend_params),
                "schema": backend_payload.get("schema"),
                "role": "reduced full-network backend parameters pinned by manifest",
            },
            "manifest": {
                "path": manifest_path.relative_to(root).as_posix(),
                "sha256": sha256_file(manifest_path),
                "default_parameters_sha256": manifest.get("default_parameters_sha256"),
            },
        },
        "runtime_boundaries": {
            "legacy_entrypoints": [
                "src/dn_sca_tus/benchmark/calibration.py",
                "src/dn_sca_tus/benchmark/dn_tus_nest.py",
                "src/dn_sca_tus/benchmark/physiology.py",
                "src/dn_sca_tus/benchmark/protocols.py",
                "src/dn_sca_tus/optimization/baseline.py",
            ],
            "full_network_entrypoints": [
                "src/dn_sca_tus/full_network/backend/neural.py",
                "src/dn_sca_tus/full_network/contract.py",
                "src/dn_sca_tus/full_network/runner.py",
            ],
            "legacy_parameter_consumers": legacy_consumers,
            "backend_parameter_consumers": backend_consumers,
            "full_network_legacy_references": full_network_legacy_refs,
            "benchmark_backend_references": benchmark_backend_refs,
            "registry_contracts": registry_contracts,
        },
        "checks": checks,
        "summary": {"passed": len(passed), "failed": len(failed), "failed_checks": failed},
        "syntax": syntax_ok(root, source_files),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.root.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False))
    if result["summary"]["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
