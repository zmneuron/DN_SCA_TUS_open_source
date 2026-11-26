#!/usr/bin/env python3
"""DN-direct TUS integrated true-mechanism rerun gate.

DN44 is the hard gate before any DN30-style network rerun can be interpreted
as real biophysical evidence. It aggregates the upstream DN40-DN43 gates:

  DN40 real input package
  DN41 channel pressure-to-current parameters
  DN42 cell-type response data ingest
  DN43 subtype/loop evidence ingest

If any upstream gate fails, DN44 must not invoke a mechanism-calibrated network
rerun and must keep the accepted-window count at zero.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "44_dn_direct_tus_integrated_true_mechanism_rerun_gate"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 440001

DN30_NETWORK_SUMMARY = PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_spiking_microzone" / "dn_full_gate_summary.json"
UPSTREAM_SUMMARIES = {
    "DN40_real_input_package": PROJECT_ROOT / "paper_results" / "40_dn_direct_tus_real_input_package_contract" / "dn40_real_input_package_summary.json",
    "DN41_channel_parameter_fit": PROJECT_ROOT / "paper_results" / "41_dn_direct_tus_channel_parameter_fit_interface" / "dn41_channel_fit_summary.json",
    "DN42_cell_type_response_ingest": PROJECT_ROOT / "paper_results" / "42_dn_direct_tus_cell_type_response_data_ingest" / "dn42_cell_type_response_ingest_summary.json",
    "DN43_subtype_loop_evidence_ingest": PROJECT_ROOT / "paper_results" / "43_dn_direct_tus_subtype_loop_evidence_ingest" / "dn43_subtype_loop_evidence_ingest_summary.json",
}


@dataclass(frozen=True)
class UpstreamGateAudit:
    gate_id: str
    source_summary: str
    required_key: str
    required_value: str
    observed_value: str
    gate_pass: bool
    rejection_reasons: str
    implication: str


@dataclass(frozen=True)
class RerunDecision:
    decision_id: str
    ready_for_integrated_rerun: bool
    network_rerun_invoked: bool
    mechanism_calibrated_accepted_count: int
    construction_proxy_reference_count: int
    rejection_reasons: str
    allowed_claim: str
    prohibited_claim: str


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


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"_available": False, "_path": str(path)}
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["_available"] = True
    payload["_path"] = str(path)
    return payload


def _stringify(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "missing"
    return str(value)


def build_upstream_gate_audits(summaries: dict[str, dict[str, Any]] | None = None) -> list[UpstreamGateAudit]:
    summaries = summaries or {key: read_json(path) for key, path in UPSTREAM_SUMMARIES.items()}
    specs = [
        (
            "DN40_real_input_package",
            "all_real_input_blocks_pass",
            True,
            "Acoustic dose, safety, cell response, and confound blocks must all pass before rerun.",
        ),
        (
            "DN41_channel_parameter_fit",
            "all_channel_celltype_fits_pass",
            True,
            "TRPC6/Piezo or equivalent pressure-to-current parameters must pass for all DN cell types.",
        ),
        (
            "DN41_channel_parameter_fit",
            "nonzero_current_row_count",
            "positive",
            "Mechanism rerun requires nonzero calibrated current rows; default zero-current state is not enough.",
        ),
        (
            "DN42_cell_type_response_ingest",
            "response_real_evidence_pass_all_cell_types",
            True,
            "DN_E/DN_I_local/DN_I_NO response surfaces must be real or validated high-fidelity evidence.",
        ),
        (
            "DN43_subtype_loop_evidence_ingest",
            "all_evidence_blocks_pass",
            True,
            "Subtype ratio and canonical PC-DN-IO loop evidence must pass.",
        ),
    ]
    audits: list[UpstreamGateAudit] = []
    for gate_id, key, required, implication in specs:
        summary = summaries.get(gate_id, {})
        available = bool(summary.get("_available"))
        observed = summary.get(key)
        if required == "positive":
            passed = available and isinstance(observed, (int, float)) and observed > 0
            required_value = ">0"
        else:
            passed = available and observed is required
            required_value = _stringify(required)
        reasons: list[str] = []
        if not available:
            reasons.append("missing_summary")
        if not passed:
            reasons.append(f"{key}_not_{required_value}")
        audits.append(
            UpstreamGateAudit(
                gate_id=gate_id,
                source_summary=str(UPSTREAM_SUMMARIES[gate_id]),
                required_key=key,
                required_value=required_value,
                observed_value=_stringify(observed),
                gate_pass=passed,
                rejection_reasons=";".join(reasons),
                implication=implication,
            )
        )
    return audits


def build_rerun_decision(audits: list[UpstreamGateAudit]) -> RerunDecision:
    ready = all(audit.gate_pass for audit in audits)
    reasons = [f"{audit.gate_id}:{audit.rejection_reasons}" for audit in audits if not audit.gate_pass]
    proxy_reference_count = 0
    if DN30_NETWORK_SUMMARY.exists():
        proxy = json.loads(DN30_NETWORK_SUMMARY.read_text(encoding="utf-8"))
        proxy_reference_count = int(proxy.get("full_gate_accepted_count", 0) or 0)
    return RerunDecision(
        decision_id="DN44_integrated_true_mechanism_rerun",
        ready_for_integrated_rerun=ready,
        network_rerun_invoked=ready,
        mechanism_calibrated_accepted_count=0 if not ready else -1,
        construction_proxy_reference_count=proxy_reference_count,
        rejection_reasons=";".join(reasons),
        allowed_claim=(
            "Upstream gates pass; DN30 may be rerun as a true-mechanism harness."
            if ready
            else "DN30 proxy windows remain construction-level references; true-mechanism rerun is blocked."
        ),
        prohibited_claim=(
            "Do not claim real biophysical DN direct TUS bidirectional modulation until DN44 is ready and rerun outputs pass full gates."
        ),
    )


def build_summary(audits: list[UpstreamGateAudit], decision: RerunDecision, *, seed: int) -> dict[str, Any]:
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "integrated rerun gate only; no real-mechanism network rerun unless all upstream gates pass",
        "upstream_gate_count": len(audits),
        "upstream_gates_passed": [audit.gate_id + ":" + audit.required_key for audit in audits if audit.gate_pass],
        "upstream_gates_blocked": [audit.gate_id + ":" + audit.required_key for audit in audits if not audit.gate_pass],
        "ready_for_integrated_rerun": decision.ready_for_integrated_rerun,
        "network_rerun_invoked": decision.network_rerun_invoked,
        "mechanism_calibrated_accepted_count": 0,
        "construction_proxy_reference_count": decision.construction_proxy_reference_count,
        "rejection_reasons": decision.rejection_reasons,
        "next_required_step": "DN45_acoustic_safety_real_input_import or provide complete DN40-DN43 real evidence package",
        "interpretation": decision.allowed_claim,
    }


def build_report_zh(summary: dict[str, Any], audits: list[UpstreamGateAudit], decision: RerunDecision) -> str:
    rows = "\n".join(
        f"| {row.gate_id} | {row.required_key} | {row.required_value} | {row.observed_value} | {row.gate_pass} | {row.rejection_reasons} |"
        for row in audits
    )
    return f"""# DN44 integrated true-mechanism rerun gate

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN44 汇总 DN40-DN43 的 upstream gates，判断是否允许把 DN30 microzone network 作为真实机制网络重跑。当前：

