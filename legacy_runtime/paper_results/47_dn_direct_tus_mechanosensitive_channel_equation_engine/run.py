#!/usr/bin/env python3
"""DN47 mechanosensitive channel equation engine.

DN47 is a stricter continuation of DN41.  It implements a unit-explicit
TRPC6/Piezo pressure-to-current equation engine with provenance gates.

The default behavior is intentionally conservative: no DN-specific real or
validated channel-fit rows means no generated current.  Synthetic complete
rows are accepted only for software-path tests and are not counted as real
biophysical evidence.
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


MODULE_NAME = "47_dn_direct_tus_mechanosensitive_channel_equation_engine"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 470001
DEFAULT_PARAMETER_INPUT = MODULE_DIR / "dn47_channel_fit_parameters.csv"

DN41_SUMMARY = PROJECT_ROOT / "paper_results" / "41_dn_direct_tus_channel_parameter_fit_interface" / "dn41_channel_fit_summary.json"
DN46_SUMMARY = PROJECT_ROOT / "paper_results" / "46_dn_direct_tus_dn40_acoustic_safety_reaudit" / "dn46_dn40_acoustic_safety_reaudit_summary.json"

CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")
CHANNELS = ("TRPC6", "Piezo1")
REAL_PROVENANCE_TYPES = {"experimental_fit", "validated_high_fidelity_model"}
SOFTWARE_ONLY_PROVENANCE_TYPES = {"synthetic_complete"}
ALLOWED_PROVENANCE_TYPES = REAL_PROVENANCE_TYPES | SOFTWARE_ONLY_PROVENANCE_TYPES


@dataclass(frozen=True)
class ChannelEquationField:
    field_name: str
    unit: str
    required: bool
    equation_role: str
    acceptance_criterion: str
    literature_anchor: str


@dataclass(frozen=True)
class ChannelFitAudit:
    channel: str
    cell_type: str
    provenance_type: str
    evidence_level: str
    required_field_count: int
    present_required_field_count: int
    unit_gate_pass: bool
    parameter_gate_pass: bool
    real_provenance_gate_pass: bool
    software_path_gate_pass: bool
    may_generate_current_for_real_mechanism: bool
    may_generate_current_for_software_path: bool
    rejection_reasons: str


@dataclass(frozen=True)
class ChannelCurrentTraceRow:
    channel: str
    cell_type: str
    time_ms: float
    local_pressure_kpa: float
    p_open: float
    activation_gate: float
    inactivation_gate: float
    current_pA: float
    ca_current_pA: float
    gate_status: str
    evidence_level: str


@dataclass(frozen=True)
class ChannelCurrentSummaryRow:
    channel: str
    cell_type: str
    evidence_level: str
    gate_status: str
    peak_abs_current_pA: float
    mean_abs_current_pA: float
    final_current_pA: float
    peak_ca_abs_current_pA: float
    pressure_kpa_min: float
    pressure_kpa_max: float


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


def read_rows(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _summary_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _nonempty(value: Any) -> bool:
    return str(value).strip() not in {"", "None", "nan"}


def _float(row: dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        value = row.get(key, default)
        if not _nonempty(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def build_channel_equation_schema() -> list[ChannelEquationField]:
    common: list[tuple[str, str, str, str]] = [
        ("provenance_type", "category", "evidence gate", "experimental_fit or validated_high_fidelity_model for real mechanism"),
        ("channel_density_s_per_m2", "S/m2", "whole-cell conductance scale", "> 0"),
        ("membrane_area_um2", "um2", "area conversion into m2", "> 0"),
        ("reversal_potential_mV", "mV", "current direction", "finite"),
        ("ca_permeability_fraction", "fraction", "Ca-current fraction", "0 <= value <= 1"),
        ("pressure_half_activation_kpa", "kPa", "pressure Popen midpoint", "> 0"),
        ("pressure_slope_kpa", "kPa", "pressure Popen slope", "> 0"),
        ("max_open_probability", "fraction", "Popen upper bound", "0 < value <= 1"),
        ("activation_tau_ms", "ms", "activation kinetics", "> 0"),
        ("inactivation_tau_ms", "ms", "inactivation/desensitization kinetics", "> 0"),
        ("fit_uncertainty", "unitless or CI width", "fit reliability", "finite and >= 0"),
        ("valid_pressure_min_kpa", "kPa", "fit pressure-domain lower bound", ">= 0"),
        ("valid_pressure_max_kpa", "kPa", "fit pressure-domain upper bound", "> valid_pressure_min_kpa"),
        ("source_url_or_doi", "text", "traceable provenance", "non-empty"),
        ("species_or_model", "text", "biological/model context", "non-empty"),
    ]
    rows: list[ChannelEquationField] = []
    for channel in CHANNELS:
        anchor = "Matsushita_2024_PNAS_TRPC6" if channel == "TRPC6" else "Zhu_2023_PNAS_Piezo1"
        for field_name, unit, role, criterion in common:
            rows.append(ChannelEquationField(field_name, unit, True, role, criterion, anchor))
    return rows


def required_fields() -> list[str]:
    return [
        "provenance_type",
        "channel_density_s_per_m2",
        "membrane_area_um2",
        "reversal_potential_mV",
        "ca_permeability_fraction",
        "pressure_half_activation_kpa",
        "pressure_slope_kpa",
        "max_open_probability",
        "activation_tau_ms",
        "inactivation_tau_ms",
        "fit_uncertainty",
        "valid_pressure_min_kpa",
        "valid_pressure_max_kpa",
        "source_url_or_doi",
        "species_or_model",
    ]


def _is_finite(row: dict[str, Any], field: str) -> bool:
    try:
        return math.isfinite(float(row.get(field, "")))
    except (TypeError, ValueError):
        return False


def _unit_gate(row: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    unit_expectations = {
        "channel_density_unit": "S/m2",
        "membrane_area_unit": "um2",
        "reversal_potential_unit": "mV",
        "pressure_unit": "kPa",
        "tau_unit": "ms",
        "current_output_unit": "pA",
    }
    for field, expected in unit_expectations.items():
        observed = str(row.get(field, "")).strip()
        if observed != expected:
            reasons.append(f"unit_{field}_expected_{expected}")
    return len(reasons) == 0, reasons


def audit_parameter_rows(rows: list[dict[str, Any]] | None = None) -> list[ChannelFitAudit]:
    rows = rows or []
    by_key = {(row.get("channel"), row.get("cell_type")): row for row in rows}
    audits: list[ChannelFitAudit] = []
    required = required_fields()
    for channel in CHANNELS:
        for cell_type in CELL_TYPES:
            row = by_key.get((channel, cell_type), {})
            present = sum(1 for field in required if _nonempty(row.get(field)))
            unit_pass, unit_reasons = _unit_gate(row) if row else (False, ["missing_unit_fields"])
            provenance_type = str(row.get("provenance_type", "")).strip()
            reasons: list[str] = []
            if not row:
                reasons.append("missing_row")
            if present < len(required):
                reasons.append("missing_required_fields")
            if provenance_type not in ALLOWED_PROVENANCE_TYPES:
                reasons.append("unsupported_provenance_type")
            reasons.extend(unit_reasons)
            positive_fields = [
                "channel_density_s_per_m2",
                "membrane_area_um2",
                "pressure_half_activation_kpa",
                "pressure_slope_kpa",
                "max_open_probability",
                "activation_tau_ms",
                "inactivation_tau_ms",
            ]
            for field in positive_fields:
                if row and (not _is_finite(row, field) or _float(row, field) <= 0):
                    reasons.append(f"nonpositive_{field}")
            fraction_fields = ["ca_permeability_fraction", "max_open_probability"]
            for field in fraction_fields:
                value = _float(row, field)
                if row and (not _is_finite(row, field) or not (0.0 <= value <= 1.0)):
                    reasons.append(f"out_of_range_{field}")
            if row and (not _is_finite(row, "fit_uncertainty") or _float(row, "fit_uncertainty") < 0):
                reasons.append("invalid_fit_uncertainty")
            if row and _float(row, "valid_pressure_max_kpa") <= _float(row, "valid_pressure_min_kpa"):
                reasons.append("invalid_pressure_range")
            parameter_gate_pass = len(reasons) == 0
            software_path = parameter_gate_pass and provenance_type in ALLOWED_PROVENANCE_TYPES
            real_path = parameter_gate_pass and provenance_type in REAL_PROVENANCE_TYPES
            evidence_level = "real_mechanism_candidate" if real_path else ("software_path_only" if software_path else "blocked")
            audits.append(
                ChannelFitAudit(
                    channel=channel,
                    cell_type=cell_type,
                    provenance_type=provenance_type,
                    evidence_level=evidence_level,
                    required_field_count=len(required),
                    present_required_field_count=present,
                    unit_gate_pass=unit_pass,
                    parameter_gate_pass=parameter_gate_pass,
                    real_provenance_gate_pass=provenance_type in REAL_PROVENANCE_TYPES and parameter_gate_pass,
                    software_path_gate_pass=software_path,
                    may_generate_current_for_real_mechanism=real_path,
                    may_generate_current_for_software_path=software_path,
                    rejection_reasons=";".join(reasons),
                )
            )
    return audits


def pressure_envelope(time_ms: float, *, pressure_kpa: float, stim_start_ms: float, stim_end_ms: float, ramp_ms: float) -> float:
    if time_ms < stim_start_ms or time_ms > stim_end_ms:
        return 0.0
    if ramp_ms <= 0:
        return float(pressure_kpa)
    if time_ms < stim_start_ms + ramp_ms:
        return float(pressure_kpa) * (time_ms - stim_start_ms) / ramp_ms
    if time_ms > stim_end_ms - ramp_ms:
        return float(pressure_kpa) * max(0.0, (stim_end_ms - time_ms) / ramp_ms)
    return float(pressure_kpa)


def pressure_to_popen(pressure_kpa: float, row: dict[str, Any]) -> float:
    if pressure_kpa <= 0:
        return 0.0
    half = _float(row, "pressure_half_activation_kpa")
    slope = max(_float(row, "pressure_slope_kpa"), 1.0e-9)
    max_open = _float(row, "max_open_probability")
    x = (pressure_kpa - half) / slope
    return max(0.0, min(max_open, max_open / (1.0 + math.exp(-x))))


def _tau_update(old: float, target: float, dt_ms: float, tau_ms: float) -> float:
    tau = max(float(tau_ms), 1.0e-9)
    alpha = 1.0 - math.exp(-float(dt_ms) / tau)
    return old + alpha * (target - old)


def _pressure_range_ok(row: dict[str, Any], pressures: list[float]) -> bool:
    nonzero = [p for p in pressures if p > 0.0]
    if not nonzero:
        return True
    return min(nonzero) >= _float(row, "valid_pressure_min_kpa") and max(nonzero) <= _float(row, "valid_pressure_max_kpa")


def compute_current_traces(
    rows: list[dict[str, Any]] | None = None,
    audits: list[ChannelFitAudit] | None = None,
    *,
    pressure_kpa: float = 100.0,
    vm_mV: float = -60.0,
    stim_start_ms: float = 100.0,
    stim_end_ms: float = 600.0,
    dt_ms: float = 10.0,
    t_end_ms: float = 800.0,
    real_only: bool = True,
) -> tuple[list[ChannelCurrentTraceRow], list[ChannelCurrentSummaryRow]]:
    rows = rows or []
    audits = audits if audits is not None else audit_parameter_rows(rows)
    by_key = {(row.get("channel"), row.get("cell_type")): row for row in rows}
    audit_by_key = {(audit.channel, audit.cell_type): audit for audit in audits}
    trace_rows: list[ChannelCurrentTraceRow] = []
    summary_rows: list[ChannelCurrentSummaryRow] = []

    times = [round(t, 9) for t in _frange(0.0, t_end_ms, dt_ms)]
    for channel in CHANNELS:
        for cell_type in CELL_TYPES:
            row = by_key.get((channel, cell_type), {})
            audit = audit_by_key[(channel, cell_type)]
            allowed = audit.may_generate_current_for_real_mechanism if real_only else audit.may_generate_current_for_software_path
            evidence_level = audit.evidence_level
            act_gate = 0.0
            inact_gate = 1.0
            cell_trace: list[ChannelCurrentTraceRow] = []
            pressures = [
                pressure_envelope(t, pressure_kpa=pressure_kpa, stim_start_ms=stim_start_ms, stim_end_ms=stim_end_ms, ramp_ms=20.0)
                for t in times
            ]
            if allowed and not _pressure_range_ok(row, pressures):
                allowed = False
                evidence_level = "blocked_pressure_outside_fit_range"
            for t, local_p in zip(times, pressures):
                if allowed:
                    p_open = pressure_to_popen(local_p, row)
                    act_gate = _tau_update(act_gate, p_open, dt_ms, _float(row, "activation_tau_ms"))
                    target_inact = 1.0 - 0.35 * p_open
                    inact_gate = _tau_update(inact_gate, target_inact, dt_ms, _float(row, "inactivation_tau_ms"))
                    area_m2 = _float(row, "membrane_area_um2") * 1.0e-12
                    conductance_s = _float(row, "channel_density_s_per_m2") * area_m2 * act_gate * inact_gate
                    current_pA = conductance_s * ((float(vm_mV) - _float(row, "reversal_potential_mV")) * 1.0e-3) * 1.0e12
                    ca_pA = current_pA * _float(row, "ca_permeability_fraction")
                    status = "real_current_generated" if audit.may_generate_current_for_real_mechanism else "software_path_current_generated"
                else:
                    p_open = 0.0
                    current_pA = 0.0
                    ca_pA = 0.0
                    status = "blocked_no_current"
                cell_trace.append(
                    ChannelCurrentTraceRow(
                        channel=channel,
                        cell_type=cell_type,
                        time_ms=float(t),
                        local_pressure_kpa=float(local_p),
                        p_open=float(p_open),
                        activation_gate=float(act_gate),
                        inactivation_gate=float(inact_gate),
                        current_pA=float(current_pA),
                        ca_current_pA=float(ca_pA),
                        gate_status=status,
                        evidence_level=evidence_level,
                    )
                )
            trace_rows.extend(cell_trace)
            abs_currents = [abs(row.current_pA) for row in cell_trace]
            ca_abs = [abs(row.ca_current_pA) for row in cell_trace]
            status_values = {row.gate_status for row in cell_trace}
            summary_rows.append(
                ChannelCurrentSummaryRow(
                    channel=channel,
                    cell_type=cell_type,
                    evidence_level=evidence_level,
                    gate_status=";".join(sorted(status_values)),
                    peak_abs_current_pA=max(abs_currents) if abs_currents else 0.0,
                    mean_abs_current_pA=sum(abs_currents) / len(abs_currents) if abs_currents else 0.0,
                    final_current_pA=cell_trace[-1].current_pA if cell_trace else 0.0,
                    peak_ca_abs_current_pA=max(ca_abs) if ca_abs else 0.0,
                    pressure_kpa_min=min(pressures) if pressures else 0.0,
                    pressure_kpa_max=max(pressures) if pressures else 0.0,
                )
            )
    return trace_rows, summary_rows


def _frange(start: float, stop: float, step: float) -> Iterable[float]:
    n = 0
    value = start
    while value <= stop + 1.0e-9:
        yield value
        n += 1
        value = start + n * step


def build_summary(
    audits: list[ChannelFitAudit],
    trace_summaries: list[ChannelCurrentSummaryRow],
    *,
    seed: int,
    parameter_input: Path,
    real_only: bool,
) -> dict[str, Any]:
    dn41 = _summary_json(DN41_SUMMARY)
    dn46 = _summary_json(DN46_SUMMARY)
    real_pass_count = sum(1 for audit in audits if audit.may_generate_current_for_real_mechanism)
    software_pass_count = sum(1 for audit in audits if audit.may_generate_current_for_software_path)
    nonzero = [row for row in trace_summaries if row.peak_abs_current_pA > 0.0]
    real_nonzero = [row for row in trace_summaries if row.peak_abs_current_pA > 0.0 and row.evidence_level == "real_mechanism_candidate"]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "parameter_input": str(parameter_input),
        "real_only_trace_mode": bool(real_only),
        "claim_boundary": (
            "mechanosensitive channel equation engine only; real DN biophysical mechanism requires real provenance, "
            "DN cell-type response validation, acoustic/safety inputs, and integrated DN44 rerun."
        ),
        "channel_celltype_pair_count": len(audits),
        "real_fit_pass_count": real_pass_count,
        "software_path_fit_pass_count": software_pass_count,
        "all_real_channel_fits_pass": real_pass_count == len(audits),
        "nonzero_trace_summary_count": len(nonzero),
        "real_nonzero_trace_summary_count": len(real_nonzero),
        "all_default_currents_zero": len(nonzero) == 0,
        "may_update_dn41_real_channel_gate": real_pass_count == len(audits) and len(real_nonzero) == len(audits),
        "may_update_dn44_integrated_gate": False,
        "mechanism_calibrated_accepted_count": 0,
        "blocked_pairs": [f"{audit.channel}:{audit.cell_type}" for audit in audits if not audit.may_generate_current_for_real_mechanism],
        "dn41_prior_all_channel_fits_pass": dn41.get("all_channel_celltype_fits_pass", False),
        "dn46_prior_all_real_input_blocks_pass": dn46.get("dn40_reaudited_all_real_input_blocks_pass", False),
        "literature_support_boundary": {
            "TRPC6": "Matsushita et al., PNAS 2024 supports TRPC6 as a mechanosensitive ultrasound neuromodulation candidate, not DN-specific parameter values.",
            "Piezo1": "Zhu et al., PNAS 2023 supports Piezo1 mechanosensitivity in ultrasound contexts, not DN-specific response calibration.",
            "Ca_amplification": "Yoo et al., Nature Communications 2022 supports mechanosensitive Ca/channel amplification logic, not a fitted DN model.",
        },
        "next_required_action": [
            "Fill DN_E/DN_I_local/DN_I_NO channel-fit CSV with experimental_fit or validated_high_fidelity_model provenance.",
            "Keep pressure values inside valid_pressure_min/max; reject otherwise.",
            "Pass DN42 response ingest before using generated currents as network perturbations.",
            "Run DN44 integrated gate only after DN40/DN41/DN42/DN43 all pass.",
        ],
    }


def build_report_zh(summary: dict[str, Any], audits: list[ChannelFitAudit]) -> str:
    rows = "\n".join(
        f"| {audit.channel} | {audit.cell_type} | {audit.evidence_level} | {audit.real_provenance_gate_pass} | {audit.unit_gate_pass} | {audit.parameter_gate_pass} | {audit.rejection_reasons or 'pass'} |"
        for audit in audits
    )
    return f"""# DN47：TRPC6/Piezo 机械敏感通道方程引擎

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN47 将 DN41 的 pressure-to-current 接口升级为有单位、有动力学、有 provenance 守门的通道方程引擎。当前默认输入下：

