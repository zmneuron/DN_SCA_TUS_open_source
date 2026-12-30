"""Check historical TUS fraction fields against the current runner contract."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network import build_default_manifest
from dn_sca_tus.full_network.runner import FullNetworkRunner
from dn_sca_tus.full_network.tus import AcousticExposure


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL = (
    "research/full_network_rebuild_20261219/tus_route_controls_receipt.json",
    "research/full_network_rebuild_20261219/tus_route_controls_multiseed_receipt.json",
    "research/full_network_rebuild_20261219/tus_route_controls_multiseed_receipt_pre_time_fraction_fix_20261219.json",
)


def _receipts(payload):
    if "receipts" in payload:
        return payload["receipts"]
    return payload["rows"][0]["receipts"]


def build(output: Path) -> dict:
    historical = []
    for rel in HISTORICAL:
        path = ROOT / rel
        payload = json.loads(path.read_text(encoding="utf-8"))
        receipts = _receipts(payload)
        mismatches = []
        for route, receipt in receipts.items():
            if "tus_active_fraction" in receipt and "tus_active_time_fraction" in receipt:
                if receipt["tus_active_fraction"] != receipt["tus_active_time_fraction"]:
                    mismatches.append({
                        "route": route,
                        "tus_active_fraction": receipt["tus_active_fraction"],
                        "tus_active_time_fraction": receipt["tus_active_time_fraction"],
                    })
        historical.append({
            "path": rel,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "mismatch_count": len(mismatches),
            "mismatches": mismatches,
        })

    manifest = build_default_manifest()
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.5, strict=True)
    receipt = runner.run(
        "H_TUS",
        duration_ms=1.0,
        tus_route_override="direct_lcn",
        exposure=AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L"),
        tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    if receipt.tus_active_fraction != receipt.tus_active_time_fraction:
        raise ValueError("current runner still has inconsistent TUS fraction fields")
    output.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "tus-fraction-consistency-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_label": "engineering",
        "biological_validation": False,
        "network_runs": 1,
        "real_samples": 0,
        "historical_receipts": historical,
        "current_smoke": {
            "condition": receipt.condition,
            "route": receipt.tus_route,
            "seed": receipt.seed,
            "duration_ms": receipt.duration_ms,
            "tus_active_blocks": receipt.tus_active_blocks,
            "tus_active_time_fraction": receipt.tus_active_time_fraction,
            "tus_active_fraction": receipt.tus_active_fraction,
            "tus_effective_blocks": receipt.tus_effective_blocks,
            "dynamic_backend_cells": receipt.dynamic_backend_cells,
            "dynamic_backend_edges": receipt.dynamic_backend_edges,
        },
        "decision": "historical_mismatch_is_stale_artifact_current_contract_consistent",
        "claim_boundary": "Fraction-field consistency is an engineering receipt check and does not establish an acoustic dose or biological TUS effect.",
    }
    (output / "receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = [
        "# TUS fraction consistency audit",
        "",
        "Historical route receipts contain a field-unit mismatch. In the old files, `tus_active_fraction` records equivalent exchange blocks while `tus_active_time_fraction` records time fraction.",
        "",
        "The current 1 ms engineering smoke run uses the repaired contract and reports equal fraction fields. Historical mismatches remain archived and must not be used as current readouts.",
        "",
        "This audit does not calibrate pressure or establish biological TUS efficacy.",
        "",
        "The machine-readable receipt is `receipt.json`.",
        "",
    ]
    (output / "REPORT_zh.md").write_text("\n".join(report), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps({"output": str(args.output), "schema": result["schema"],
                      "historical_mismatch_files": sum(r["mismatch_count"] > 0 for r in result["historical_receipts"]),
                      "current_smoke": result["current_smoke"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
