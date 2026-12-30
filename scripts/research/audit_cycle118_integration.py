"""Integrate the cycle-118 multi-target replay contract evidence."""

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


def regression_ok(folder: Path, expected: str) -> bool:
    source = read(folder / "source_hashes.json")
    command = read(folder / "command_receipt.json")
    stdout = folder / "pytest.stdout.txt"
    source_ok = all(digest(ROOT / path) == value for path, value in source["files"].items())
    return (
        source_ok
        and digest(stdout) == source["pytest_stdout_sha256"]
        and command.get("exit_code") == 0
        and command.get("focused_regression") == expected
        and command.get("stdout_sha256") == digest(stdout)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=ROOT / "research/full_network_rebuild_20261219/cycle_118/integration_audit_01"
    )
    args = parser.parse_args()
    base = ROOT / "research/full_network_rebuild_20261219/cycle_118"
    path = read(base / "tus_path_isolation_01/receipt.json")
    path_recheck = read(base / "tus_path_isolation_01/independent_recheck.json")
    grouped = read(base / "grouped_mechanism_exchange_01/receipt.json")
    grouped_recheck = read(base / "grouped_mechanism_exchange_01/independent_recheck.json")
    checks = {
        "focused_regression_current": regression_ok(base / "focused_regression_01", "285 passed in 24.73s"),
        "data_pipeline_regression_current": regression_ok(base / "data_pipeline_regression_01", "506 passed in 6.96s"),
        "path_audit": path.get("passed") is True and all(path["checks"].values()),
        "path_recheck": path_recheck.get("passed") is True and all(path_recheck["checks"].values()),
        "grouped_audit": all(grouped.get("checks", {}).values()),
        "grouped_recheck": grouped_recheck.get("passed") is True and all(grouped_recheck["checks"].values()),
        "multi_target_guard_present": "target_local_ids" in grouped["synthetic_input_axis_receipts"]["D"]
        and grouped["synthetic_input_axis_receipts"]["D"]["target_local_ids"] == [0],
        "single_target_limitation_explicit": grouped_recheck["interpretation"][
            "population_delta_input_is_zero_under_single_target_delivery"
        ] is True
        and grouped_recheck["interpretation"]["mechanistic_attribution_allowed"] is False,
        "global_boundary": path.get("global_boundary") == BOUNDARY
        and grouped.get("global_boundary") == {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        },
    }
    report = {
        "schema": "cycle118-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "manifest_sha256": digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Cycle-118 integrates the explicit multi-target replay fail-closed guard, current focused and "
            "data-pipeline regressions, TUS path isolation and grouped mechanism rechecks. The single-target "
            "delivery limitation remains explicit. No SCA mechanism, TUS efficacy or behavior claim is opened."
        ),
        "global_boundary": BOUNDARY,
    }
    if not report["passed"]:
        raise RuntimeError(f"cycle-118 integration failed: {checks}")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# cycle-118 多目标突触重放整合审计\n\n"
        "多目标 common replay 现在显式 fail-closed，当前 focused/data-pipeline 回归、TUS path isolation "
        "和 grouped mechanism recheck 全部通过。该收据保留单目标传递限制，不构成机制或疗效验证。\n",
        encoding="utf-8",
    )
    entries = {path.relative_to(output).as_posix(): digest(path) for path in sorted(output.iterdir()) if path.is_file()}
    (output / "sha256.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