- real fit pass count: `{summary['real_fit_pass_count']}/{summary['channel_celltype_pair_count']}`
- software-path fit pass count: `{summary['software_path_fit_pass_count']}/{summary['channel_celltype_pair_count']}`
- nonzero trace summaries: `{summary['nonzero_trace_summary_count']}`
- real nonzero trace summaries: `{summary['real_nonzero_trace_summary_count']}`
- all default currents zero: `{summary['all_default_currents_zero']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能说 TRPC6/Piezo 已经在齿状核 DN_E、DN_I_local 或 DN_I_NO 中完成真实校准；DN47 只是把未来真实参数如何进入模型写成可审计的方程层。

## 2. 方程与单位

通道电流采用：

`I_channel = density_S_per_m2 * area_m2 * activation_gate * inactivation_gate * (Vm - Erev)`

其中 `Popen(pressure)` 使用 logistic 压力响应，activation/inactivation 采用一阶时间常数更新。所有输入必须显式声明 `S/m2`、`um2`、`mV`、`kPa`、`ms` 和输出 `pA`。

## 3. Channel-celltype audit

| channel | cell type | evidence level | real provenance | unit pass | parameter pass | rejection |
| --- | --- | --- | --- | --- | --- | --- |
{rows}

## 4. 文献支撑与边界

- Matsushita et al., PNAS 2024：支持 TRPC6 是超声神经调控的重要机械敏感候选通道，但不提供 DN 特异的 density/Popen/kinetics。
- Zhu et al., PNAS 2023：支持 Piezo1 机械敏感通道与超声效应相关，但不能替代 DN_E/DN_I_local/DN_I_NO 的参数拟合。
- Yoo et al., Nature Communications 2022：支持机械敏感 Ca influx 与离子通道放大的机制链条，但不是 DN 直接 TUS 的完整校准。

## 5. 下一步

下一轮不应继续调网络权重，而应补 DN42 的细胞类型响应真实数据接入：同一声剂量下分别测量或高保真模拟 DN_E、DN_I_local、DN_I_NO 的 delta-rate、Ca response、burstiness、rebound，并通过 sham/auditory/off-target 控制。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN47 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN47 是通道方程引擎，不是 DN direct TUS 治疗或网络疗效结论。
- `synthetic_complete` 只允许测试软件路径，不计入 `real_fit_pass_count`。
- 没有 `experimental_fit` 或 `validated_high_fidelity_model` provenance 时，真实机制电流必须保持 0。
- 真实通道电流即使生成，也必须通过 DN42 细胞类型响应与 DN44 integrated rerun gate，才能进入网络候选窗口。
- 当前 `mechanism_calibrated_accepted_count = 0`。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    parameter_input: Path = DEFAULT_PARAMETER_INPUT,
    real_only: bool = True,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = read_rows(Path(parameter_input))
    schema = build_channel_equation_schema()
    audits = audit_parameter_rows(rows)
    traces, trace_summaries = compute_current_traces(rows, audits, real_only=real_only)
    summary = build_summary(audits, trace_summaries, seed=seed, parameter_input=Path(parameter_input), real_only=real_only)
    outputs = {
        "channel_equation_schema": write_csv(output_dir / "dn47_channel_equation_schema.csv", [asdict(row) for row in schema]),
        "channel_fit_audit": write_csv(output_dir / "dn47_channel_fit_audit.csv", [asdict(row) for row in audits]),
        "channel_current_traces": write_csv(output_dir / "dn47_channel_current_traces.csv", [asdict(row) for row in traces]),
        "channel_current_summary": write_csv(output_dir / "dn47_channel_current_summary.csv", [asdict(row) for row in trace_summaries]),
        "summary": str(output_dir / "dn47_channel_equation_engine_summary.json"),
        "report": str(output_dir / "dn47_channel_equation_engine_report_zh.md"),
        "boundary": str(output_dir / "dn47_channel_equation_engine_boundary_zh.md"),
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
            "source_summaries": {
                "dn41_summary": str(DN41_SUMMARY),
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
    parser.add_argument("--parameter-input", type=Path, default=DEFAULT_PARAMETER_INPUT)
    parser.add_argument("--software-path", action="store_true", help="Allow synthetic_complete rows to generate software-path currents.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        parameter_input=args.parameter_input,
        real_only=not bool(args.software_path),
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
