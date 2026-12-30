"""Integrate the cycle-114 TUS path isolation evidence."""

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
MANIFEST_SHA = "0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5"


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--coordination-audit",
        default="coordination_audit_164",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=RESEARCH / "cycle_114/integration_audit_01",
    )
    args = parser.parse_args()
    path_audit = RESEARCH / "cycle_114/tus_path_isolation_01"
    coordination_path = RESEARCH / "multi_window" / args.coordination_audit / "receipt.json"
    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    coordination = read(coordination_path)
    path_receipt = read(path_audit / "receipt.json")
    recheck = read(path_audit / "independent_recheck_after_regression.json")
    stdout = (path_audit / "pytest.stdout.txt").read_text(encoding="utf-8")

    checks = {
        "coordination_passed": (
            coordination.get("passed") is True
            and all(row.get("passed") is True for row in coordination.get("windows", {}).values())
            and coordination.get("manifest_sha256") == MANIFEST_SHA
        ),
        "path_audit_passed": path_receipt.get("passed") is True and all(path_receipt["checks"].values()),
        "path_recheck_passed": recheck.get("passed") is True and all(recheck["checks"].values()),
        "focused_regression_266_passed": "266 passed" in stdout and "failed" not in stdout.lower(),
        "manifest_current": hashlib.sha256(manifest_path.read_bytes()).hexdigest() == MANIFEST_SHA,
        "global_boundary": path_receipt.get("global_boundary") == BOUNDARY
        and recheck.get("global_boundary") == BOUNDARY,
        "adapter_remains_blocked": (
            path_receipt["adapter"]["status"] == "blocked_backend_capability"
            and path_receipt["adapter"]["packet_count"] == 0
        ),
        "thermal_remains_blocked": (
            path_receipt["thermal"]["status"] == "blocked"
            and path_receipt["thermal"]["signed_current_pa"] == {}
        ),
    }
    report = {
        "schema": "cycle114-integration-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "checks": checks,
        "manifest_sha256": MANIFEST_SHA,
        "focused_regression": "266 passed",
        "evidence_label": "engineering",
        "claim_boundary": (
            "Cycle-114 integration proves only transport-path separation, source and receipt rechecks, "
            "three-window coordination and focused software regression. It does not open continuous TUS "
            "conductance, SCA mechanism, acoustic dose, efficacy or behavior claims."
        ),
        "global_boundary": BOUNDARY,
    }
    if not report["passed"]:
        raise RuntimeError(f"cycle-114 integration failed: {checks}")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "REPORT_zh.md").write_text(
        "# cycle-114 整合审计\n\n"
        "TUS 路径隔离收据、独立复核、三窗口协调和 266 项聚焦回归全部通过。"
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
