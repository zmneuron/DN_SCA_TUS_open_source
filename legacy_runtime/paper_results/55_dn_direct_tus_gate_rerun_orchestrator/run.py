#!/usr/bin/env python3
"""DN55 controlled upstream-gate rerun orchestrator.

DN55 takes an external data pack, first runs the DN54 compliance checker, and
only if compliance passes does it rerun the upstream real-mechanism gates in an
isolated output directory.  It never invokes the DN direct TUS network and it
never upgrades a compliance pass into a mechanism-calibrated accepted window.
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


MODULE_NAME = "55_dn_direct_tus_gate_rerun_orchestrator"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 550001

DN50_DIR = PROJECT_ROOT / "paper_results" / "50_dn_direct_tus_real_input_data_pack_template"
DN54_RUN = PROJECT_ROOT / "paper_results" / "54_dn_direct_tus_real_data_pack_compliance_checker" / "run.py"
DN45_RUN = PROJECT_ROOT / "paper_results" / "45_dn_direct_tus_acoustic_safety_real_input_import" / "run.py"
DN46_RUN = PROJECT_ROOT / "paper_results" / "46_dn_direct_tus_dn40_acoustic_safety_reaudit" / "run.py"
DN47_RUN = PROJECT_ROOT / "paper_results" / "47_dn_direct_tus_mechanosensitive_channel_equation_engine" / "run.py"
DN42_RUN = PROJECT_ROOT / "paper_results" / "42_dn_direct_tus_cell_type_response_data_ingest" / "run.py"
DN48_RUN = PROJECT_ROOT / "paper_results" / "48_dn_direct_tus_cell_type_response_real_calibration_bridge" / "run.py"
DN43_RUN = PROJECT_ROOT / "paper_results" / "43_dn_direct_tus_subtype_loop_evidence_ingest" / "run.py"
DN49_RUN = PROJECT_ROOT / "paper_results" / "49_dn_direct_tus_integrated_preflight_dashboard" / "run.py"

PACK_FILES = {
    "acoustic_dose": "templates/acoustic_dose_real_input_template.csv",
    "safety": "templates/safety_real_input_template.csv",
    "mechanosensitive_channel": "templates/channel_fit_parameters_template.csv",
    "cell_type_response": "templates/cell_type_response_template.csv",
    "subtype_ratio": "templates/subtype_ratio_evidence_template.csv",
    "pc_dn_io_loop": "templates/pc_dn_io_loop_evidence_template.csv",
    "confound_healthy_cost": "templates/confound_healthy_cost_controls_template.csv",
}


@dataclass(frozen=True)
class OrchestratedGateRow:
    gate_name: str
    upstream_modules: str
    invoked: bool
    gate_pass: bool
    summary_path: str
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


def read_json(path: Path) -> dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pack_path(data_pack_dir: Path, block: str) -> Path:
    return Path(data_pack_dir) / PACK_FILES[block]


def _gate_row(
    gate_name: str,
    upstream_modules: str,
    invoked: bool,
    gate_pass: bool,
    summary_path: str,
    rejection_reasons: str,
    next_required_action: str,
) -> OrchestratedGateRow:
    return OrchestratedGateRow(
        gate_name=gate_name,
        upstream_modules=upstream_modules,
        invoked=invoked,
        gate_pass=bool(gate_pass),
        summary_path=summary_path,
        rejection_reasons="" if gate_pass else rejection_reasons,
        next_required_action=next_required_action,
    )


def run_upstream_gates(output_dir: Path, *, seed: int, data_pack_dir: Path) -> tuple[list[OrchestratedGateRow], dict[str, Any]]:
    dn45 = _load_module(DN45_RUN, "dn45_for_dn55")
    dn46 = _load_module(DN46_RUN, "dn46_for_dn55")
    dn47 = _load_module(DN47_RUN, "dn47_for_dn55")
    dn42 = _load_module(DN42_RUN, "dn42_for_dn55")
    dn48 = _load_module(DN48_RUN, "dn48_for_dn55")
    dn43 = _load_module(DN43_RUN, "dn43_for_dn55")
    dn49 = _load_module(DN49_RUN, "dn49_for_dn55")

    gate_rows: list[OrchestratedGateRow] = []
    shadow: dict[str, Any] = {}

    acoustic = pack_path(data_pack_dir, "acoustic_dose")
    safety = pack_path(data_pack_dir, "safety")
    channel = pack_path(data_pack_dir, "mechanosensitive_channel")
    response = pack_path(data_pack_dir, "cell_type_response")
    subtype = pack_path(data_pack_dir, "subtype_ratio")
    loop = pack_path(data_pack_dir, "pc_dn_io_loop")
    controls = pack_path(data_pack_dir, "confound_healthy_cost")

    dn45_payload = dn45.run_experiment(
        output_dir / "dn45_shadow",
        seed=seed,
        acoustic_input=acoustic,
        safety_input=safety,
    )
    dn45_summary = dn45_payload["summary"]
    shadow["dn45"] = dn45_summary
    gate_rows.append(
        _gate_row(
            "acoustic_safety_import",
            "DN45",
            True,
            bool(dn45_summary.get("acoustic_safety_import_pass", False)),
            dn45_payload["outputs"]["summary"],
            str(dn45_summary.get("rejection_reasons", {})),
            "Provide real skull-aware acoustic and safety rows.",
        )
    )

    dn46_payload = dn46.run_experiment(
        output_dir / "dn46_shadow",
        seed=seed,
        acoustic_input=acoustic,
        safety_input=safety,
        response_input=response,
        control_input=controls,
    )
    dn46_summary = dn46_payload["summary"]
    shadow["dn46"] = dn46_summary
    gate_rows.append(
        _gate_row(
            "real_input_package_reaudit",
            "DN46/DN40",
            True,
            bool(dn46_summary.get("dn40_reaudited_all_real_input_blocks_pass", False)),
            dn46_payload["outputs"]["summary"],
            str(dn46_summary.get("dn40_reaudited_rejection_by_block", {})),
            "Complete all DN40 real input blocks.",
        )
    )

    dn47_payload = dn47.run_experiment(
        output_dir / "dn47_shadow",
        seed=seed,
        parameter_input=channel,
        real_only=True,
    )
    dn47_summary = dn47_payload["summary"]
    shadow["dn47"] = dn47_summary
    gate_rows.append(
        _gate_row(
            "mechanosensitive_channel_current",
            "DN47",
            True,
            bool(dn47_summary.get("may_update_dn41_real_channel_gate", False)),
            dn47_payload["outputs"]["summary"],
            ";".join(dn47_summary.get("blocked_pairs", [])),
            "Provide DN-specific real/validated channel fits for all channel-celltype pairs.",
        )
    )

    dn42_payload = dn42.run_experiment(
        output_dir / "dn42_shadow",
        seed=seed,
        input_path=response,
    )
    dn42_summary = dn42_payload["summary"]
    shadow["dn42"] = dn42_summary
    gate_rows.append(
        _gate_row(
            "cell_type_response_ingest",
            "DN42",
            True,
            bool(dn42_summary.get("response_real_evidence_pass_all_cell_types", False)),
            dn42_payload["outputs"]["summary"],
            str(dn42_summary.get("rejection_by_cell_type", {})),
            "Provide DN_E/DN_I_local/DN_I_NO response rows with sham, auditory and heldout controls.",
        )
    )

    dn48_payload = dn48.run_experiment(
        output_dir / "dn48_shadow",
        seed=seed,
        response_input=response,
        channel_input=channel,
    )
    dn48_summary = dn48_payload["summary"]
    shadow["dn48"] = dn48_summary
    gate_rows.append(
        _gate_row(
            "response_channel_bridge",
            "DN48/DN42/DN47",
            True,
            bool(dn48_summary.get("response_surface_ready_for_real_mechanism", False)),
            dn48_payload["outputs"]["summary"],
            str(dn48_summary.get("rejection_by_cell_type", {})),
            "Match real response rows to real channel currents by cell type and pressure range.",
        )
    )

    dn43_payload = dn43.run_experiment(
        output_dir / "dn43_shadow",
        seed=seed,
        subtype_input=subtype,
        loop_input=loop,
    )
    dn43_summary = dn43_payload["summary"]
    shadow["dn43"] = dn43_summary
    gate_rows.append(
        _gate_row(
            "subtype_loop_evidence",
            "DN43",
            True,
            bool(dn43_summary.get("all_evidence_blocks_pass", False)),
            dn43_payload["outputs"]["summary"],
            str(
                {
                    "blocked_subtype_populations": dn43_summary.get("blocked_subtype_populations", []),
                    "blocked_loop_edges": dn43_summary.get("blocked_loop_edges", []),
                }
            ),
            "Provide subtype ratios and canonical PC-DN-IO loop evidence with negative controls.",
        )
    )

    dn49_payload = dn49.run_experiment(
        output_dir / "dn49_shadow",
        seed=seed,
        dn46_summary=Path(dn46_payload["outputs"]["summary"]),
        dn47_summary=Path(dn47_payload["outputs"]["summary"]),
        dn48_summary=Path(dn48_payload["outputs"]["summary"]),
        dn43_summary=Path(dn43_payload["outputs"]["summary"]),
    )
    dn49_summary = dn49_payload["summary"]
    shadow["dn49"] = dn49_summary
    gate_rows.append(
        _gate_row(
            "integrated_preflight",
            "DN49",
            True,
            bool(dn49_summary.get("ready_for_real_biophysical_network_rerun", False)),
            dn49_payload["outputs"]["summary"],
            ";".join(dn49_summary.get("blocked_gates", [])),
            "Resolve every DN49 blocked gate before DN44/network rerun.",
        )
    )
    return gate_rows, shadow


def blocked_gate_rows(reason: str) -> list[OrchestratedGateRow]:
    specs = [
        ("acoustic_safety_import", "DN45"),
        ("real_input_package_reaudit", "DN46/DN40"),
        ("mechanosensitive_channel_current", "DN47"),
        ("cell_type_response_ingest", "DN42"),
        ("response_channel_bridge", "DN48/DN42/DN47"),
        ("subtype_loop_evidence", "DN43"),
        ("integrated_preflight", "DN49"),
    ]
    return [
        _gate_row(
            name,
            module,
            False,
            False,
            "",
            reason,
            "Pass DN54 compliance before rerunning upstream gates.",
        )
        for name, module in specs
    ]


def build_summary(
    gate_rows: list[OrchestratedGateRow],
    *,
    seed: int,
    data_pack_dir: Path,
    dn54_summary: dict[str, Any],
) -> dict[str, Any]:
    invoked_count = sum(1 for row in gate_rows if row.invoked)
    pass_count = sum(1 for row in gate_rows if row.gate_pass)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "data_pack_dir": str(data_pack_dir),
        "claim_boundary": "controlled upstream gate rerun orchestration only; no DN network rerun, no mechanism accepted windows",
        "dn54_compliance_pass_all": bool(dn54_summary.get("compliance_pass_all", False)),
        "dn54_blocked_blocks": dn54_summary.get("blocked_blocks", []),
        "orchestrated_gate_count": len(gate_rows),
        "orchestrated_gate_invoked_count": invoked_count,
        "orchestrated_gate_pass_count": pass_count,
        "orchestrated_gate_blocked_count": len(gate_rows) - pass_count,
        "blocked_orchestrated_gates": [row.gate_name for row in gate_rows if not row.gate_pass],
        "upstream_gate_rerun_performed": invoked_count > 0,
        "ready_for_real_biophysical_network_rerun": False,
        "dn49_shadow_ready_for_network_rerun": any(
            row.gate_name == "integrated_preflight" and row.gate_pass for row in gate_rows
        ),
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "next_required_action": [
            "If DN54 is blocked, complete the real data pack before any upstream rerun.",
            "If DN55 upstream gates are blocked, repair the specific DN45-DN49 evidence blocks.",
            "Only a later DN56 may define a real-biophysical network rerun protocol after DN49/DN44 readiness is independently true.",
        ],
    }


def build_report(summary: dict[str, Any], gate_rows: list[OrchestratedGateRow]) -> str:
    table = "\n".join(
        f"| {row.gate_name} | {row.upstream_modules} | {row.invoked} | {row.gate_pass} | {row.rejection_reasons or 'pass'} |"
        for row in gate_rows
    )
    return f"""# DN55：受控上游 gate 复审编排器

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN55 只做一件事：在 DN54 合规预检通过后，受控调用 DN45/DN46、DN47、DN42/DN48、DN43 和 DN49 的上游真实机制 gate。它不运行 DN direct TUS 网络，不产生 accepted stimulation windows，也不把 compliance pass 写成机制 pass。

