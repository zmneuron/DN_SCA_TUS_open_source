"""Bridge normal CN inhibitory subtype identity evidence without functional overreach."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network import build_default_manifest


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(source_root: Path, output: Path) -> int:
    current_root = Path(__file__).resolve().parents[2]
    evidence_path = current_root / "research/open_data_v11_dn_inhibitory_subtypes/derived/dn_inhibitory_subtype_evidence.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    audit_path = current_root / "research/open_data_v11_dn_inhibitory_subtypes/derived/GSE160471_mouse_VZ_cell_level_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    manifest = build_default_manifest()
    populations = {p.name for p in manifest.populations}
    source_checks = {}
    for relative, expected in evidence["source_hashes"].items():
        path = source_root / relative
        source_checks[relative] = {"exists": path.is_file(), "sha256_match": path.is_file() and digest(path) == expected}
    identity = audit["identity_conclusions"]
    checks = {
        "schema": evidence.get("schema_version") == 2 and audit.get("schema_version") == 1,
        "status": evidence.get("status") == "normal_subtype_cell_level_identity_available_disease_projection_function_and_tus_data_absent",
        "source_files_present": all(row["exists"] for row in source_checks.values()),
        "source_hashes_match": all(row["sha256_match"] for row in source_checks.values()),
        "normal_matrix_available": identity.get("normal_subtype_cell_level_matrix_available") is True,
        "no_projection_verification": identity.get("i1_projection_identity_verified") is False,
        "no_local_unique_mapping": identity.get("DN_I_local_unique_mapping_available") is False,
        "no_functional_inference": identity.get("functional_current_or_firing_inference_allowed") is False,
        "current_inhibitory_populations_separate": {"Lat_I_local_L", "Lat_I_NO_L"} <= populations,
        "no_disease_or_tus_promotion": evidence["evidence_gates"]["formal_candidate_promotion_allowed"] is False
        and evidence["evidence_gates"]["direct_dn_tus_calibration_allowed"] is False,
    }
    payload = {
        "schema": "cycle17-open-data-dn-inhibitory-identity-bridge/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(source_root),
        "source_evidence": str(evidence_path),
        "source_checks": source_checks,
        "identity_boundary": {
            "cell_types": ["i1", "i2.1", "i2.2", "i2.3", "i3"],
            "normal_cell_level_matrix": True,
            "i1_dn_i_no": "candidate_only_projection_not_verified",
            "i2_i3_dn_i_local": "no_unique_mapping_without_tracing_and_physiology",
            "functional_parameter_inference": False,
        },
        "current_model": {
            "populations": ["Lat_I_local_L", "Lat_I_NO_L"],
            "separate_pathways": [
                "purkinje_to_dn_inhibitory_local",
                "purkinje_to_dn_inhibitory_nucleo_olivary",
            ],
        },
        "checks": checks,
        "bridge_status": "normal_identity_boundary_only" if all(checks.values()) else "not_admitted",
        "allowed_use": [
            "Keep Lat_I_local and Lat_I_NO as separate identity hypotheses.",
            "Use marker and nucleus labels to design future tracing and physiology.",
        ],
        "forbidden_use": [
            "Treat i1 as projection-verified DN_I_NO.",
            "Collapse i2/i3 into a unique Lat_I_local class.",
            "Infer firing, conductance, SCA change or ultrasound response from the transcriptomic matrix.",
        ],
        "claim_boundary": "Read-only bridge of normal cell-identity evidence. No functional, disease or TUS validation.",
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# 开源小脑核抑制性细胞身份边界桥接审计\n\n"
        "GSE160471 的正常小鼠小脑核细胞级矩阵支持 i1、i2.1、i2.2、i2.3 和 i3 的身份候选。"
        "资料明确没有逐细胞投射验证，也不能由转录组推断放电、电导、疾病或超声响应。\n\n"
        "当前模型因此保留 Lat_I_local 与 Lat_I_NO 的分离结构，暂不把它们映射为已确认的细胞亚型。\n",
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
