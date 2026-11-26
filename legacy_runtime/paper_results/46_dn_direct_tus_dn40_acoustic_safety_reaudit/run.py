#!/usr/bin/env python3
"""DN46: re-audit DN40 with DN45 acoustic/safety real-input rows.

This branch connects the DN45 acoustic/safety import gate back to the DN40
real-input package contract.  It intentionally does not invoke a network rerun:
passing acoustic and safety rows can only update the first two DN40 blocks, and
it cannot replace DN41-DN44 channel, response, subtype/loop, and integrated
mechanism gates.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "46_dn_direct_tus_dn40_acoustic_safety_reaudit"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 460001

DN40_RUN = PROJECT_ROOT / "paper_results" / "40_dn_direct_tus_real_input_package_contract" / "run.py"
DN45_RUN = PROJECT_ROOT / "paper_results" / "45_dn_direct_tus_acoustic_safety_real_input_import" / "run.py"
DN44_SUMMARY = PROJECT_ROOT / "paper_results" / "44_dn_direct_tus_integrated_true_mechanism_rerun_gate" / "dn44_integrated_true_mechanism_rerun_gate_summary.json"

DEFAULT_ACOUSTIC_INPUT = MODULE_DIR / "dn46_acoustic_real_input.csv"
DEFAULT_SAFETY_INPUT = MODULE_DIR / "dn46_safety_real_input.csv"
DEFAULT_RESPONSE_INPUT = MODULE_DIR / "dn46_cell_type_response_input.csv"
DEFAULT_CONTROL_INPUT = MODULE_DIR / "dn46_confound_control_input.csv"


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


def _summary_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _block_status(package_audits: list[Any]) -> dict[str, bool]:
    return {audit.block: bool(audit.gate_pass) for audit in package_audits}


def _rejection_status(package_audits: list[Any]) -> dict[str, str]:
    return {audit.block: str(audit.rejection_reasons) for audit in package_audits}


def build_summary(
    *,
    seed: int,
    acoustic_input: Path,
    safety_input: Path,
    response_input: Path,
    control_input: Path,
    acoustic_import: Any,
    safety_import: Any,
    package_audits: list[Any],
    acoustic_rows: list[dict[str, Any]],
    safety_rows: list[dict[str, Any]],
    response_rows: list[dict[str, Any]],
    control_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    block_status = _block_status(package_audits)
    dn44 = _summary_json(DN44_SUMMARY)
    all_dn40_blocks_pass = all(block_status.values())
    acoustic_safety_blocks_pass = block_status.get("acoustic_dose", False) and block_status.get("safety", False)
    upstream_integrated_ready = bool(dn44.get("ready_for_integrated_rerun", False))
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": (
            "DN40 acoustic/safety re-audit only; it cannot create mechanism-calibrated DN direct TUS windows "
            "without DN41-DN44 passing."
        ),
        "input_paths": {
            "acoustic": str(acoustic_input),
            "safety": str(safety_input),
            "cell_type_response": str(response_input),
            "confound_controls": str(control_input),
        },
        "input_row_counts": {
            "acoustic": len(acoustic_rows),
            "safety": len(safety_rows),
            "cell_type_response": len(response_rows),
            "confound_controls": len(control_rows),
        },
        "dn45_import_gate_status": {
            "acoustic_import_gate_pass": bool(acoustic_import.acoustic_import_gate_pass),
            "safety_import_gate_pass": bool(safety_import.safety_import_gate_pass),
            "acoustic_safety_import_pass": bool(acoustic_import.acoustic_import_gate_pass and safety_import.safety_import_gate_pass),
        },
        "dn45_rejection_reasons": {
            "acoustic": str(acoustic_import.rejection_reasons),
            "safety": str(safety_import.rejection_reasons),
        },
        "dn40_reaudited_block_gate_status": block_status,
        "dn40_reaudited_rejection_by_block": _rejection_status(package_audits),
        "dn40_reaudited_acoustic_safety_blocks_pass": acoustic_safety_blocks_pass,
        "dn40_reaudited_all_real_input_blocks_pass": all_dn40_blocks_pass,
        "dn44_ready_for_integrated_rerun_before_dn46": upstream_integrated_ready,
        "ready_for_integrated_true_mechanism_rerun_after_dn46": bool(all_dn40_blocks_pass and upstream_integrated_ready),
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "dn41_to_dn44_required_before_mechanism": True,
        "next_required_action": [
            "Provide real DN_E/DN_I_local/DN_I_NO cell-type TUS response rows through DN42.",
            "Provide mechanosensitive pressure-to-current channel fits through DN41.",
            "Provide subtype/PC-DN-IO loop evidence through DN43.",
            "Re-run DN44 only after the above gates and DN40 package blocks pass.",
        ],
    }


def build_report_zh(summary: dict[str, Any], package_audits: list[Any]) -> str:
    rows = "\n".join(
        f"| {audit.block} | {audit.gate_pass} | {audit.present_required_field_count}/{audit.required_field_count} | {audit.rejection_reasons or 'pass'} |"
        for audit in package_audits
    )
    return f"""# DN46：DN40 声学/安全输入重审

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN46 将 DN45 的 acoustic/safety real-input import 接回 DN40 real-input package contract。当前结果为：

