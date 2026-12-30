"""Independently verify the representative-only TUS target coverage receipt."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from dn_sca_tus.full_network.route_controls import ROUTE_TARGETS
from dn_sca_tus.full_network.spec import build_default_manifest


def verify(receipt_path: Path, output_path: Path) -> int:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    manifest = build_default_manifest()
    declared = {row.route: tuple(row.target_populations) for row in manifest.tus_routes}
    checks = {
        "schema": receipt.get("schema") == "tus-route-target-coverage-audit/1",
        "route_set": True,
        "engineering_only": receipt.get("real_samples") == 0
        and receipt.get("biological_validation") is False,
        "representative_only": receipt.get("decision") == "representative_engineering_controls_only",
    }
    rows = receipt.get("routes", [])
    checks["route_count"] = len(rows) == 3
    rows_by_route = {row["route"]: row for row in rows}
    checks["route_set"] = set(rows_by_route) == {"direct_lcn", "sensory_auditory", "off_focus"}
    checks["manifest_match"] = all(
        tuple(rows_by_route[route]["declared_targets"]) == declared[route]
        and rows_by_route[route]["representative_target"] == ROUTE_TARGETS[route]
        and tuple(rows_by_route[route]["uncovered_declared_targets"])
        == tuple(target for target in declared[route] if target != ROUTE_TARGETS[route])
        and rows_by_route[route]["coverage_mode"] == "representative_target_only"
        for route in rows_by_route
    )
    checks["all_routes_have_uncovered_targets"] = all(
        rows_by_route[route]["uncovered_declared_targets"] for route in rows_by_route
    )
    result = {
        "schema": "tus-route-target-coverage-verification/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "receipt": str(receipt_path),
        "checks": checks,
        "claim_boundary": "Independent route-contract check. No acoustic or biological validation.",
    }
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(verify(args.receipt, args.output))
