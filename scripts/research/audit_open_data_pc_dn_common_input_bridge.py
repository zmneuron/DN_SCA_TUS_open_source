"""Bridge the hashed v16 PC-DN common-input control result."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network import build_default_manifest
from dn_sca_tus.full_network.cohort import SPLITS


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(source_root: Path, output: Path) -> int:
    current_root = Path(__file__).resolve().parents[2]
    audit_path = current_root / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    manifest = build_default_manifest()
    source_checks = {}
    for relative, expected in audit["source_hashes"].items():
        path = source_root / relative
        source_checks[relative] = {"exists": path.is_file(), "sha256_match": path.is_file() and digest(path) == expected}
    checks = {
        "schema": audit.get("schema_version") == 1,
        "corrected_duration_valid": audit.get("input_validity", {}).get("duration_matches") is True,
        "source_files_present": all(row["exists"] for row in source_checks.values()),
        "source_hashes_match": all(row["sha256_match"] for row in source_checks.values()),
        "observed_signed_gate_failed": audit.get("frozen_gate_result", {}).get("observed_signed_negative") is False,
        "time_shift_control_failed": audit.get("frozen_gate_result", {}).get("time_shift_specific_negative") is False,
        "topology_control_failed": audit.get("frozen_gate_result", {}).get("topology_specific_negative") is False,
        "control_ci_spans_zero": all(
            float(ci[0]) <= 0 <= float(ci[1])
            for ci in (
                audit["corrected_failure_characterization"]["observed_bootstrap_95_ci_hz"],
                audit["corrected_failure_characterization"]["observed_minus_time_shift_bootstrap_95_ci_hz"],
                audit["corrected_failure_characterization"]["observed_minus_topology_bootstrap_95_ci_hz"],
            )
        ),
        "current_manifest_valid": manifest.total_cells == 2576 and len(manifest.pathways) == 50,
        "current_split_contract_present": set(SPLITS) >= {"train", "internal_validation", "held_out"},
        "no_promotion": audit.get("model_decision", {}).get("formal_candidate_promotion_allowed") is False
        and audit.get("model_decision", {}).get("parameter_retuning_allowed") is False,
    }
    payload = {
        "schema": "cycle17-open-data-pc-dn-common-input-bridge/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(source_root),
        "source_audit": str(audit_path),
        "source_checks": source_checks,
        "open_data_result": {
            "duration_ms": audit["input_validity"]["contracted_duration_ms"],
            "observed_ci_hz": audit["corrected_failure_characterization"]["observed_bootstrap_95_ci_hz"],
            "observed_minus_time_shift_ci_hz": audit["corrected_failure_characterization"]["observed_minus_time_shift_bootstrap_95_ci_hz"],
            "observed_minus_topology_ci_hz": audit["corrected_failure_characterization"]["observed_minus_topology_bootstrap_95_ci_hz"],
            "interpretation": audit["corrected_failure_characterization"]["interpretation"],
        },
        "current_model": {
            "manifest_total_cells": manifest.total_cells,
            "pathway_count": len(manifest.pathways),
            "registered_splits": list(SPLITS),
        },
        "checks": checks,
        "bridge_status": "normal_common_input_specificity_not_demonstrated" if all(checks.values()) else "not_admitted",
        "allowed_use": [
            "Require event-shuffled and degree-matched topology controls for PC/MF timing claims.",
            "Keep source-specific timing as a hypothesis until evoked pathway intervention is available.",
        ],
        "forbidden_use": [
            "Fit PC->Lat_E delay or weight from spontaneous event association.",
            "Treat the positive v14 event-locked association as a signed inhibitory effect.",
            "Use this result for SCA or TUS efficacy claims.",
        ],
        "claim_boundary": "Read-only bridge of a hashed open-data control result. No current-model fitting or animal validation.",
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# 开源 PC–DN 共同输入控制桥接审计\n\n"
        "v16 在修正持续时间后比较了原始事件锁定关联、时间移位和度匹配拓扑控制。三类差值的"
        "95% CI 均跨越零，不能证明连接特异的毫秒级 PC→DN 抑制时序。\n\n"
        "该结果被用于当前模型的控制要求，不用于拟合 PC 延迟、权重、SCA 参数或 TUS transfer。\n",
        encoding="utf-8",
    )
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, default=Path("/root/work/DN_SCA_TUS_open_source"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(run(args.source_root, args.output))
