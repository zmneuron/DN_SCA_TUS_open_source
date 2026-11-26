#!/usr/bin/env python3
"""DN51 real-input pack ingest dry-run.

DN51 verifies that the DN50 data-pack templates can be consumed by the existing
gate chain.  It does not run a network and it does not convert software-path or
synthetic rows into real evidence.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "51_dn_direct_tus_real_input_pack_ingest_dryrun"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 510001

DN50_DIR = PROJECT_ROOT / "paper_results" / "50_dn_direct_tus_real_input_data_pack_template"
DN50_MANIFEST = DN50_DIR / "real_input_data_pack_manifest.csv"
DN50_SUMMARY = DN50_DIR / "dn50_real_input_data_pack_template_summary.json"
DN45_RUN = PROJECT_ROOT / "paper_results" / "45_dn_direct_tus_acoustic_safety_real_input_import" / "run.py"
DN47_RUN = PROJECT_ROOT / "paper_results" / "47_dn_direct_tus_mechanosensitive_channel_equation_engine" / "run.py"
DN42_RUN = PROJECT_ROOT / "paper_results" / "42_dn_direct_tus_cell_type_response_data_ingest" / "run.py"
DN43_RUN = PROJECT_ROOT / "paper_results" / "43_dn_direct_tus_subtype_loop_evidence_ingest" / "run.py"
DN49_RUN = PROJECT_ROOT / "paper_results" / "49_dn_direct_tus_integrated_preflight_dashboard" / "run.py"


@dataclass(frozen=True)
class DryRunBlockAudit:
    block: str
    template_file: str
    row_count: int
    consumer: str
    real_gate_pass: bool
    software_path_pass: bool
    synthetic_rows_detected: bool
    rejection_reasons: str
    next_required_action: str


@dataclass(frozen=True)
class DryRunGateSummary:
    gate_name: str
    contributing_blocks: str
    real_gate_pass: bool
    software_path_pass: bool
    rejection_reasons: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.8g}"
    return value


def _to_dict(row: Any) -> dict[str, Any]:
    if is_dataclass(row):
        return asdict(row)
    if isinstance(row, dict):
        return dict(row)
    raise TypeError(f"Unsupported row type: {type(row)!r}")


def write_csv(path: Path, rows: Iterable[Any]) -> str:
    dict_rows = [_to_dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not dict_rows:
        path.write_text("", encoding="utf-8")
        return str(path)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in dict_rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in dict_rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def read_rows(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _template_path(data_pack_dir: Path, template_file: str) -> Path:
    return Path(data_pack_dir) / template_file


def _has_synthetic(rows: list[dict[str, Any]]) -> bool:
    synthetic_values = {"synthetic", "synthetic_demo", "synthetic_complete", "software_path"}
    for row in rows:
        for key in ("source_type", "provenance_type", "validation_status"):
            if str(row.get(key, "")).strip().lower() in synthetic_values:
                return True
    return False


def _source_values(rows: list[dict[str, Any]], key: str) -> set[str]:
    return {str(row.get(key, "")).strip() for row in rows if str(row.get(key, "")).strip()}


def _block_manifest(manifest_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["block"]: row for row in manifest_rows}


def _consumer_for(block: str) -> str:
    return {
        "acoustic_dose": "DN45/DN46",
        "safety": "DN45/DN46",
        "mechanosensitive_channel": "DN47",
        "cell_type_response": "DN42/DN48",
        "subtype_ratio": "DN43",
        "pc_dn_io_loop": "DN43",
        "confound_healthy_cost": "DN40/DN49",
    }[block]


def _software_pass_for_block(block: str, rows: list[dict[str, Any]]) -> bool:
    if not rows:
        return False
    if block == "mechanosensitive_channel":
        return _source_values(rows, "provenance_type") <= {"synthetic_complete"} and bool(rows)
    if block == "cell_type_response":
        return _source_values(rows, "source_type") <= {"synthetic"} and bool(rows)
    if block in {"acoustic_dose", "safety"}:
        return _source_values(rows, "source_type") <= {"synthetic_demo"} and bool(rows)
    if block in {"subtype_ratio", "pc_dn_io_loop", "confound_healthy_cost"}:
        values = _source_values(rows, "source_type")
        return bool(values) and all(value.startswith("synthetic") or value == "software_path" for value in values)
    return False


def build_block_audits(data_pack_dir: Path = DN50_DIR) -> tuple[list[DryRunBlockAudit], dict[str, Any]]:
    manifest_rows = read_rows(Path(data_pack_dir) / "real_input_data_pack_manifest.csv")
    manifest = _block_manifest(manifest_rows)
    dn45 = _load_module(DN45_RUN, "dn45_for_dn51")
    dn47 = _load_module(DN47_RUN, "dn47_for_dn51")
    dn42 = _load_module(DN42_RUN, "dn42_for_dn51")
    dn43 = _load_module(DN43_RUN, "dn43_for_dn51")

    audits: list[DryRunBlockAudit] = []
    shadow: dict[str, Any] = {}

    for block in (
        "acoustic_dose",
        "safety",
        "mechanosensitive_channel",
        "cell_type_response",
        "subtype_ratio",
        "pc_dn_io_loop",
        "confound_healthy_cost",
    ):
        template_file = manifest[block]["template_file"]
        rows = read_rows(_template_path(data_pack_dir, template_file))
        synthetic = _has_synthetic(rows)
        real_pass = False
        rejection = "missing_rows" if not rows else ""
        if block == "acoustic_dose":
            audit = dn45.audit_acoustic_import(rows)
            shadow["acoustic_audit"] = asdict(audit)
            real_pass = bool(audit.acoustic_import_gate_pass)
            rejection = audit.rejection_reasons
        elif block == "safety":
            audit = dn45.audit_safety_import(rows)
            shadow["safety_audit"] = asdict(audit)
            real_pass = bool(audit.safety_import_gate_pass)
            rejection = audit.rejection_reasons
        elif block == "mechanosensitive_channel":
            fit_audits = dn47.audit_parameter_rows(rows)
            _traces, summaries = dn47.compute_current_traces(rows, fit_audits, real_only=True)
            shadow["channel_fit_audits"] = [asdict(row) for row in fit_audits]
            shadow["channel_current_summaries"] = [asdict(row) for row in summaries]
            real_pass = all(row.may_generate_current_for_real_mechanism for row in fit_audits) and any(row.peak_abs_current_pA > 0 for row in summaries)
            rejection = ";".join(row.rejection_reasons for row in fit_audits if row.rejection_reasons)
        elif block == "cell_type_response":
            ingest_audits, _prov, _fit = dn42.build_ingest_audit(rows)
            shadow["response_ingest_audits"] = [asdict(row) for row in ingest_audits]
            real_pass = all(row.real_evidence_gate_pass for row in ingest_audits)
            rejection = ";".join(row.rejection_reasons for row in ingest_audits if row.rejection_reasons)
        elif block == "subtype_ratio":
            subtype_audits, _summary = dn43.audit_subtype_rows(rows)
            shadow["subtype_audits"] = [asdict(row) for row in subtype_audits]
            real_pass = all(row.gate_pass for row in subtype_audits)
            rejection = ";".join(row.rejection_reasons for row in subtype_audits if row.rejection_reasons)
        elif block == "pc_dn_io_loop":
            loop_audits, _summary = dn43.audit_loop_rows(rows)
            shadow["loop_audits"] = [asdict(row) for row in loop_audits]
            real_pass = all(row.gate_pass for row in loop_audits)
            rejection = ";".join(row.rejection_reasons for row in loop_audits if row.rejection_reasons)
        elif block == "confound_healthy_cost":
            required = {
                "control_session_id",
                "condition",
                "sham_matched",
                "auditory_control_matched",
                "somatosensory_control_matched",
                "offtarget_stimulation_control",
                "normal_tus_healthy_cost_score",
                "source_type",
            }
            missing = [field for field in required if not rows or any(str(row.get(field, "")).strip() == "" for row in rows)]
            real_sources = _source_values(rows, "source_type") <= {"experimental_fit", "validated_high_fidelity_model"} and bool(rows)
            real_pass = not missing and real_sources
            reasons = []
            if not rows:
                reasons.append("missing_rows")
            if missing:
                reasons.append("missing_required_fields")
            if not real_sources:
                reasons.append("missing_real_or_validated_provenance")
            rejection = ";".join(reasons)
        audits.append(
            DryRunBlockAudit(
                block=block,
                template_file=template_file,
                row_count=len(rows),
                consumer=_consumer_for(block),
                real_gate_pass=real_pass and not synthetic,
                software_path_pass=_software_pass_for_block(block, rows),
                synthetic_rows_detected=synthetic,
                rejection_reasons=rejection,
                next_required_action=manifest[block]["next_action"],
            )
        )
    return audits, shadow


def build_gate_summaries(block_audits: list[DryRunBlockAudit]) -> list[DryRunGateSummary]:
    by_block = {row.block: row for row in block_audits}
    gates = [
        ("acoustic_safety_context", ("acoustic_dose", "safety")),
        ("mechanosensitive_channel_current", ("mechanosensitive_channel",)),
        ("cell_type_response_bridge", ("cell_type_response", "mechanosensitive_channel")),
        ("subtype_loop_evidence", ("subtype_ratio", "pc_dn_io_loop")),
        ("confound_and_healthy_cost_controls", ("confound_healthy_cost",)),
    ]
    out: list[DryRunGateSummary] = []
    for gate, blocks in gates:
        selected = [by_block[block] for block in blocks]
        real_pass = all(row.real_gate_pass for row in selected)
        software_pass = all(row.software_path_pass for row in selected)
        rejections = ";".join(f"{row.block}:{row.rejection_reasons}" for row in selected if row.rejection_reasons)
        out.append(
            DryRunGateSummary(
                gate_name=gate,
                contributing_blocks=";".join(blocks),
                real_gate_pass=real_pass,
                software_path_pass=software_pass,
                rejection_reasons="" if real_pass else rejections,
            )
        )
    return out


def build_summary(
    block_audits: list[DryRunBlockAudit],
    gate_summaries: list[DryRunGateSummary],
    *,
    seed: int,
    data_pack_dir: Path,
) -> dict[str, Any]:
    dn50 = read_json(Path(data_pack_dir) / "dn50_real_input_data_pack_template_summary.json")
    all_real = all(row.real_gate_pass for row in gate_summaries)
    all_software = all(row.software_path_pass for row in gate_summaries)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "data_pack_dir": str(data_pack_dir),
        "claim_boundary": "real-input pack ingest dryrun only; no network rerun and no mechanism pass",
        "dn50_template_count": dn50.get("template_count", 0),
        "block_count": len(block_audits),
        "gate_count": len(gate_summaries),
        "empty_block_count": sum(1 for row in block_audits if row.row_count == 0),
        "real_block_pass_count": sum(1 for row in block_audits if row.real_gate_pass),
        "software_block_pass_count": sum(1 for row in block_audits if row.software_path_pass),
        "synthetic_rows_detected": any(row.synthetic_rows_detected for row in block_audits),
        "all_real_dryrun_gates_pass": all_real,
        "all_software_path_gates_pass": all_software,
        "ready_for_real_biophysical_network_rerun": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "dryrun_pass_counted_as_real_evidence": False,
        "blocked_blocks": [row.block for row in block_audits if not row.real_gate_pass],
        "blocked_gates": [row.gate_name for row in gate_summaries if not row.real_gate_pass],
        "next_required_action": [
            "Fill DN50 templates with real or validated high-fidelity rows.",
            "Rerun DN45/DN46, DN47, DN42/DN48, DN43, and DN49 after real rows are supplied.",
            "Keep software-path dryruns separate from real mechanism evidence.",
        ],
    }


def build_report_zh(summary: dict[str, Any], block_audits: list[DryRunBlockAudit], gate_summaries: list[DryRunGateSummary]) -> str:
    block_rows = "\n".join(
        f"| {row.block} | {row.row_count} | {row.consumer} | {row.real_gate_pass} | {row.software_path_pass} | {row.synthetic_rows_detected} | {row.rejection_reasons or 'pass'} |"
        for row in block_audits
    )
    gate_rows = "\n".join(
        f"| {row.gate_name} | {row.contributing_blocks} | {row.real_gate_pass} | {row.software_path_pass} | {row.rejection_reasons or 'pass'} |"
        for row in gate_summaries
    )
    return f"""# DN51：真实输入数据包 ingest dryrun

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN51 验证 DN50 的 7 类模板能否被现有 gate 链消费。当前：

