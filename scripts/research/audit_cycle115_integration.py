"""Integrate cycle-115 TUS path-isolation evidence.

This audit is engineering-only. It binds the current adapter test correction,
the fresh path-isolation receipt, its independent recheck, and the current
three-window coordination audit without opening any biological claim gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "research/full_network_rebuild_20261219"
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
    parser.add_argument("--coordination-audit", default="coordination_audit_165")
    parser.add_argument(
        "--output", type=Path, default=RESEARCH / "cycle_115/integration_audit_01"
    )
    args = parser.parse_args()

    path_audit = RESEARCH / "cycle_115/tus_path_isolation_01"
    coordination = read(RESEARCH / "multi_window" / args.coordination_audit / "receipt.json")
    path_receipt = read(path_audit / "receipt.json")
    recheck = read(path_audit / "independent_recheck.json")
    stdout = (RESEARCH / "cycle_115/regression_01/pytest.stdout.txt").read_text(
        encoding="utf-8"
    )
    regression_sources = read(RESEARCH / "cycle_115/regression_01/source_hashes.json")
    command_receipt = read(RESEARCH / "cycle_115/regression_01/command_receipt.json")
    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    manifest_sha = digest(manifest_path)
    source_checks = {
        path: digest(ROOT / path) == expected
        for path, expected in regression_sources["files"].items()
    }

    checks = {
        "coordination_passed": (
            coordination.get("passed") is True
            and all(row.get("passed") is True for row in coordination.get("windows", {}).values())
            and coordination.get("manifest_sha256") == manifest_sha
        ),
        "path_audit_passed": path_receipt.get("passed") is True
        and all(path_receipt["checks"].values()),
        "path_recheck_passed": recheck.get("passed") is True
        and all(recheck["checks"].values()),
        "focused_regression_267_passed": "267 passed" in stdout
        and "failed" not in stdout.lower(),
        "regression_sources_current": all(source_checks.values())
        and digest(RESEARCH / "cycle_115/regression_01/pytest.stdout.txt")
        == regression_sources["pytest_stdout_sha256"],
        "regression_command_receipt": (
            command_receipt.get("exit_code") == 0
            and command_receipt.get("focused_regression") == "267 passed in 22.42s"
            and command_receipt.get("stdout_sha256")
            == digest(RESEARCH / "cycle_115/regression_01/pytest.stdout.txt")
        ),
        "manifest_current": recheck.get("checks", {}).get("manifest_hash_current") is True,
        "global_boundary": path_receipt.get("global_boundary") == BOUNDARY
        and recheck.get("global_boundary") == BOUNDARY,
        "adapter_remains_blocked": (
            path_receipt["adapter"]["status"] == "blocked_backend_capability"
            and path_receipt["adapter"]["packet_count"] == 0
            and path_receipt["adapter"]["legacy_signed_current_fallback"] is False
        ),
        "thermal_remains_blocked": (
            path_receipt["thermal"]["status"] == "blocked"
            and path_receipt["thermal"]["signed_current_pa"] == {}
            and path_receipt["thermal"]["conductances_nS"] == {}
        ),
    }
    report = {
        "schema": "cycle115-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "manifest_sha256": manifest_sha,
        "focused_regression": "267 passed",
        "regression_source_hashes": regression_sources["files"],
        "evidence_label": "engineering",
        "claim_boundary": (
            "Cycle-115 integrates only the current adapter test correction, TUS path separation, "
            "independent source and receipt rechecks, and three-window coordination. It does not "
            "open continuous TUS conductance, SCA mechanism, acoustic dose, efficacy or behavior claims."
        ),
        "global_boundary": BOUNDARY,
    }
    if not report["passed"]:
        raise RuntimeError(f"cycle-115 integration failed: {checks}")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "REPORT_zh.md").write_text(
        "# cycle-115 整合审计\n\n"
        "适配器测试修正、TUS 路径隔离、独立复核、三窗口协调和 267 项聚焦回归全部通过。"
        "该整合仍是工程证据，连续 TUS 电导、SCA 机制、声学剂量、疗效和行为结论继续关闭。\n",
        encoding="utf-8",
    )
    sha = {
        path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output.iterdir())
        if path.is_file()
    }
    (output / "sha256.json").write_text(
        json.dumps(sha, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
