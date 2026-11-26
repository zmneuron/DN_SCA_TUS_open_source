#!/usr/bin/env python3
"""DN48 cell-type response real-calibration bridge.

DN48 connects two upstream gates without replacing either of them:

1. DN47 mechanosensitive channel equation engine.
2. DN42 DN_E/DN_I_local/DN_I_NO response-data ingest.

Both sides must carry real provenance before this bridge can mark the response
surface as ready for later integrated network reruns.  The default state stays
blocked because no real DN-specific response rows or channel-fit rows are
present in the workspace.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "48_dn_direct_tus_cell_type_response_real_calibration_bridge"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 480001

DN42_RUN = PROJECT_ROOT / "paper_results" / "42_dn_direct_tus_cell_type_response_data_ingest" / "run.py"
DN47_RUN = PROJECT_ROOT / "paper_results" / "47_dn_direct_tus_mechanosensitive_channel_equation_engine" / "run.py"
DN44_SUMMARY = PROJECT_ROOT / "paper_results" / "44_dn_direct_tus_integrated_true_mechanism_rerun_gate" / "dn44_integrated_true_mechanism_rerun_gate_summary.json"
DN46_SUMMARY = PROJECT_ROOT / "paper_results" / "46_dn_direct_tus_dn40_acoustic_safety_reaudit" / "dn46_dn40_acoustic_safety_reaudit_summary.json"

DEFAULT_RESPONSE_INPUT = MODULE_DIR / "dn48_cell_type_response_rows.csv"
DEFAULT_CHANNEL_INPUT = MODULE_DIR / "dn48_channel_fit_parameters.csv"

CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")


@dataclass(frozen=True)
class ResponseBridgeAuditRow:
    cell_type: str
    dn42_real_response_pass: bool
    dn47_real_channel_current_pass: bool
    channel_pairs_with_real_current: int
    response_rows: int
    response_pressure_min_kpa: float | str
    response_pressure_max_kpa: float | str
    channel_pressure_min_kpa: float | str
    channel_pressure_max_kpa: float | str
    pressure_overlap_pass: bool
    controls_pass: bool
    bridge_pass: bool
    rejection_reasons: str


@dataclass(frozen=True)
class ResponseCalibrationReadinessRow:
    gate_name: str
    gate_pass: bool
    evidence_source: str
    rejection_reasons: str
    next_required_action: str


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


def write_csv(path: Path, rows: Iterable[dict[str, Any]]) -> str:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return str(path)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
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


def _summary_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _float_values(rows: list[dict[str, Any]], key: str) -> list[float]:
    out: list[float] = []
    for row in rows:
        try:
            out.append(float(row.get(key, "")))
        except (TypeError, ValueError):
            continue
    return out


def _bool_value(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def _range_or_blank(values: list[float]) -> tuple[float | str, float | str]:
    if not values:
        return "", ""
    return min(values), max(values)


def _ranges_overlap(a_min: float | str, a_max: float | str, b_min: float | str, b_max: float | str) -> bool:
    if "" in {a_min, a_max, b_min, b_max}:
        return False
    return float(a_min) <= float(b_max) and float(b_min) <= float(a_max)


def _build_response_cell_index(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {cell: [row for row in rows if row.get("cell_type") == cell] for cell in CELL_TYPES}


def build_bridge_audit(
    *,
    response_rows: list[dict[str, Any]],
    dn42_ingest_audits: list[Any],
    dn47_current_summaries: list[Any],
) -> list[ResponseBridgeAuditRow]:
    response_by_cell = _build_response_cell_index(response_rows)
    ingest_by_cell = {row.cell_type: row for row in dn42_ingest_audits}
    current_by_cell: dict[str, list[Any]] = {cell: [] for cell in CELL_TYPES}
    for row in dn47_current_summaries:
        if row.cell_type in current_by_cell:
            current_by_cell[row.cell_type].append(row)

    out: list[ResponseBridgeAuditRow] = []
    for cell_type in CELL_TYPES:
        response_part = response_by_cell[cell_type]
        ingest = ingest_by_cell[cell_type]
        currents = current_by_cell[cell_type]
        real_current_rows = [
            row
            for row in currents
            if row.evidence_level == "real_mechanism_candidate" and row.peak_abs_current_pA > 0.0
        ]
        response_pressures = _float_values(response_part, "local_pressure_kpa")
        channel_p_min, channel_p_max = _range_or_blank([row.pressure_kpa_max for row in real_current_rows if row.pressure_kpa_max > 0])
        response_p_min, response_p_max = _range_or_blank(response_pressures)
        controls_pass = bool(response_part) and any(_bool_value(row.get("sham_matched")) for row in response_part) and any(
            _bool_value(row.get("auditory_control_matched")) for row in response_part
        )
        dn42_pass = bool(ingest.real_evidence_gate_pass)
        dn47_pass = len(real_current_rows) >= 1
        pressure_overlap = _ranges_overlap(response_p_min, response_p_max, channel_p_min, channel_p_max)
        reasons: list[str] = []
        if not dn42_pass:
            reasons.append("dn42_real_response_gate_failed")
        if not dn47_pass:
            reasons.append("dn47_real_channel_current_missing")
        if not pressure_overlap:
            reasons.append("response_channel_pressure_overlap_missing")
        if not controls_pass:
            reasons.append("sham_or_auditory_control_missing")
        out.append(
            ResponseBridgeAuditRow(
                cell_type=cell_type,
                dn42_real_response_pass=dn42_pass,
                dn47_real_channel_current_pass=dn47_pass,
                channel_pairs_with_real_current=len(real_current_rows),
                response_rows=len(response_part),
                response_pressure_min_kpa=response_p_min,
                response_pressure_max_kpa=response_p_max,
                channel_pressure_min_kpa=channel_p_min,
                channel_pressure_max_kpa=channel_p_max,
                pressure_overlap_pass=pressure_overlap,
                controls_pass=controls_pass,
                bridge_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
            )
        )
    return out


def build_readiness_rows(
    bridge_rows: list[ResponseBridgeAuditRow],
    *,
    dn42_summary: dict[str, Any],
    dn47_summary: dict[str, Any],
    dn46_summary: dict[str, Any],
    dn44_summary: dict[str, Any],
) -> list[ResponseCalibrationReadinessRow]:
    dn42_pass = bool(dn42_summary.get("response_real_evidence_pass_all_cell_types", False))
    dn47_pass = bool(dn47_summary.get("may_update_dn41_real_channel_gate", False))
    bridge_pass = all(row.bridge_pass for row in bridge_rows)
    dn46_pass = bool(dn46_summary.get("dn40_reaudited_all_real_input_blocks_pass", False))
    dn44_ready = bool(dn44_summary.get("ready_for_integrated_rerun", False))
    return [
        ResponseCalibrationReadinessRow(
            "DN42_cell_type_response_real_evidence",
            dn42_pass,
            "DN42 ingest summary",
            "" if dn42_pass else "DN_E/DN_I_local/DN_I_NO response rows missing or not real-provenance",
            "Provide experimental_fit or validated_high_fidelity_model response rows with sham/auditory/heldout controls.",
        ),
        ResponseCalibrationReadinessRow(
            "DN47_real_channel_current",
            dn47_pass,
            "DN47 channel equation summary",
            "" if dn47_pass else "TRPC6/Piezo real channel fits missing or no real nonzero current",
            "Provide DN-specific channel-fit rows for all channel-celltype pairs.",
        ),
        ResponseCalibrationReadinessRow(
            "DN48_response_channel_bridge",
            bridge_pass,
            "DN48 bridge audit",
            "" if bridge_pass else "cell-type response and channel current evidence do not jointly pass",
            "Match response rows and channel currents by cell type, dose range, and controls.",
        ),
        ResponseCalibrationReadinessRow(
            "DN46_real_input_package_context",
            dn46_pass,
            "DN46 reaudited package summary",
            "" if dn46_pass else "full DN40 input package remains incomplete",
            "Complete acoustic/safety/cell-response/confound input package.",
        ),
        ResponseCalibrationReadinessRow(
            "DN44_integrated_rerun_gate",
            dn44_ready,
            "DN44 integrated gate",
            "" if dn44_ready else "integrated upstream gates still closed",
            "Only rerun network after DN40-DN43 plus response/channel bridge all pass.",
        ),
    ]


def build_summary(
    bridge_rows: list[ResponseBridgeAuditRow],
    readiness_rows: list[ResponseCalibrationReadinessRow],
    *,
    seed: int,
    response_input: Path,
    channel_input: Path,
    dn42_summary: dict[str, Any],
    dn47_summary: dict[str, Any],
) -> dict[str, Any]:
    bridge_pass = all(row.bridge_pass for row in bridge_rows)
    all_readiness_pass = all(row.gate_pass for row in readiness_rows)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "response_input": str(response_input),
        "channel_input": str(channel_input),
        "claim_boundary": (
            "cell-type response/channel bridge only; does not run network or claim treatment efficacy."
        ),
        "cell_type_bridge_pass_all": bridge_pass,
        "passed_cell_types": [row.cell_type for row in bridge_rows if row.bridge_pass],
        "blocked_cell_types": [row.cell_type for row in bridge_rows if not row.bridge_pass],
        "response_surface_ready_for_real_mechanism": bridge_pass,
        "all_readiness_gates_pass": all_readiness_pass,
        "dn42_response_real_evidence_pass_all_cell_types": dn42_summary.get("response_real_evidence_pass_all_cell_types", False),
        "dn47_may_update_real_channel_gate": dn47_summary.get("may_update_dn41_real_channel_gate", False),
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "rejection_by_cell_type": {row.cell_type: row.rejection_reasons for row in bridge_rows},
        "next_required_action": [
            "Provide real DN cell-type response rows if DN42 is blocked.",
            "Provide real DN mechanosensitive channel fits if DN47 is blocked.",
            "Ensure response pressures overlap the channel fit pressure domain.",
            "Keep network rerun blocked until DN44 integrated gate passes.",
        ],
    }


def build_report_zh(summary: dict[str, Any], bridge_rows: list[ResponseBridgeAuditRow], readiness_rows: list[ResponseCalibrationReadinessRow]) -> str:
    bridge_table = "\n".join(
        f"| {row.cell_type} | {row.dn42_real_response_pass} | {row.dn47_real_channel_current_pass} | {row.channel_pairs_with_real_current} | {row.pressure_overlap_pass} | {row.controls_pass} | {row.bridge_pass} | {row.rejection_reasons or 'pass'} |"
        for row in bridge_rows
    )
    readiness_table = "\n".join(
        f"| {row.gate_name} | {row.gate_pass} | {row.rejection_reasons or 'pass'} | {row.next_required_action} |"
        for row in readiness_rows
    )
    return f"""# DN48：细胞类型响应真实校准桥接层

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN48 将 DN47 的 TRPC6/Piezo 通道电流方程层与 DN42 的 DN_E/DN_I_local/DN_I_NO 细胞类型响应数据接入层桥接。当前结果：

