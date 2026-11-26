"""Content-based run identity; analysis revisions are deliberately independent."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..assets import sha256_file
from ..manifest import software_versions
from ..paths import package_root


def execution_identity(config: dict, inputs: list[Path], module: Path) -> dict:
    root = package_root()
    omitted = {"output_dir_tus", "output_dir_basal", "output_filename_tus", "output_filename_basal",
               "search_pattern", "selected_hdf5", "module_name"}
    def normalize(value):
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in sorted(value.items()) if key not in omitted}
        if isinstance(value, (tuple, list)):
            return [normalize(item) for item in value]
        if isinstance(value, str) and len(value) < 2048:
            path = Path(value)
            if path.is_absolute() and path.is_file():
                return {"content_sha256": sha256_file(path)}
        return value
    code = list((root / "legacy_runtime").rglob("*.py"))
    for directory in ("stimulation", "simulation", "acoustics", "mechanisms"):
        code.extend((root / "src/dn_sca_tus" / directory).rglob("*.py"))
    # Runtime dependencies outside those packages can change the actual inputs
    # seen by NEST. Pure analysis/readout/plotting code is intentionally absent.
    code.extend(root / "src/dn_sca_tus" / name for name in (
        "runtime_compat.py", "config.py", "registry.py", "assets.py",
        "benchmark/schema.py", "benchmark/dn_tus_schema.py", "benchmark/dn_tus_calibration.py",
    ))
    material = {
        "effective_config": normalize(config),
        "input_hashes": sorted({sha256_file(p) for p in inputs}),
        "simulation_code_hashes": {str(p.relative_to(root)): sha256_file(p) for p in sorted(set(code))},
        "nest_module_sha256": sha256_file(module), "software_versions": software_versions(),
    }
    key = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema_version": 2, "experiment_key": key, "material": material,
            "status": "prepared", "analysis_version_is_separate": True}


def prior_execution(roots: list[Path], identity: dict, exclude: Path) -> dict | None:
    visited = set()
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("execution_identity.json"):
            if path.parent.resolve() == exclude.resolve() or path.resolve() in visited:
                continue
            visited.add(path.resolve())
            previous = json.loads(path.read_text())
            if previous.get("experiment_key") != identity["experiment_key"]:
                continue
            if previous.get("status") == "reused":
                # This is a pointer made by a reuse request, not an execution.
                continue
            if previous.get("status") == "completed":
                provenance_path = path.parent / "provenance.json"
                provenance = json.loads(provenance_path.read_text()) if provenance_path.is_file() else {}
                outputs = provenance.get("output_hashes", {})
                # Verify the raw result files, not only an ID or a completion flag.
                raw = {p: h for p, h in outputs.items() if p.startswith("data/") and p.endswith(".h5")}
                if raw and all((path.parent / p).is_file() and sha256_file(path.parent / p) == h for p, h in raw.items()):
                    return {"run_dir": str(path.parent), "status": "reused", "provenance": provenance}
            raise RuntimeError(f"Identical experiment already exists without reusable complete raw data: {path.parent}. Inspect its recorded failure before retrying.")
    return None
