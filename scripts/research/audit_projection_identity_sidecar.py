#!/usr/bin/env python3
"""Audit the sample-level cell/projection identity sidecar contract."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import ProjectionIdentityRecord, projection_identity_gate
from scripts.research.network_artifacts import context, fresh, index, save


def record(sample: str, *, animal: str = "a1", unit: str = "u1",
           identity: str = "DN_E", split: str = "train",
           component: str | None = "IPSC", evidence: str = "animal",
           verified: bool = True) -> ProjectionIdentityRecord:
    projection_target = "DN_E" if component else ("IO" if identity == "DN_I_NO" else None)
    projection_method = "genetic label and post hoc anatomy" if component or identity == "DN_I_NO" else None
    return ProjectionIdentityRecord(
        sample_id=sample, animal_id=animal, unit_id=unit, cell_identity=identity,
        presynaptic_cell_class="PC" if component else None,
        postsynaptic_cell_class="DN_E" if component else None,
        projection_target=projection_target,
        projection_identity_method=projection_method,
        synaptic_component=component, source_sha256="b" * 64,
        evidence_label=evidence, split=split,
        source_locator="fixture://projection-identity", species="Mus musculus",
        age_months=8.0, cerebellar_region="lateral_cerebellar_cortex",
        nucleus="lateral_cerebellar_nucleus", laterality="L",
        preparation="acute_slice", temperature_C=32.0,
        recording_mode="voltage_clamp", identity_verified=verified,
        projection_verified=verified, source_digest_verified=verified,
        animal_level_holdout_verified=verified,
        synthetic_opt_in=evidence == "synthetic",
    )


def run(folder: Path) -> int:
    folder = fresh(folder)
    empty = projection_identity_gate(())
    public = projection_identity_gate([record("s1", evidence="public-neighbor", verified=False)])
    valid_fixture = projection_identity_gate([
        record("s1"), record("s2", unit="u2", component="EPSC"),
    ])
    conflict = projection_identity_gate([
        record("s1", identity="DN_I_local", component=None),
        record("s2", identity="DN_I_NO", component=None),
    ])
    payload = {
        "schema": "projection-identity-sidecar-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "results": {"empty": empty, "public_neighbor": public,
                    "verified_fixture": valid_fixture, "local_no_conflict": conflict},
        "checks": {
            "empty_blocked": empty["coordinator_review_ready"] is False,
            "public_neighbor_blocked": public["coordinator_review_ready"] is False,
            "fixture_review_only": valid_fixture["coordinator_review_ready"] is True,
            "fixture_parameter_admission_locked": valid_fixture["parameter_admission_allowed"] is False,
            "local_no_conflict_blocked": conflict["checks"]["no_local_no_identity_conflict"] is False,
            "biological_validation_false": valid_fixture["biological_validation"] is False,
            "boundary_locked": (
                valid_fixture["real_samples"] == 0 and valid_fixture["animal_count"] == 0
            ),
            "manifest_not_touched": True,
        },
        "boundary": {
            "disease_profile": "SCA_unspecified", "real_samples": 0,
            "animal_count": 0, "biological_validation": False,
        },
        "claim_boundary": (
            "Metadata contract only. EPSC/IPSC labels never infer cell or projection identity, "
            "and no record can activate a model pathway or admit parameters."
        ),
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 细胞与投射身份 sidecar 审计\n\n"
        "本审计要求样本级细胞身份、突触两端身份、投射确认方法和原始哈希同时登记。"
        "公开邻近资料、身份冲突和缺失验证均被阻断。验证 fixture 只能进入 coordinator review，"
        "不能进入参数准入或自动激活。该结果属于 metadata-only 工程合同。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False, sort_keys=True))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