- cell_type_bridge_pass_all: `{summary['cell_type_bridge_pass_all']}`
- response_surface_ready_for_real_mechanism: `{summary['response_surface_ready_for_real_mechanism']}`
- all_readiness_gates_pass: `{summary['all_readiness_gates_pass']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能将 DN direct TUS 的 proxy 双向候选写成真实生物物理机制结果。DN48 的价值是明确：真实通道电流和真实细胞类型响应必须同时存在、同一细胞类型匹配、压力范围重叠、控制条件完整，才允许进入后续 integrated network rerun。

## 2. Cell-type bridge audit

| cell type | DN42 real response | DN47 real current | current pairs | pressure overlap | controls pass | bridge pass | rejection |
| --- | --- | --- | ---: | --- | --- | --- | --- |
{bridge_table}

## 3. Readiness gates

| gate | pass | rejection | next action |
| --- | --- | --- | --- |
{readiness_table}

## 4. 机制边界

DN48 不拟合网络权重，不根据 DN_E final firing rate 反推通道参数，也不产生新的治疗结论。其唯一作用是把“通道机制证据”和“细胞类型响应证据”合并成一个可审计的准入门。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN48 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN48 是 bridge gate，不是网络仿真。
- DN47 真实通道电流不能替代 DN42 细胞类型响应。
- DN42 真实响应不能替代 DN47 通道参数。
- synthetic/software-path rows 不计入真实机制。
- 当前 `mechanism_calibrated_accepted_count = 0`，直到 DN44 integrated gate 允许重跑网络。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    response_input: Path = DEFAULT_RESPONSE_INPUT,
    channel_input: Path = DEFAULT_CHANNEL_INPUT,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dn42 = _load_module(DN42_RUN, "dn42_for_dn48")
    dn47 = _load_module(DN47_RUN, "dn47_for_dn48")
    response_rows = read_rows(Path(response_input))
    channel_rows = read_rows(Path(channel_input))

    dn42_audits, dn42_provenance, _fit_payload = dn42.build_ingest_audit(response_rows)
    dn42_summary = dn42.build_summary(dn42_audits, response_rows, seed=seed, input_path=Path(response_input))
    dn47_audits = dn47.audit_parameter_rows(channel_rows)
    _traces, dn47_trace_summaries = dn47.compute_current_traces(channel_rows, dn47_audits, real_only=True)
    dn47_summary = dn47.build_summary(dn47_audits, dn47_trace_summaries, seed=seed, parameter_input=Path(channel_input), real_only=True)

    bridge_rows = build_bridge_audit(
        response_rows=response_rows,
        dn42_ingest_audits=dn42_audits,
        dn47_current_summaries=dn47_trace_summaries,
    )
    readiness_rows = build_readiness_rows(
        bridge_rows,
        dn42_summary=dn42_summary,
        dn47_summary=dn47_summary,
        dn46_summary=_summary_json(DN46_SUMMARY),
        dn44_summary=_summary_json(DN44_SUMMARY),
    )
    summary = build_summary(
        bridge_rows,
        readiness_rows,
        seed=seed,
        response_input=Path(response_input),
        channel_input=Path(channel_input),
        dn42_summary=dn42_summary,
        dn47_summary=dn47_summary,
    )
    outputs = {
        "bridge_audit": write_csv(output_dir / "dn48_response_channel_bridge_audit.csv", [asdict(row) for row in bridge_rows]),
        "readiness_gates": write_csv(output_dir / "dn48_response_calibration_readiness_gates.csv", [asdict(row) for row in readiness_rows]),
        "dn42_ingest_audit_shadow": write_csv(output_dir / "dn48_dn42_ingest_audit_shadow.csv", [asdict(row) for row in dn42_audits]),
        "dn42_dataset_provenance_shadow": write_csv(output_dir / "dn48_dn42_dataset_provenance_shadow.csv", [asdict(row) for row in dn42_provenance]),
        "dn47_fit_audit_shadow": write_csv(output_dir / "dn48_dn47_fit_audit_shadow.csv", [asdict(row) for row in dn47_audits]),
        "dn47_current_summary_shadow": write_csv(output_dir / "dn48_dn47_current_summary_shadow.csv", [asdict(row) for row in dn47_trace_summaries]),
        "summary": str(output_dir / "dn48_response_real_calibration_bridge_summary.json"),
        "report": str(output_dir / "dn48_response_real_calibration_bridge_report_zh.md"),
        "boundary": str(output_dir / "dn48_response_real_calibration_bridge_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, bridge_rows, readiness_rows), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_modules": {
                "dn42_run": str(DN42_RUN),
                "dn47_run": str(DN47_RUN),
                "dn44_summary": str(DN44_SUMMARY),
                "dn46_summary": str(DN46_SUMMARY),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--response-input", type=Path, default=DEFAULT_RESPONSE_INPUT)
    parser.add_argument("--channel-input", type=Path, default=DEFAULT_CHANNEL_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        response_input=args.response_input,
        channel_input=args.channel_input,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
