"""Integrate cycle-117 data-pipeline provenance evidence."""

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


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=ROOT / "research/full_network_rebuild_20261219/cycle_117/integration_audit_01"
    )
    args = parser.parse_args()
    folder = ROOT / "research/full_network_rebuild_20261219/cycle_117/data_pipeline_regression_01"
    recheck = json.loads((folder / "independent_recheck.json").read_text(encoding="utf-8"))
    command = json.loads((folder / "command_receipt.json").read_text(encoding="utf-8"))
    checks = {
        "independent_recheck_passed": recheck.get("passed") is True and all(recheck["checks"].values()),
        "command_receipt_exit_zero": command.get("exit_code") == 0,
        "expected_regression": command.get("focused_regression") == "505 passed in 6.92s",
        "global_boundary": recheck.get("global_boundary") == BOUNDARY,
        "source_inventory_current": all(recheck.get("source_checks", {}).values()),
        "stdout_current": recheck.get("checks", {}).get("stdout_hash_current") is True,
    }
    report = {
        "schema": "cycle117-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "focused_regression": "505 passed",
        "manifest_sha256": digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Cycle-117 integrates only EPSC/IPSC import and replay, animal-level split, identity, "
            "behavior input and subtype-template engineering tests. It does not validate real animal "
            "physiology, SCA mechanism, TUS efficacy or behavior."
        ),
        "global_boundary": BOUNDARY,
    }
    if not report["passed"]:
        raise RuntimeError(f"cycle-117 integration failed: {checks}")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# cycle-117 数据管线整合审计\n\n"
        "EPSC/IPSC 导入和重放、动物级 split/holdout、身份 sidecar、行为输入和 subtype intake 工程测试全部通过。"
        "该收据不构成真实动物、生理、SCA、TUS 疗效或行为验证。\n",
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
