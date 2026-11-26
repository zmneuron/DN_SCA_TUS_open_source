#!/usr/bin/env python3
"""DN49 integrated preflight dashboard.

DN49 is a final preflight aggregator before any future real-biophysical network
rerun.  It reads upstream gate summaries and produces one non-bypassable flag:

ready_for_real_biophysical_network_rerun

The default workspace remains blocked. DN30 proxy accepted windows are recorded
only as construction references and never contribute to the pass condition.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "49_dn_direct_tus_integrated_preflight_dashboard"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 490001

DEFAULT_DN30_GATE = PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_spiking_microzone" / "dn_full_gate_summary.json"
DEFAULT_DN39_SUMMARY = PROJECT_ROOT / "paper_results" / "39_dn_direct_tus_gate_level_evidence_matrix" / "dn39_gate_level_summary.json"
DEFAULT_DN46_SUMMARY = PROJECT_ROOT / "paper_results" / "46_dn_direct_tus_dn40_acoustic_safety_reaudit" / "dn46_dn40_acoustic_safety_reaudit_summary.json"
DEFAULT_DN47_SUMMARY = PROJECT_ROOT / "paper_results" / "47_dn_direct_tus_mechanosensitive_channel_equation_engine" / "dn47_channel_equation_engine_summary.json"
DEFAULT_DN48_SUMMARY = PROJECT_ROOT / "paper_results" / "48_dn_direct_tus_cell_type_response_real_calibration_bridge" / "dn48_response_real_calibration_bridge_summary.json"
DEFAULT_DN43_SUMMARY = PROJECT_ROOT / "paper_results" / "43_dn_direct_tus_subtype_loop_evidence_ingest" / "dn43_subtype_loop_evidence_ingest_summary.json"
DEFAULT_DN44_SUMMARY = PROJECT_ROOT / "paper_results" / "44_dn_direct_tus_integrated_true_mechanism_rerun_gate" / "dn44_integrated_true_mechanism_rerun_gate_summary.json"


@dataclass(frozen=True)
class PreflightGateRow:
    gate_name: str
    upstream_module: str
    required_status: str
    observed_status: str
    gate_pass: bool
    evidence_source: str
    rejection_reasons: str
    next_required_action: str


@dataclass(frozen=True)
class ProxyReferenceRow:
    source: str
    metric: str
    value: str
    allowed_role: str
    disallowed_role: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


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


def read_summary(path: Path) -> dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _bool(summary: dict[str, Any], key: str) -> bool:
    return bool(summary.get(key, False))


def _status(value: bool) -> str:
    return "pass" if value else "blocked"


def build_preflight_gates(
    *,
    dn46: dict[str, Any],
    dn47: dict[str, Any],
    dn48: dict[str, Any],
    dn43: dict[str, Any],
    dn44: dict[str, Any],
    dn39: dict[str, Any],
) -> list[PreflightGateRow]:
    gate_specs = [
        (
            "real_input_package",
            "DN46/DN40",
            _bool(dn46, "dn40_reaudited_all_real_input_blocks_pass"),
            str(dn46.get("dn40_reaudited_rejection_by_block", "missing DN46 summary")),
            "Complete acoustic/safety/cell-response/confound package.",
            "DN40/DN46 real-input package must pass all blocks.",
        ),
        (
            "acoustic_safety_context",
            "DN46/DN45",
            _bool(dn46, "dn40_reaudited_acoustic_safety_blocks_pass"),
            str(dn46.get("dn45_rejection_reasons", "missing DN46 summary")),
            "Provide skull-aware acoustic dose and safety rows.",
            "Acoustic and safety blocks must pass before pressure-dependent mechanisms are trusted.",
        ),
        (
            "mechanosensitive_channel_current",
            "DN47",
            _bool(dn47, "may_update_dn41_real_channel_gate"),
            ";".join(dn47.get("blocked_pairs", [])) if dn47 else "missing DN47 summary",
            "Provide DN-specific TRPC6/Piezo experimental_fit or validated_high_fidelity_model rows.",
            "All channel-celltype pairs must pass and generate real nonzero current.",
        ),
        (
            "cell_type_response_bridge",
            "DN48/DN42",
            _bool(dn48, "response_surface_ready_for_real_mechanism"),
            str(dn48.get("rejection_by_cell_type", "missing DN48 summary")),
            "Provide DN_E/DN_I_local/DN_I_NO real response rows and pressure-overlap with channel fits.",
            "Real response evidence and real channel evidence must jointly pass.",
        ),
        (
            "subtype_loop_evidence",
            "DN43",
            _bool(dn43, "all_evidence_blocks_pass"),
            str({
                "blocked_subtype_populations": dn43.get("blocked_subtype_populations", []),
                "blocked_loop_edges": dn43.get("blocked_loop_edges", []),
            })
            if dn43
            else "missing DN43 summary",
            "Provide subtype ratios and canonical PC-DN-IO loop evidence with negative controls.",
            "DN_I_local/DN_I_NO and PC-DN-IO constraints must be real-provenance.",
        ),
        (
            "confound_and_healthy_cost_controls",
            "DN39/DN40/DN48",
            bool(dn39.get("auditory_somatosensory_confound_control_pass", False))
            and bool(dn48.get("all_readiness_gates_pass", False))
            and bool(dn46.get("dn40_reaudited_all_real_input_blocks_pass", False)),
            str({
                "dn39_confound": dn39.get("auditory_somatosensory_confound_control_pass", False),
                "dn48_all_readiness": dn48.get("all_readiness_gates_pass", False),
                "dn46_all_input": dn46.get("dn40_reaudited_all_real_input_blocks_pass", False),
            }),
            "Add sham, auditory/somatosensory, off-target, and Normal+TUS healthy-cost controls.",
            "Controls must be explicit before network rerun can be interpreted as DN-specific.",
        ),
        (
            "dn44_integrated_rerun_gate",
            "DN44",
            _bool(dn44, "ready_for_integrated_rerun"),
            str(dn44.get("rejection_reasons", "missing DN44 summary")),
            "Re-run DN44 after all upstream gates pass.",
            "DN44 is the final rerun gate.",
        ),
    ]
    rows: list[PreflightGateRow] = []
    for name, module, passed, rejection, next_action, required in gate_specs:
        rows.append(
            PreflightGateRow(
                gate_name=name,
                upstream_module=module,
                required_status="pass",
                observed_status=_status(passed),
                gate_pass=bool(passed),
                evidence_source=module,
                rejection_reasons="" if passed else rejection,
                next_required_action=next_action,
            )
        )
    return rows


def build_proxy_references(dn30: dict[str, Any], dn44: dict[str, Any]) -> list[ProxyReferenceRow]:
    reference_count = dn44.get("construction_proxy_reference_count", "")
    if not reference_count:
        reference_count = dn30.get("accepted_count", dn30.get("accepted_window_count", "unknown"))
    return [
        ProxyReferenceRow(
            source="DN30/DN44",
            metric="construction_proxy_reference_count",
            value=str(reference_count),
            allowed_role="construction-level comparison and regression reference",
            disallowed_role="cannot satisfy any real-biophysical preflight gate",
        ),
        ProxyReferenceRow(
            source="DN30",
            metric="proxy_bidirectionality",
            value="toward-normal and worsening candidates exist in reduced model",
            allowed_role="hypothesis generator",
            disallowed_role="cannot be reported as real mechanism-calibrated bidirectional TUS",
        ),
    ]


def build_summary(
    gates: list[PreflightGateRow],
    proxy_refs: list[ProxyReferenceRow],
    *,
    seed: int,
    source_paths: dict[str, str],
) -> dict[str, Any]:
    ready = all(row.gate_pass for row in gates)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "integrated preflight only; does not rerun DN network or claim treatment efficacy",
        "source_paths": source_paths,
        "preflight_gate_count": len(gates),
        "preflight_pass_count": sum(1 for row in gates if row.gate_pass),
        "preflight_blocked_count": sum(1 for row in gates if not row.gate_pass),
        "blocked_gates": [row.gate_name for row in gates if not row.gate_pass],
        "ready_for_real_biophysical_network_rerun": ready,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "construction_proxy_reference_count": next(
            (row.value for row in proxy_refs if row.metric == "construction_proxy_reference_count"),
            "unknown",
        ),
        "proxy_reference_used_for_pass": False,
        "next_required_action": [
            "Resolve every blocked preflight gate before rerunning DN direct TUS network.",
            "After all gates pass, update DN44 and only then invoke the integrated network rerun.",
            "Keep DN30 proxy candidates as references, not evidence for real mechanism calibration.",
        ],
    }


def build_report_zh(summary: dict[str, Any], gates: list[PreflightGateRow], proxy_refs: list[ProxyReferenceRow]) -> str:
    gate_table = "\n".join(
        f"| {row.gate_name} | {row.upstream_module} | {row.gate_pass} | {row.rejection_reasons or 'pass'} | {row.next_required_action} |"
        for row in gates
    )
    proxy_table = "\n".join(
        f"| {row.source} | {row.metric} | {row.value} | {row.allowed_role} | {row.disallowed_role} |"
        for row in proxy_refs
    )
    return f"""# DN49：真实生物物理网络重跑 preflight dashboard

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN49 汇总 DN40/DN46、DN47、DN48、DN43、DN44 以及 confound/healthy-cost 控制，形成唯一硬门控：

- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- preflight pass count: `{summary['preflight_pass_count']}/{summary['preflight_gate_count']}`
- blocked gates: `{';'.join(summary['blocked_gates'])}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能重跑或宣称真实机制校准后的 DN direct TUS 双向调控结果。DN30 proxy accepted windows 只能作为 construction reference，不能帮助任何真实机制 gate 通过。

## 2. Preflight gates

| gate | upstream | pass | rejection | next action |
| --- | --- | --- | --- | --- |
{gate_table}

## 3. Proxy reference boundary

| source | metric | value | allowed role | disallowed role |
| --- | --- | --- | --- | --- |
{proxy_table}

## 4. 下一步

优先补齐上游 blocked gates，而不是继续调网络参数。只有 DN49 输出 `ready_for_real_biophysical_network_rerun = true` 后，才允许启动下一轮真实机制网络重跑。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN49 preflight 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN49 是 preflight dashboard，不是网络仿真。
- 任一上游 gate blocked，则 `ready_for_real_biophysical_network_rerun = false`。
- DN30 proxy accepted count 永远不能作为真实机制 gate 的通过条件。
- 当前 `network_rerun_invoked = false` 且 `mechanism_calibrated_accepted_count = 0`。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    dn30_gate: Path = DEFAULT_DN30_GATE,
    dn39_summary: Path = DEFAULT_DN39_SUMMARY,
    dn46_summary: Path = DEFAULT_DN46_SUMMARY,
    dn47_summary: Path = DEFAULT_DN47_SUMMARY,
    dn48_summary: Path = DEFAULT_DN48_SUMMARY,
    dn43_summary: Path = DEFAULT_DN43_SUMMARY,
    dn44_summary: Path = DEFAULT_DN44_SUMMARY,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    source_paths = {
        "dn30_gate": str(dn30_gate),
        "dn39_summary": str(dn39_summary),
        "dn46_summary": str(dn46_summary),
        "dn47_summary": str(dn47_summary),
        "dn48_summary": str(dn48_summary),
        "dn43_summary": str(dn43_summary),
        "dn44_summary": str(dn44_summary),
    }
    dn30 = read_summary(Path(dn30_gate))
    dn39 = read_summary(Path(dn39_summary))
    dn46 = read_summary(Path(dn46_summary))
    dn47 = read_summary(Path(dn47_summary))
    dn48 = read_summary(Path(dn48_summary))
    dn43 = read_summary(Path(dn43_summary))
    dn44 = read_summary(Path(dn44_summary))
    gates = build_preflight_gates(dn46=dn46, dn47=dn47, dn48=dn48, dn43=dn43, dn44=dn44, dn39=dn39)
    proxy_refs = build_proxy_references(dn30, dn44)
    summary = build_summary(gates, proxy_refs, seed=seed, source_paths=source_paths)
    outputs = {
        "preflight_gate_table": write_csv(output_dir / "dn49_integrated_preflight_gate_table.csv", [asdict(row) for row in gates]),
        "proxy_reference_table": write_csv(output_dir / "dn49_proxy_reference_boundary.csv", [asdict(row) for row in proxy_refs]),
        "summary": str(output_dir / "dn49_integrated_preflight_summary.json"),
        "report": str(output_dir / "dn49_integrated_preflight_dashboard_report_zh.md"),
        "boundary": str(output_dir / "dn49_integrated_preflight_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, gates, proxy_refs), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_paths": source_paths,
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--dn30-gate", type=Path, default=DEFAULT_DN30_GATE)
    parser.add_argument("--dn39-summary", type=Path, default=DEFAULT_DN39_SUMMARY)
    parser.add_argument("--dn46-summary", type=Path, default=DEFAULT_DN46_SUMMARY)
    parser.add_argument("--dn47-summary", type=Path, default=DEFAULT_DN47_SUMMARY)
    parser.add_argument("--dn48-summary", type=Path, default=DEFAULT_DN48_SUMMARY)
    parser.add_argument("--dn43-summary", type=Path, default=DEFAULT_DN43_SUMMARY)
    parser.add_argument("--dn44-summary", type=Path, default=DEFAULT_DN44_SUMMARY)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        dn30_gate=args.dn30_gate,
        dn39_summary=args.dn39_summary,
        dn46_summary=args.dn46_summary,
        dn47_summary=args.dn47_summary,
        dn48_summary=args.dn48_summary,
        dn43_summary=args.dn43_summary,
        dn44_summary=args.dn44_summary,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
