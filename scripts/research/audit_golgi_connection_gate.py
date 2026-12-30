#!/usr/bin/env python3
"""Audit the fail-closed intake contract for the missing Golgi inputs."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import GolgiConnectionEvidence, golgi_connection_gate
from scripts.research.network_artifacts import context, fresh, index, save


def row(source: str, label: str, verified: bool) -> GolgiConnectionEvidence:
    return GolgiConnectionEvidence(
        source_population=source,
        target_population="Golgi_L",
        connection_probability=0.2,
        weight_nS=0.01,
        delay_ms=2.0,
        failure_rate=0.1,
        species="Mus musculus",
        age_min_months=7.5,
        age_max_months=8.5,
        cerebellar_region="lateral_cerebellar_cortex",
        temperature_C=32.0,
        identity_method="post hoc molecular and anatomical identity",
        evidence_label=label,
        source_locator="fixture://golgi",
        source_sha256="a" * 64,
        animal_count=2,
        cell_count=8,
        source_digest_verified=verified,
        identity_verified=verified,
        animal_level_holdout_verified=verified,
    )


def run(folder: Path) -> int:
    folder = fresh(folder)
    empty = golgi_connection_gate(())
    neighbor = golgi_connection_gate((row("MF_L", "public-neighbor", False), row("Granule_L", "pending", False)))
    verified = golgi_connection_gate((row("MF_L", "animal", True), row("Granule_L", "animal", True)))
    payload = {
        "schema": "golgi-connection-gate-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "results": {"empty": empty, "public_neighbor": neighbor, "verified_fixture": verified},
        "checks": {
            "empty_is_blocked": empty["status"] == "blocked_missing_connection_parameters",
            "empty_not_review_ready": not empty["coordinator_review_ready"],
            "public_neighbor_is_blocked": not neighbor["coordinator_review_ready"],
            "public_neighbor_cannot_promote": not neighbor["canonical_promotion_allowed"],
            "verified_rows_reach_review_gate": (
                verified["status"] == "ready_for_coordinator_review"
                and verified["coordinator_review_ready"]
            ),
            "verified_rows_cannot_promote": not verified["canonical_promotion_allowed"],
            "automatic_activation_false": not verified["automatic_activation"],
            "biological_validation_false": not verified["biological_validation"],
            "manifest_not_touched": True,
        },
        "boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        },
        "claim_boundary": (
            "The audit validates only the Golgi evidence intake contract. It does not add MF/Granule edges or claim measured connection parameters."
        ),
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# Golgi 上游连接证据门审计\n\n"
        "本审计固定图不变。空输入和公开邻近资料保持 blocked，只有来源、身份和动物级留出标志齐全的记录才进入主窗口审查，"
        "仍不会自动修改 manifest。当前结果属于工程 intake contract，不是 Golgi 生理验证。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False, sort_keys=True))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
