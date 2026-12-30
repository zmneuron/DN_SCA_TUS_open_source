"""Audit declared TUS target coverage in the route-control plumbing.

The current exposure object accepts one target population per synthetic
exposure.  Manifest routes may declare several allowed populations.  This
audit makes the distinction explicit and prevents a representative-target
smoke run from being described as a multi-population acoustic field.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network.route_controls import ROUTE_TARGETS
from dn_sca_tus.full_network.spec import build_default_manifest


ROOT = Path(__file__).resolve().parents[2]


def build(output: Path) -> dict:
    manifest = build_default_manifest()
    declared = {route.route: tuple(route.target_populations) for route in manifest.tus_routes}
    if declared.get("sham") != ():
        raise ValueError("sham route unexpectedly declares targets")
    rows = []
    for route, targets in declared.items():
        if route == "sham":
            continue
        representative = ROUTE_TARGETS.get(route)
        if representative not in targets:
            raise ValueError(f"representative target is not declared for {route}")
        rows.append({
            "route": route,
            "declared_targets": list(targets),
            "representative_target": representative,
            "uncovered_declared_targets": [target for target in targets if target != representative],
            "coverage_mode": "representative_target_only",
        })
    output.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema": "tus-route-target-coverage-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_label": "engineering",
        "biological_validation": False,
        "network_runs": 0,
        "real_samples": 0,
        "manifest_model_id": manifest.model_id,
        "routes": rows,
        "decision": "representative_engineering_controls_only",
        "required_before_multi_target_claim": [
            "cell-type-specific transfer functions or a declared population-wise exposure map",
            "independent acoustic calibration and target registration",
            "neural response measurements for every claimed target population",
        ],
        "forbidden_interpretation": "A route-control run with one representative target does not establish that all manifest-declared populations received the same acoustic drive.",
    }
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = [
        "# TUS route target coverage audit",
        "",
        "The manifest declares allowed target populations per route, while the current synthetic exposure object accepts one target population per exposure.",
        "",
        "| Route | Declared populations | Representative control | Uncovered declared populations |",
        "|---|---|---|---|",
    ]
    for row in rows:
        report.append(f"| {row['route']} | {', '.join(row['declared_targets'])} | {row['representative_target']} | {', '.join(row['uncovered_declared_targets']) or 'none'} |")
    report += [
        "",
        "The current route controls are therefore representative engineering controls. They do not implement a multi-population acoustic field and cannot be used to rank biological route mechanisms.",
        "",
        "The machine-readable receipt is `receipt.json`.",
        "",
    ]
    (output / "REPORT_zh.md").write_text("\n".join(report), encoding="utf-8")
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps({"output": str(args.output), "schema": result["schema"],
                      "route_count": len(result["routes"]),
                      "decision": result["decision"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
