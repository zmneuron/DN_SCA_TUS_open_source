#!/usr/bin/env python3
"""DN cell-type TUS response-surface contract.

This branch defines the data contract needed to replace DN30 proxy polarity
with DN_E / DN_I_local / DN_I_NO response surfaces. Without experimental or
validated model data, fitting remains blocked.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "36_dn_direct_tus_cell_type_response_contract"
MODULE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 360001


@dataclass(frozen=True)
class ResponseDataField:
    field_name: str
    unit: str
    required: bool
    role: str
    acceptance_criterion: str


@dataclass(frozen=True)
class ResponseFitAudit:
    cell_type: str
    data_rows: int
    unique_parameter_points: int
    has_sham_control: bool
    has_auditory_control: bool
    has_heldout_split: bool
    has_delta_rate: bool
    has_ca_response: bool
    has_rebound_readout: bool
    fit_gate_pass: bool
    rejection_reasons: str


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
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def build_response_data_schema() -> list[ResponseDataField]:
    return [
        ResponseDataField("cell_type", "category", True, "DN_E/DN_I_local/DN_I_NO label", "one of allowed DN cell types"),
        ResponseDataField("network_state", "category", True, "Normal/SCA baseline state", "state explicitly recorded"),
        ResponseDataField("local_pressure_kpa", "kPa", True, "local acoustic dose", "from calibrated acoustic map"),
        ResponseDataField("carrier_frequency_hz", "Hz", True, "ultrasound carrier", "positive"),
        ResponseDataField("prf_hz", "Hz", True, "pulse repetition frequency", "positive"),
        ResponseDataField("duty_cycle", "fraction", True, "duty parameter", "0 < duty <= 1"),
        ResponseDataField("sonication_duration_ms", "ms", True, "duration", "positive"),
        ResponseDataField("baseline_rate_hz", "Hz", True, "pre-TUS firing state", "measured, not inferred"),
        ResponseDataField("stim_rate_hz", "Hz", True, "during-stim response", "measured with window definition"),
        ResponseDataField("post_rate_hz", "Hz", True, "post-stim response", "measured with window definition"),
        ResponseDataField("delta_rate_hz", "Hz", True, "rate response target", "stim or post minus baseline"),
        ResponseDataField("ca_response", "DeltaF/F or concentration", True, "mechanistic Ca bridge", "calibrated or explicitly unitless"),
        ResponseDataField("rebound_index", "unitless", True, "post-stim rebound risk", "defined from post window"),
        ResponseDataField("burstiness", "unitless", True, "pattern risk", "defined from spikes/events"),
        ResponseDataField("sham_matched", "boolean", True, "sham negative control", "same recording/session or paired seed"),
        ResponseDataField("auditory_control_matched", "boolean", True, "auditory confound control", "control available or explicitly justified"),
        ResponseDataField("split", "train/heldout", True, "validation split", "heldout set present"),
    ]


def audit_response_dataset(rows: list[dict[str, Any]] | None = None) -> list[ResponseFitAudit]:
    rows = rows or []
    audits: list[ResponseFitAudit] = []
    for cell_type in ("DN_E", "DN_I_local", "DN_I_NO"):
        part = [row for row in rows if row.get("cell_type") == cell_type]
        param_points = {
            (
                row.get("local_pressure_kpa"),
                row.get("prf_hz"),
                row.get("duty_cycle"),
                row.get("sonication_duration_ms"),
                row.get("network_state"),
            )
            for row in part
        }
        has_sham = any(str(row.get("sham_matched", "")).lower() == "true" for row in part)
        has_auditory = any(str(row.get("auditory_control_matched", "")).lower() == "true" for row in part)
        has_heldout = any(str(row.get("split", "")).lower() == "heldout" for row in part)
        has_delta = all("delta_rate_hz" in row and row.get("delta_rate_hz") not in ("", None) for row in part) if part else False
        has_ca = all("ca_response" in row and row.get("ca_response") not in ("", None) for row in part) if part else False
        has_rebound = all("rebound_index" in row and row.get("rebound_index") not in ("", None) for row in part) if part else False
        reasons: list[str] = []
        if len(part) < 12:
            reasons.append("insufficient_rows")
        if len(param_points) < 6:
            reasons.append("insufficient_parameter_grid")
        if not has_sham:
            reasons.append("missing_sham_control")
        if not has_auditory:
            reasons.append("missing_auditory_control")
        if not has_heldout:
            reasons.append("missing_heldout_split")
        if not has_delta:
            reasons.append("missing_delta_rate")
        if not has_ca:
            reasons.append("missing_ca_response")
        if not has_rebound:
            reasons.append("missing_rebound_readout")
        audits.append(
            ResponseFitAudit(
                cell_type=cell_type,
                data_rows=len(part),
                unique_parameter_points=len(param_points),
                has_sham_control=has_sham,
                has_auditory_control=has_auditory,
                has_heldout_split=has_heldout,
                has_delta_rate=has_delta,
                has_ca_response=has_ca,
                has_rebound_readout=has_rebound,
                fit_gate_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
            )
        )
    return audits


def build_summary(audits: list[ResponseFitAudit], *, seed: int) -> dict[str, Any]:
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "cell-type response contract only; no DN response surface fitted without data",
        "fit_gate_pass_all_cell_types": all(row.fit_gate_pass for row in audits),
        "passed_cell_types": [row.cell_type for row in audits if row.fit_gate_pass],
        "blocked_cell_types": [row.cell_type for row in audits if not row.fit_gate_pass],
        "rejection_by_cell_type": {row.cell_type: row.rejection_reasons for row in audits},
        "next_required_data": "DN_E/DN_I_local/DN_I_NO calcium or ephys table across pressure x PRF x duty with sham, auditory control, and heldout split",
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    return f"""# DN36 DN 细胞型 TUS 响应拟合合同

Generated UTC: `{summary['generated_at_utc']}`

## 结论

DN36 定义了 DN_E / DN_I_local / DN_I_NO 真实 TUS 响应面所需的数据结构。当前没有真实数据输入：

- fit_gate_pass_all_cell_types = `{summary['fit_gate_pass_all_cell_types']}`
- blocked_cell_types = `{';'.join(summary['blocked_cell_types'])}`

因此不能把 DN30 的 proxy polarity 替换为真实 DN 细胞型 response surface。下一步需要 pressure x PRF x duty 的 DN 细胞型 calcium/ephys 数据，并且必须包含 sham、auditory control 和 heldout split。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = build_response_data_schema()
    audits = audit_response_dataset()
    summary = build_summary(audits, seed=seed)
    outputs = {
        "response_data_schema": write_csv(output_dir / "dn36_response_data_schema.csv", [asdict(row) for row in schema]),
        "response_fit_audit": write_csv(output_dir / "dn36_response_fit_audit.csv", [asdict(row) for row in audits]),
        "response_fit_summary": str(output_dir / "dn36_response_fit_summary.json"),
        "report": str(output_dir / "dn36_cell_type_response_contract_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["response_fit_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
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
