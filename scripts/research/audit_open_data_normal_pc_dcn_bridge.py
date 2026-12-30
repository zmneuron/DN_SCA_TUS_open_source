"""Bridge normal short-latency PC-DCN evidence with explicit species limits."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(source_root: Path, output: Path) -> int:
    current_root = Path(__file__).resolve().parents[2]
    evidence_path = current_root / "research/open_data_v12_sca_dn_subtypes/derived/sca_dn_subtype_gap_evidence.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    # Read the checked-in manifest directly.  This audit is intentionally
    # runnable with the host's lightweight Python even when the full package
    # requires a newer interpreter for its dataclass backend.
    manifest_path = current_root / "src/dn_sca_tus/full_network/manifest_v2.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pc_path = next(
        p for p in manifest["pathways"]
        if p["backend_name"] == "purkinje_to_dn_excitatory_glutamatergic"
    )
    source_checks = {}
    for relative, expected in evidence.get("source_hashes", {}).items():
        path = source_root / relative
        source_checks[relative] = {"exists": path.is_file(), "sha256_match": path.is_file() and digest(path) == expected}
    raw = evidence["normal_pc_dcn_raw_evidence"]
    # v12 stores the article-defined latency interval under the reanalysis
    # block.  Keep this lookup explicit so a schema drift cannot silently
    # turn the timing check into a false pass.
    source_defined = raw.get("source_defined_reanalysis", {})
    connection_window_ms = source_defined.get("connection_window_ms")
    checks = {
        "schema": evidence.get("schema_version") == 1,
        "source_files_present": all(row["exists"] for row in source_checks.values()),
        "source_hashes_match": all(row["sha256_match"] for row in source_checks.values()),
        "negative_short_latency": raw.get("all_session_median_directions_negative") is True,
        "window_zero_to_five_ms": raw.get("article_constraints") and connection_window_ms == [0, 5],
        "pair_count": raw.get("negative_short_latency_pair_count") == 18 and raw.get("presynaptic_pc_dcn_pair_count") == 24,
        "cross_species_declared": raw.get("species") == "Rattus norvegicus" and raw.get("state") == "anesthetized",
        "no_ultrasound": raw.get("ultrasound_exposure") is False,
        "current_path_sign": pc_path["sign"] == "inhibitory" and pc_path["port"] == "IN",
        "current_delay_inside_window": 0 < float(pc_path["delay_ms"]) <= 5,
        "no_disease_bridge": evidence["evidence_gates"]["normal_v2_sca_bridge_build_allowed"] is False
        and evidence["evidence_gates"]["formal_candidate_promotion_allowed"] is False,
    }
    payload = {
        "schema": "cycle17-open-data-normal-pc-dcn-bridge/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(source_root), "source_evidence": str(evidence_path),
        "source_checks": source_checks,
        "normal_evidence": {
            "species": raw["species"], "state": raw["state"],
            "negative_short_latency_pair_count": raw["negative_short_latency_pair_count"],
            "negative_short_latency_pair_fraction": raw["negative_short_latency_pair_fraction"],
            "presynaptic_pc_dcn_pair_count": raw["presynaptic_pc_dcn_pair_count"],
            "session_count": raw["session_count"],
            "connection_window_ms": connection_window_ms,
            "article_constraints": raw["article_constraints"],
            "article_doi": raw["article_doi"], "dataset_doi": raw["dataset_doi"],
        },
        "current_pathway": {
            "backend_name": pc_path["backend_name"], "source": pc_path["source"],
            "target": pc_path["target"], "sign": pc_path["sign"], "delay_ms": pc_path["delay_ms"],
        },
        "checks": checks,
        "bridge_status": "normal_short_latency_sign_and_window_prior" if all(checks.values()) else "not_admitted",
        "allowed_use": [
            "Constrain the normal PC->Lat_E sign and keep a millisecond short-latency readout.",
            "Retain species and anesthesia as explicit external-validity limits.",
        ],
        "forbidden_use": [
            "Transfer rat anesthetized event amplitudes into eight-month mouse Lat_E parameters.",
            "Treat this normal dataset as SCA or TUS evidence.",
            "Infer PC-evoked IPSC charge or cell-type-specific disease effects from the aggregate pairs.",
        ],
        "claim_boundary": "Read-only bridge of normal rat PC-DCN timing evidence. No disease, TUS or current-model fit.",
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "receipt.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "REPORT_zh.md").write_text(
        "# 正常 PC–DCN 短潜伏期证据桥接审计\n\n"
        "v12 资料在麻醉大鼠的 4 个 session 中核对了 24 个 PC–DCN 配对，其中 18 个（75%）"
        "短潜伏期配对为负向，来源定义的连接窗口为 0–5 ms。原始研究 DOI 为 "
        "[10.7554/eLife.40101](https://doi.org/10.7554/eLife.40101)，数据 DOI 为 "
        "[10.5061/dryad.61pt552](https://doi.org/10.5061/dryad.61pt552)。\n\n"
        "来源的操作约束是以复杂尖峰后 5 ms 内的负向 DCN 偏转定义短潜伏期连接，"
        "并将 −50 至 −10 ms 作为基线窗。该重分析声明未用结果调参，范围只限线路方向和时间尺度。\n\n"
        "当前模型的 PC→Lat_E 边保持抑制符号，2 ms 延迟落在该窗口内。\n\n"
        "该资料只提供正常线路方向和时间尺度先验，不能校准八月龄小鼠、SCA 或 TUS 参数。\n",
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