- ready_for_integrated_rerun: `{summary['ready_for_integrated_rerun']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- construction_proxy_reference_count: `{summary['construction_proxy_reference_count']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能启动真实机制网络重跑。DN30 的 accepted windows 只能作为 construction-level proxy reference。

## 2. Upstream gate audit

| gate | required key | required | observed | pass | rejection |
| --- | --- | --- | --- | --- | --- |
{rows}

## 3. 决策边界

Allowed claim: {decision.allowed_claim}

Prohibited claim: {decision.prohibited_claim}
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN44 integrated rerun boundary

Generated UTC: `{summary['generated_at_utc']}`

- DN44 是真实机制网络重跑前的硬门控，不是新网络结果。
- 只有 DN40、DN41、DN42、DN43 全部通过时，才允许调用 DN30-style microzone network。
- 当前 `ready_for_integrated_rerun = {summary['ready_for_integrated_rerun']}`，因此不允许生成 mechanism-calibrated accepted window。
- DN30 旧结果只能作为 construction-level proxy reference。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries = {key: read_json(path) for key, path in UPSTREAM_SUMMARIES.items()}
    audits = build_upstream_gate_audits(summaries)
    decision = build_rerun_decision(audits)
    summary = build_summary(audits, decision, seed=seed)
    outputs = {
        "upstream_gate_audit": write_csv(output_dir / "dn44_upstream_gate_audit.csv", [asdict(row) for row in audits]),
        "rerun_decision": write_csv(output_dir / "dn44_integrated_rerun_decision.csv", [asdict(decision)]),
        "summary": str(output_dir / "dn44_integrated_true_mechanism_rerun_gate_summary.json"),
        "report": str(output_dir / "dn44_integrated_true_mechanism_rerun_gate_report_zh.md"),
        "boundary": str(output_dir / "dn44_integrated_rerun_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, audits, decision), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "upstream_summaries": {key: str(path) for key, path in UPSTREAM_SUMMARIES.items()},
            "dn30_proxy_network_summary": str(DN30_NETWORK_SUMMARY),
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed))
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
