"""Independent recheck for cycle-116 TUS gate audits."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(folder: Path) -> dict:
    return json.loads((folder / "receipt.json").read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit_root = args.root if args.root.is_absolute() else ROOT / args.root
    output = args.output if args.output.is_absolute() else ROOT / args.output
    transfer = read(audit_root / "tus_transfer_gate_01")
    acoustic = read(audit_root / "acoustic_calibration_gate_01")
    coverage = read(audit_root / "route_target_coverage_01")
    source_checks = {}
    for receipt in (transfer, acoustic):
        for path, expected in receipt.get("source_sha256", {}).items():
            source_checks[path] = digest(ROOT / path) == expected
    coverage_sources = {
        "scripts/research/audit_tus_route_target_coverage.py": digest(
            ROOT / "scripts/research/audit_tus_route_target_coverage.py"
        ),
        "src/dn_sca_tus/full_network/route_controls.py": digest(
            ROOT / "src/dn_sca_tus/full_network/route_controls.py"
        ),
        "src/dn_sca_tus/full_network/spec.py": digest(
            ROOT / "src/dn_sca_tus/full_network/spec.py"
        ),
        "src/dn_sca_tus/full_network/manifest_v2.json": digest(
            ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
        ),
    }
    checks = {
        "transfer_checks": transfer.get("checks") and all(transfer["checks"].values()),
        "acoustic_checks": acoustic.get("checks") and all(acoustic["checks"].values()),
        "coverage_contract": (
            coverage.get("decision") == "representative_engineering_controls_only"
            and coverage.get("network_runs") == 0
            and coverage.get("biological_validation") is False
            and coverage.get("real_samples") == 0
        ),
        "coverage_declares_uncovered_targets": all(
            "uncovered_declared_targets" in row for row in coverage.get("routes", [])
        ),
        "source_hashes_current": all(source_checks.values()),
        "global_boundary": acoustic.get("boundary") == {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        }
        and transfer.get("real_samples") == 0
        and transfer.get("animal_count") == 0,
    }
    result = {
        "schema": "cycle116-tus-gates-independent-recheck/1",
        "source_checks": source_checks,
        "coverage_sources": coverage_sources,
        "checks": checks,
        "passed": all(checks.values()),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Independent route, acoustic provenance and target-coverage recheck only. It does not "
            "validate LCN physiology, SCA mechanism, acoustic dose, TUS efficacy or behavior."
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
        raise RuntimeError(f"cycle-116 TUS gates recheck failed: {checks}")
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
