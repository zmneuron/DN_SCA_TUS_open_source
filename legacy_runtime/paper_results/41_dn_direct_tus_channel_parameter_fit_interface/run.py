#!/usr/bin/env python3
"""DN-direct TUS mechanosensitive channel parameter fit interface.

DN41 turns the TRPC6/Piezo pressure-to-current gate into an executable
interface.  The default local state remains blocked: literature anchors are
present, but DN_E/DN_I_local/DN_I_NO channel-density and pressure-gating
parameters are absent, so the generated current is exactly zero.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "41_dn_direct_tus_channel_parameter_fit_interface"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 410001

DN40_SUMMARY = PROJECT_ROOT / "paper_results" / "40_dn_direct_tus_real_input_package_contract" / "dn40_real_input_package_summary.json"

CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")
CHANNELS = ("TRPC6", "Piezo1")


@dataclass(frozen=True)
class ChannelParameterField:
    channel: str
    field_name: str
    unit: str
    required: bool
    equation_role: str
    acceptance_criterion: str
    literature_anchor: str


@dataclass(frozen=True)
class ChannelParameterAudit:
    channel: str
    cell_type: str
    required_field_count: int
    present_required_field_count: int
    fit_gate_pass: bool
    may_generate_current: bool
    rejection_reasons: str
    current_pA_at_100kPa: float
    current_pA_at_150kPa: float
    provenance: str


@dataclass(frozen=True)
class PressureCurrentRow:
    channel: str
    cell_type: str
    local_pressure_kpa: float
    p_open: float
    current_pA: float
    gate_status: str
    equation: str
    boundary_note: str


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


def build_channel_parameter_schema() -> list[ChannelParameterField]:
    rows: list[ChannelParameterField] = []
    common = [
        ("channel_density", "S/m2 or channels/um2", "sets g_max", "positive with cell-type provenance"),
        ("membrane_area_um2", "um2", "converts density to whole-cell conductance", "positive and source-traceable"),
        ("reversal_potential_mV", "mV", "sets current direction", "finite"),
        ("ca_permeability_fraction", "fraction", "links current to Ca state", "0 <= value <= 1"),
        ("pressure_half_activation_kpa", "kPa", "Popen half activation", "positive"),
        ("pressure_slope_kpa", "kPa", "Popen slope", "positive"),
        ("activation_tau_ms", "ms", "activation kinetics", "positive"),
        ("inactivation_tau_ms", "ms", "inactivation/desensitization kinetics", "positive"),
        ("max_open_probability", "fraction", "upper bound for Popen", "0 < value <= 1"),
        ("fit_uncertainty", "unitless/CI", "fit reliability", "finite or confidence interval"),
        ("provenance", "citation/path", "evidence source", "non-empty"),
    ]
    for channel in CHANNELS:
        anchor = "Matsushita_2024_PNAS_TRPC6" if channel == "TRPC6" else "Zhu_2023_PNAS_Piezo1"
        for field_name, unit, role, criterion in common:
            rows.append(
                ChannelParameterField(
                    channel=channel,
                    field_name=field_name,
                    unit=unit,
                    required=True,
                    equation_role=role,
                    acceptance_criterion=criterion,
                    literature_anchor=anchor,
                )
            )
    return rows


def _required_fields(schema: list[ChannelParameterField], channel: str) -> list[str]:
    return [row.field_name for row in schema if row.channel == channel and row.required]


def _nonempty(value: Any) -> bool:
    return str(value).strip() not in {"", "None", "nan"}


def _has_required(row: dict[str, Any], field: str) -> bool:
    return field in row and _nonempty(row.get(field))


def _float(row: dict[str, Any], field: str, default: float = 0.0) -> float:
    try:
        return float(row.get(field, default))
    except (TypeError, ValueError):
        return default


def pressure_to_popen(pressure_kpa: float, half_kpa: float, slope_kpa: float, max_open: float) -> float:
    if slope_kpa <= 0 or max_open <= 0:
        return 0.0
    x = (float(pressure_kpa) - float(half_kpa)) / float(slope_kpa)
    return max(0.0, min(float(max_open), float(max_open) / (1.0 + math.exp(-x))))


def compute_current_pA(row: dict[str, Any], pressure_kpa: float, vm_mV: float = -60.0) -> tuple[float, float]:
    density = _float(row, "channel_density")
    area_um2 = _float(row, "membrane_area_um2")
    e_rev = _float(row, "reversal_potential_mV")
    half = _float(row, "pressure_half_activation_kpa")
    slope = _float(row, "pressure_slope_kpa")
    max_open = _float(row, "max_open_probability")
    p_open = pressure_to_popen(pressure_kpa, half, slope, max_open)
    area_m2 = area_um2 * 1.0e-12
    conductance_s = density * area_m2 * p_open
    current_a = conductance_s * ((vm_mV - e_rev) * 1.0e-3)
    return p_open, current_a * 1.0e12


def audit_channel_parameters(
    schema: list[ChannelParameterField],
    parameter_rows: list[dict[str, Any]] | None = None,
) -> tuple[list[ChannelParameterAudit], list[PressureCurrentRow]]:
    parameter_rows = parameter_rows or []
    audits: list[ChannelParameterAudit] = []
    currents: list[PressureCurrentRow] = []
    by_key = {(row.get("channel"), row.get("cell_type")): row for row in parameter_rows}
    for channel in CHANNELS:
        required = _required_fields(schema, channel)
        for cell_type in CELL_TYPES:
            row = by_key.get((channel, cell_type), {})
            present = sum(1 for field in required if _has_required(row, field))
            reasons: list[str] = []
            if not row:
                reasons.append("missing_row")
            if present < len(required):
                reasons.append("missing_required_fields")
            for field in ("channel_density", "membrane_area_um2", "pressure_half_activation_kpa", "pressure_slope_kpa", "activation_tau_ms", "inactivation_tau_ms"):
                if _has_required(row, field) and _float(row, field) <= 0:
                    reasons.append(f"nonpositive_{field}")
            for field in ("ca_permeability_fraction", "max_open_probability"):
                if _has_required(row, field) and not (0.0 <= _float(row, field) <= 1.0):
                    reasons.append(f"out_of_range_{field}")
            fit_gate = len(reasons) == 0
            current100 = 0.0
            current150 = 0.0
            if fit_gate:
                _p100, current100 = compute_current_pA(row, 100.0)
                _p150, current150 = compute_current_pA(row, 150.0)
            audits.append(
                ChannelParameterAudit(
                    channel=channel,
                    cell_type=cell_type,
                    required_field_count=len(required),
                    present_required_field_count=present,
                    fit_gate_pass=fit_gate,
                    may_generate_current=fit_gate,
                    rejection_reasons=";".join(reasons),
                    current_pA_at_100kPa=current100 if fit_gate else 0.0,
                    current_pA_at_150kPa=current150 if fit_gate else 0.0,
                    provenance=str(row.get("provenance", "")) if row else "",
                )
            )
            for pressure in (50.0, 100.0, 150.0):
                if fit_gate:
                    p_open, current = compute_current_pA(row, pressure)
                    gate_status = "current_generated_from_complete_fit"
                    note = "Complete parameter row provided; current is still model-derived and must be externally validated."
                else:
                    p_open, current = 0.0, 0.0
                    gate_status = "blocked_no_current"
                    note = "Missing DN-specific channel parameters; current forced to zero."
                currents.append(
                    PressureCurrentRow(
                        channel=channel,
                        cell_type=cell_type,
                        local_pressure_kpa=pressure,
                        p_open=p_open,
                        current_pA=current,
                        gate_status=gate_status,
                        equation="I = density * area * Popen(P) * (Vm - Erev); Vm fixed -60 mV for audit",
                        boundary_note=note,
                    )
                )
    return audits, currents


def build_summary(audits: list[ChannelParameterAudit], currents: list[PressureCurrentRow], *, seed: int) -> dict[str, Any]:
    dn40 = {}
    if DN40_SUMMARY.exists():
        dn40 = json.loads(DN40_SUMMARY.read_text(encoding="utf-8"))
    pass_count = sum(1 for row in audits if row.fit_gate_pass)
    nonzero_current = [row for row in currents if abs(row.current_pA) > 0.0]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "channel fit interface only; no DN current unless every channel parameter field passes",
        "dn40_all_real_input_blocks_pass": dn40.get("all_real_input_blocks_pass", False),
        "channel_celltype_audit_count": len(audits),
        "channel_celltype_fit_pass_count": pass_count,
        "all_channel_celltype_fits_pass": pass_count == len(audits),
        "nonzero_current_row_count": len(nonzero_current),
        "all_default_currents_zero": len(nonzero_current) == 0,
        "may_run_mechanism_calibrated_network": False,
        "mechanism_calibrated_accepted_count": 0,
        "blocked_pairs": [f"{row.channel}:{row.cell_type}" for row in audits if not row.fit_gate_pass],
        "next_required_data": [
            "DN_E/DN_I_local/DN_I_NO TRPC6/Piezo channel density",
            "reversal potential and Ca permeability fraction",
            "pressure-Popen and activation/inactivation kinetics",
            "fit uncertainty and provenance for every channel/cell-type pair",
        ],
    }


def build_report_zh(summary: dict[str, Any], audits: list[ChannelParameterAudit]) -> str:
    rows = "\n".join(
        f"| {row.channel} | {row.cell_type} | {row.fit_gate_pass} | {row.present_required_field_count}/{row.required_field_count} | {row.current_pA_at_100kPa:.3f} | {row.rejection_reasons} |"
        for row in audits
    )
    return f"""# DN41 mechanosensitive channel parameter fit interface

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN41 将 TRPC6/Piezo pressure-to-current 写成可审查接口。当前没有 DN 特异性参数输入：