- dn54_compliance_pass_all: `{summary['dn54_compliance_pass_all']}`
- upstream_gate_rerun_performed: `{summary['upstream_gate_rerun_performed']}`
- orchestrated_gate_pass_count: `{summary['orchestrated_gate_pass_count']}/{summary['orchestrated_gate_count']}`
- dn49_shadow_ready_for_network_rerun: `{summary['dn49_shadow_ready_for_network_rerun']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. Gate 复审结果

| gate | upstream modules | invoked | pass | rejection |
| --- | --- | --- | --- | --- |
{table}

## 3. 边界

DN55 的输出只能回答“真实数据包是否能够推动上游 gate 复审”。即使 DN49 shadow 显示 ready，也仍需独立 DN44 复审与下一轮网络重跑协议；本分支不生成真实机制调控结果。
"""


def build_boundary(summary: dict[str, Any]) -> str:
    return f"""# DN55 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN55 是受控 gate 编排器，不是网络仿真器。
- DN55 不生成 synthetic/software/example rows。
- DN55 不运行 DN direct TUS 网络。
- DN55 不产生 accepted stimulation windows。
- DN55 不直接触发 DN44。
- 当前 `ready_for_real_biophysical_network_rerun = false`。
- 当前 `mechanism_calibrated_accepted_count = 0`。
- compliance pass 或 upstream gate pass 只能作为进入后续 DN56/DN44 复审的前置证据，不能写成真实双向调控结果。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    data_pack_dir: Path = DN50_DIR,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data_pack_dir = Path(data_pack_dir)
    dn54 = _load_module(DN54_RUN, "dn54_for_dn55")
    dn54_payload = dn54.run_experiment(output_dir / "dn54_shadow", seed=seed, data_pack_dir=data_pack_dir)
    dn54_summary = dn54_payload["summary"]
    if dn54_summary.get("compliance_pass_all", False):
        gate_rows, shadow = run_upstream_gates(output_dir, seed=seed, data_pack_dir=data_pack_dir)
    else:
        gate_rows = blocked_gate_rows("dn54_compliance_failed")
        shadow = {}
    summary = build_summary(gate_rows, seed=seed, data_pack_dir=data_pack_dir, dn54_summary=dn54_summary)
    outputs = {
        "dn54_shadow_summary": dn54_payload["outputs"]["summary"],
        "orchestrated_gate_table": write_csv(output_dir / "dn55_orchestrated_gate_table.csv", [asdict(row) for row in gate_rows]),
        "upstream_shadow_summaries": str(output_dir / "dn55_upstream_shadow_summaries.json"),
        "summary": str(output_dir / "dn55_gate_rerun_orchestrator_summary.json"),
        "report": str(output_dir / "dn55_gate_rerun_orchestrator_report_zh.md"),
        "boundary": str(output_dir / "dn55_gate_rerun_orchestrator_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["upstream_shadow_summaries"]), shadow)
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report(summary, gate_rows), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "data_pack_dir": str(data_pack_dir),
            "source_modules": {
                "dn54": str(DN54_RUN),
                "dn45": str(DN45_RUN),
                "dn46": str(DN46_RUN),
                "dn47": str(DN47_RUN),
                "dn42": str(DN42_RUN),
                "dn48": str(DN48_RUN),
                "dn43": str(DN43_RUN),
                "dn49": str(DN49_RUN),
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