- DN45 acoustic import pass: `{summary['dn45_import_gate_status']['acoustic_import_gate_pass']}`
- DN45 safety import pass: `{summary['dn45_import_gate_status']['safety_import_gate_pass']}`
- DN40 re-audited acoustic+safety pass: `{summary['dn40_reaudited_acoustic_safety_blocks_pass']}`
- DN40 re-audited all blocks pass: `{summary['dn40_reaudited_all_real_input_blocks_pass']}`
- ready for integrated true-mechanism rerun: `{summary['ready_for_integrated_true_mechanism_rerun_after_dn46']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，DN46 只解决“声场剂量与安全输入能否进入 DN40 包审查”的接口问题；它不产生新的 DN direct TUS 双向调控窗口，也不能替代 DN41-DN44。

## 2. DN40 block re-audit

| block | gate pass | required fields present | rejection |
| --- | --- | ---: | --- |
{rows}

## 3. 机制边界

若 acoustic/safety 两块通过，只能说明 skull-aware 或等效真实声学剂量与热/机械安全指标已经具备可审计输入。真实 DN 双向生物物理机制仍需要：

- DN_E / DN_I_local / DN_I_NO 的真实细胞类型 TUS 响应；
- TRPC6/Piezo 或其他机械敏感通道的 pressure-to-current 参数拟合；
- DN_I_local / DN_I_NO 分型比例与 PC-DN-IO 闭环证据；
- sham、auditory/somatosensory、off-target 控制；
- DN44 integrated gate 通过后才允许重跑网络并报告 mechanism-calibrated candidates。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN46 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN46 是 DN40 acoustic/safety block 的重审层，不是网络仿真层。
- DN45 先作为 provenance gate；`synthetic_demo` 即使字段完整，也不得让 DN40 acoustic/safety blocks 通过。
- 即使 DN40 四个输入块在软件路径中全部通过，仍不能绕过 DN41-DN44。
- `mechanism_calibrated_accepted_count` 固定为 0，直到真实通道、细胞类型响应、分型/环路和 integrated rerun gate 全部通过。
- 当前结论只能写为：真实机制输入门控更完整；不能写为 DN direct TUS 已实现真实生物物理双向调控。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    acoustic_input: Path = DEFAULT_ACOUSTIC_INPUT,
    safety_input: Path = DEFAULT_SAFETY_INPUT,
    response_input: Path = DEFAULT_RESPONSE_INPUT,
    control_input: Path = DEFAULT_CONTROL_INPUT,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dn40 = _load_module(DN40_RUN, "dn40_real_input_package_contract_for_dn46")
    dn45 = _load_module(DN45_RUN, "dn45_acoustic_safety_import_for_dn46")

    acoustic_rows = read_rows(Path(acoustic_input))
    safety_rows = read_rows(Path(safety_input))
    response_rows = read_rows(Path(response_input))
    control_rows = read_rows(Path(control_input))

    acoustic_import = dn45.audit_acoustic_import(acoustic_rows)
    safety_import = dn45.audit_safety_import(safety_rows)

    effective_acoustic_rows = acoustic_rows if acoustic_import.acoustic_import_gate_pass else []
    effective_safety_rows = safety_rows if safety_import.safety_import_gate_pass else []
    schema = dn40.build_package_schema()
    package_audits = dn40.audit_package(
        schema,
        acoustic_rows=effective_acoustic_rows,
        safety_rows=effective_safety_rows,
        response_rows=response_rows,
        control_rows=control_rows,
    )
    summary = build_summary(
        seed=seed,
        acoustic_input=Path(acoustic_input),
        safety_input=Path(safety_input),
        response_input=Path(response_input),
        control_input=Path(control_input),
        acoustic_import=acoustic_import,
        safety_import=safety_import,
        package_audits=package_audits,
        acoustic_rows=acoustic_rows,
        safety_rows=safety_rows,
        response_rows=response_rows,
        control_rows=control_rows,
    )

    outputs = {
        "dn45_acoustic_import_audit": write_csv(output_dir / "dn46_dn45_acoustic_import_audit.csv", [acoustic_import]),
        "dn45_safety_import_audit": write_csv(output_dir / "dn46_dn45_safety_import_audit.csv", [safety_import]),
        "reaudited_package_audit": write_csv(output_dir / "dn46_reaudited_package_audit.csv", package_audits),
        "summary": str(output_dir / "dn46_dn40_acoustic_safety_reaudit_summary.json"),
        "report": str(output_dir / "dn46_dn40_acoustic_safety_reaudit_report_zh.md"),
        "boundary": str(output_dir / "dn46_dn40_acoustic_safety_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, package_audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_modules": {
                "dn40_run": str(DN40_RUN),
                "dn45_run": str(DN45_RUN),
                "dn44_summary": str(DN44_SUMMARY),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--acoustic-input", type=Path, default=DEFAULT_ACOUSTIC_INPUT)
    parser.add_argument("--safety-input", type=Path, default=DEFAULT_SAFETY_INPUT)
    parser.add_argument("--response-input", type=Path, default=DEFAULT_RESPONSE_INPUT)
    parser.add_argument("--control-input", type=Path, default=DEFAULT_CONTROL_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        acoustic_input=args.acoustic_input,
        safety_input=args.safety_input,
        response_input=args.response_input,
        control_input=args.control_input,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
