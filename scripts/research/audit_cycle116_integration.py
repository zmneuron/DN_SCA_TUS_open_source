"""Integrate the cycle-116 TUS transfer and acoustic gate audits."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BOUNDARY = {
    "disease_profile": "SCA_unspecified",
    "real_samples": 0,
    "animal_count": 0,
    "biological_validation": False,
    "scientific_completion": False,
}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=ROOT / "research/full_network_rebuild_20261219/cycle_116/integration_audit_01"
    )
    args = parser.parse_args()
    base = ROOT / "research/full_network_rebuild_20261219/cycle_116"
    transfer = read(base / "tus_transfer_gate_01/receipt.json")
    acoustic = read(base / "acoustic_calibration_gate_01/receipt.json")
    coverage = read(base / "route_target_coverage_01/receipt.json")
    recheck = read(base / "independent_recheck_01/receipt.json")
    checks = {
        "transfer_gate": transfer.get("checks") and all(transfer["checks"].values()),
        "acoustic_gate": acoustic.get("checks") and all(acoustic["checks"].values()),
        "coverage_contract": recheck.get("checks", {}).get("coverage_contract") is True,
        "independent_recheck": recheck.get("passed") is True and all(recheck["checks"].values()),
        "manifest_hash_current": recheck.get("coverage_sources", {}).get(
            "src/dn_sca_tus/full_network/manifest_v2.json"
        )
        == digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "global_boundary": recheck.get("global_boundary") == BOUNDARY,
        "no_network_runs": coverage.get("network_runs") == 0,
        "representative_only_decision": coverage.get("decision")
        == "representative_engineering_controls_only",
    }
    report = {
        "schema": "cycle116-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "manifest_sha256": digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Cycle-116 integrates only synthetic transfer direction, acoustic provenance fail-closed "
            "behavior, representative target coverage and independent source checks. It does not open "
            "continuous TUS conductance, SCA mechanism, acoustic dose, efficacy or behavior claims."
        ),
        "global_boundary": BOUNDARY,
    }
    if not report["passed"]:
        raise RuntimeError(f"cycle-116 integration failed: {checks}")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# cycle-116 TUS gate 整合审计\n\n"
        "transfer direction、声学标定 provenance、代表性目标覆盖和独立 source recheck 全部通过。"
        "该收据只属于工程证据，不开放连续 TUS 电导、SCA 机制、剂量、疗效或行为结论。\n",
        encoding="utf-8",
    )
    entries = {
        path.relative_to(output).as_posix(): digest(path)
        for path in sorted(output.iterdir())
        if path.is_file()
    }
    (output / "sha256.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