- channel-celltype fit pass count: `{summary['channel_celltype_fit_pass_count']}/{summary['channel_celltype_audit_count']}`
- nonzero current rows: `{summary['nonzero_current_row_count']}`
- all default currents zero: `{summary['all_default_currents_zero']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能把 TRPC6/Piezo 写成 DN direct TUS 的真实电流机制。

## 2. Channel audit

| channel | cell type | fit pass | fields present | I at 100 kPa pA | rejection |
| --- | --- | --- | ---: | ---: | --- |
{rows}

## 3. 边界

文献可以支持 TRPC6/Piezo 是候选机械敏感机制，但不能替代 DN_E/DN_I_local/DN_I_NO 的 density、Erev、Ca fraction、pressure-Popen、kinetics 和 uncertainty。缺任一字段时，current 必须保持 0。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN41 通道参数边界

Generated UTC: `{summary['generated_at_utc']}`

- DN41 是 pressure-to-current 接口，不是已完成的通道校准。
- 默认所有 TRPC6/Piezo DN direct current 为 0。
- 只有所有必需字段通过时，才允许生成非零电流。
- 生成非零电流后仍需 DN42 细胞响应和 DN40 真实输入包验证。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = build_channel_parameter_schema()
    audits, currents = audit_channel_parameters(schema)
    summary = build_summary(audits, currents, seed=seed)
    outputs = {
        "channel_parameter_schema": write_csv(output_dir / "dn41_channel_parameter_schema.csv", [asdict(row) for row in schema]),
        "channel_parameter_audit": write_csv(output_dir / "dn41_channel_parameter_audit.csv", [asdict(row) for row in audits]),
        "pressure_current_audit": write_csv(output_dir / "dn41_pressure_current_audit.csv", [asdict(row) for row in currents]),
        "summary": str(output_dir / "dn41_channel_fit_summary.json"),
        "report": str(output_dir / "dn41_channel_parameter_fit_report_zh.md"),
        "boundary": str(output_dir / "dn41_channel_parameter_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_dn40_summary": str(DN40_SUMMARY),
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