- empty_block_count: `{summary['empty_block_count']}`
- real_block_pass_count: `{summary['real_block_pass_count']}/{summary['block_count']}`
- software_block_pass_count: `{summary['software_block_pass_count']}/{summary['block_count']}`
- all_real_dryrun_gates_pass: `{summary['all_real_dryrun_gates_pass']}`
- all_software_path_gates_pass: `{summary['all_software_path_gates_pass']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，DN51 只证明数据包接口是否能接入，不产生真实机制结论。

## 2. Block dryrun

| block | rows | consumer | real pass | software pass | synthetic detected | rejection |
| --- | ---: | --- | --- | --- | --- | --- |
{block_rows}

## 3. Gate dryrun

| gate | blocks | real pass | software pass | rejection |
| --- | --- | --- | --- | --- |
{gate_rows}

## 4. 边界

空模板必须 blocked；synthetic rows 只能作为 software-path dryrun；即使 software-path 全部通过，也不能写成真实机制 pass。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN51 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN51 是 ingest dryrun，不运行网络。
- dryrun pass 不等于真实机制 pass。
- synthetic rows 不计入真实证据。
- 当前 `ready_for_real_biophysical_network_rerun = false`，`mechanism_calibrated_accepted_count = 0`。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    data_pack_dir: Path = DN50_DIR,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    block_audits, shadow = build_block_audits(Path(data_pack_dir))
    gate_summaries = build_gate_summaries(block_audits)
    summary = build_summary(block_audits, gate_summaries, seed=seed, data_pack_dir=Path(data_pack_dir))
    outputs = {
        "block_audit": write_csv(output_dir / "dn51_data_pack_block_dryrun_audit.csv", block_audits),
        "gate_summary": write_csv(output_dir / "dn51_data_pack_gate_dryrun_summary.csv", gate_summaries),
        "consumer_shadow": str(output_dir / "dn51_consumer_shadow_audits.json"),
        "summary": str(output_dir / "dn51_real_input_pack_ingest_dryrun_summary.json"),
        "report": str(output_dir / "dn51_real_input_pack_ingest_dryrun_report_zh.md"),
        "boundary": str(output_dir / "dn51_real_input_pack_ingest_dryrun_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["consumer_shadow"]), shadow)
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, block_audits, gate_summaries), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "data_pack_dir": str(data_pack_dir),
            "source_files": {
                "dn50_manifest": str(Path(data_pack_dir) / "real_input_data_pack_manifest.csv"),
                "dn50_summary": str(Path(data_pack_dir) / "dn50_real_input_data_pack_template_summary.json"),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--data-pack-dir", type=Path, default=DN50_DIR)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed), data_pack_dir=args.data_pack_dir)
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
