"""Bridge an independently hashed open-data PC->DN causality receipt.

The source-silencing result belongs to the historical/open-source reduced
model.  This audit verifies its source files from a read-only external root and
checks only the sign-level relation to the current canonical PC->Lat_E path.
It never imports the old fitted numbers into the current disease or TUS model.
"""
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
    audit_path = current_root / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    manifest = build_default_manifest()
    pc_path = next(
        p for p in manifest.pathways
        if p.backend_name == "purkinje_to_dn_excitatory_glutamatergic"
    )
    source_checks = {}
    for relative, expected in audit["source_hashes"].items():
        path = source_root / relative
        source_checks[relative] = {
            "exists": path.is_file(),
            "sha256_match": path.is_file() and digest(path) == expected,
        }
    result_path = source_root / "results/pc_dn_source_silencing_v1/analysis/source_silencing_result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    checks = {
        "audit_schema": audit.get("schema_version") == 1,
        "audit_status": audit.get("status") == "passed_model_rate_causality_with_burst_destabilization_and_unidentified_timing",
        "source_files_present": all(row["exists"] for row in source_checks.values()),
        "source_hashes_match": all(row["sha256_match"] for row in source_checks.values()),
        "ten_paired_seeds": audit.get("execution_validity", {}).get("paired_seed_count") == 10,
        "gross_rate_causality": audit.get("mechanistic_interpretation", {}).get("gross_inhibitory_rate_causality_supported") is True,
        "burst_stabilization": audit.get("mechanistic_interpretation", {}).get("burst_destabilization_detected") is True,
        "timing_not_identified": audit.get("mechanistic_interpretation", {}).get("pc_pause_timing_modulation_identified") is False,
        "result_hash_match": result_path.exists() and digest(result_path) == audit["source_hashes"]["results/pc_dn_source_silencing_v1/analysis/source_silencing_result.json"],
        "result_gate_match": result.get("primary_causal_gate", {}).get("passed") is True,
        "current_pc_path_inhibitory": pc_path.source == "PC_L" and pc_path.target == "Lat_E_L" and pc_path.sign == "inhibitory" and pc_path.port == "IN",
        "no_disease_or_tus_promotion": audit.get("model_decision", {}).get("experimental_pc_dn_causality_demonstrated") is False
        and audit.get("model_decision", {}).get("direct_dn_ultrasound_demonstrated") is False
        and audit.get("model_decision", {}).get("formal_candidate_promotion_allowed") is False,
    }
    payload = {
        "schema": "cycle17-open-data-pc-dn-bridge/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(source_root),
        "source_audit": str(audit_path),
        "source_checks": source_checks,
        "current_pathway": {
            "backend_name": pc_path.backend_name,
            "name": pc_path.name,
            "source": pc_path.source,
            "target": pc_path.target,
            "sign": pc_path.sign,
            "delay_ms": pc_path.delay_ms,
            "peak_nS": pc_path.peak_nS,
        },
        "open_data_result": {
            "paired_seed_count": audit["execution_validity"]["paired_seed_count"],
            "rate_delta_mean_hz": audit["primary_causal_result"]["mean"],
            "rate_delta_ci_hz": audit["primary_causal_result"]["bootstrap_95_ci"],
            "burst_fraction_delta_mean": audit["secondary_results"]["burst_fraction"]["mean"],
            "timing_identified": audit["mechanistic_interpretation"]["pc_pause_timing_modulation_identified"],
        },
        "checks": checks,
        "bridge_status": "normal_model_causal_sign_prior_only" if all(checks.values()) else "not_admitted",
        "allowed_use": [
            "Keep the normal PC->DN inhibitory sign and gross rate-causality direction as a structural prior.",
            "Retain burst and timing endpoints when designing current model readouts.",
        ],
        "forbidden_use": [
            "Copy the 24.51 Hz effect into the current Lat_E parameter set.",
            "Call the historical reduced model an SCA or age-matched lateral-nucleus model.",
            "Infer direct TUS transfer or therapeutic correction.",
            "Use the result as a replacement for PC-evoked IPSC or cell-identity-resolved data.",
        ],
        "claim_boundary": "Read-only bridge of a hashed historical/open-source model result. No new animal data or current-model fit.",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# 开源 PC→DN 因果先验桥接审计\n\n"
        "本收据从只读的原始开源工作树核对 v17 source-silencing 结果及其 SHA-256。"
        "历史缩减模型的十个配对 seed 支持 PC→DN_E 对总体放电率和短间隔 burst 的因果方向，"
        "但没有识别毫秒级 PC-pause/rebound transfer。\n\n"
        "该证据只用于当前 canonical PC→Lat_E 抑制边的符号和读出设计先验。历史效应量、"
        "疾病差异和 TUS transfer 均不进入当前模型拟合。\n",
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
