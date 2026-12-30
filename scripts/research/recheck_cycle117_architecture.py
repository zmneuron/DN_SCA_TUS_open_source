"""Independent manifest-only recheck for cycle-117 architecture audit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    folder = args.folder if args.folder.is_absolute() else ROOT / args.folder
    audit = json.loads((folder / "architecture_audit.json").read_text(encoding="utf-8"))
    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    model_manifest_path = ROOT / "models/full_network/full_network_v2.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    model_manifest = json.loads(model_manifest_path.read_text(encoding="utf-8"))
    checks = {
        "manifest_hash_current": audit["manifest_sha256"] == digest(manifest_path),
        "model_manifest_hash_current": audit["model_manifest_sha256"] == digest(model_manifest_path),
        "manifests_equal": audit["manifest_objects_equal"] is True and manifest == model_manifest,
        "fixed_counts": audit["population_count"] == 22
        and audit["pathway_count"] == 50
        and audit["dynamic_edge_count"] == 70876,
        "golgi_missing_upstream_retained": "Golgi_L" in audit["input_reachability_missing"],
        "motor_reachable": audit["motor_output_unreachable_from"] == [],
        "no_network_runs": audit["network_runs"] == 0,
        "engineering_boundary": audit["biological_validation"] is False
        and audit["animal_count"] == 0,
    }
    result = {
        "schema": "cycle117-architecture-independent-recheck/1",
        "checks": checks,
        "passed": all(checks.values()),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Manifest and architecture recheck only. Declared pathways do not establish anatomical "
            "connectivity, cell identity or causal behavior."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    if not result["passed"]:
        raise RuntimeError(f"cycle-117 architecture recheck failed: {checks}")
    (folder / "independent_recheck.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
