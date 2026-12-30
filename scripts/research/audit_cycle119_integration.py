"""Integrate cycle-119 multi-channel plan and current three-window audit."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BOUNDARY = {
    "disease_profile": "SCA_unspecified",
    "real_samples": 0,
    "animal_count": 0,
    "biological_validation": False,
    "scientific_completion": False,
}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def regression_ok(folder: Path, expected: str) -> bool:
    command = read(folder / "command_receipt.json")
    stdout = folder / "pytest.stdout.txt"
    return (
        command.get("exit_code") == 0
        and command.get("result") == expected
        and command.get("stdout_sha256") == digest(stdout)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = ROOT / "research/full_network_rebuild_20261219/cycle_119"
    plan = read(base / "multichannel_plan_recheck_01/receipt.json")
    cell_assets = read(base / "cell_asset_independence_01/receipt.json")
    coordination = read(
        ROOT / "research/full_network_rebuild_20261219/multi_window/coordination_audit_169/receipt.json"
    )
    checks = {
        "multichannel_recheck": plan.get("passed") is True
        and all(plan.get("checks", {}).values()),
        "cell_asset_independence": cell_assets.get("passed") is True
        and all(cell_assets.get("checks", {}).values()),
        "focused_regression": regression_ok(base / "multichannel_plan_regression_r2", "288 passed"),
        "data_pipeline_regression": regression_ok(base / "data_pipeline_regression_r2", "509 passed"),
        "tus_domain_regression": regression_ok(base / "tus_domain_regression", "90 passed"),
        "coordination": coordination.get("passed") is True
        and all(window.get("passed") for window in coordination.get("windows", {}).values()),
        "manifest_current": coordination.get("manifest_sha256")
        == digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "global_boundary": plan.get("global_boundary") == BOUNDARY,
        "backend_still_blocked": plan["backend"].get("continuous_external_conductance") is False,
    }
    report = {
        "schema": "cycle119-integration-audit/1",
        "passed": all(checks.values()),
        "checks": checks,
        "manifest_sha256": digest(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"),
        "coordination_receipt": "../multi_window/coordination_audit_169/receipt.json",
        "evidence_level": "engineering",
        "global_boundary": BOUNDARY,
        "claim_boundary": (
        "Cycle-119 integrates a future multi-channel synaptic packet contract and engineering rechecks. "
            "The current backend remains blocked. No SCA, TUS, acoustic-dose, efficacy or behavior claim is opened."
        ),
    }
    if not report["passed"]:
        raise SystemExit(json.dumps(report, ensure_ascii=False, indent=2))
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output / "REPORT_zh.md").write_text(
        "# cycle-119 多通道计划整合审计\n\n"
        "多通道突触计划、三窗口协调、focused/data-pipeline 回归和 backend blocked 门全部通过。"
        "本轮仅是工程接口和 provenance 证据，不开放 SCA、TUS 或行为结论。\n",
        encoding="utf-8",
    )
    files = sorted(p for p in output.iterdir() if p.is_file())
    (output / "sha256.json").write_text(
        json.dumps({p.name: digest(p) for p in files}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
