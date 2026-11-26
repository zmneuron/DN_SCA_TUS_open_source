#!/usr/bin/env python3
"""DN-direct TUS mechanism-gated microzone assay.

This branch does not replace DN30. It joins the DN30 spiking-microzone
candidate results with the stricter real-channel audit branch and adds explicit
gates for the known missing mechanisms:

    DN30 proxy candidate response
        + real channel audit
        + skull/cerebellum/DN acoustic propagation gate
        + DN cell-type calibration gate
        + DN subtype proportion gate
        + PC-DN-IO loop and safety gates
        -> calibrated vs exploratory decision

The point is deliberately conservative. DN30 can still show a bidirectional
construction candidate, but this branch prevents that candidate from being
reported as a real biophysical DN-direct TUS window until the missing evidence
is present.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "31_dn_direct_tus_mechanism_gated_microzone"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 310001
DEFAULT_FIGURE_DIR = Path("D:/Documents/DN_SCA_TUS_nature_png/DN_direct_TUS_mechanism_gated_microzone")

DN30_MICROZONE = PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_spiking_microzone" / "run.py"
REAL_CHANNEL = PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_real_channel_calibration" / "run.py"


@dataclass(frozen=True)
class MechanismGateRecord:
    gate: str
    layer: str
    status: str
    pass_gate: bool
    evidence_source: str
    evidence_value: str
    implication: str
    required_next_step: str


@dataclass(frozen=True)
class CandidateWindowRecord:
    scenario_id: str
    condition: str
    network_state: str
    nominal_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    polarity_label: str
    dn_e_rate_hz: float
    dn_i_local_rate_hz: float
    dn_i_no_rate_hz: float
    toward_normal_score: float
    worsening_score: float
    healthy_cost_score: float
    dn30_full_gate_pass: bool
    real_channel_gate_pass: bool
    acoustic_gate_pass: bool
    cell_type_gate_pass: bool
    subtype_ratio_gate_pass: bool
    full_loop_gate_pass: bool
    thermal_cavitation_gate_pass: bool
    normal_tus_physiology_gate_pass: bool
    calibrated_acceptance: bool
    final_classification: str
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


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def ensure_dn30_outputs(seed: int) -> dict[str, Any]:
    dn30 = load_module(DN30_MICROZONE, "dn30_spiking_microzone_for_dn31")
    required = [
        DN30_MICROZONE.parent / "dn_spiking_summary.csv",
        DN30_MICROZONE.parent / "dn_full_gate_summary.json",
        DN30_MICROZONE.parent / "dn_tus_response_provenance.csv",
    ]
    if not all(path.exists() for path in required):
        return dn30.run_experiment(DN30_MICROZONE.parent, seed=seed)
    gate = json.loads((DN30_MICROZONE.parent / "dn_full_gate_summary.json").read_text(encoding="utf-8"))
    return {
        "output_dir": str(DN30_MICROZONE.parent),
        "outputs": {
            "dn_spiking_summary": str(DN30_MICROZONE.parent / "dn_spiking_summary.csv"),
            "dn_full_gate_summary": str(DN30_MICROZONE.parent / "dn_full_gate_summary.json"),
            "dn_tus_response_provenance": str(DN30_MICROZONE.parent / "dn_tus_response_provenance.csv"),
        },
        "gate_summary": gate,
    }


def ensure_real_channel_outputs(seed: int) -> dict[str, Any]:
    real = load_module(REAL_CHANNEL, "dn_real_channel_for_dn31")
    required = [
        REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json",
        REAL_CHANNEL.parent / "dn_real_channel_gate_matrix.csv",
        REAL_CHANNEL.parent / "dn_trpc6_piezo_missingness_matrix.csv",
    ]
    if not all(path.exists() for path in required):
        return real.run_experiment(REAL_CHANNEL.parent, seed=seed)
    gate = json.loads((REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json").read_text(encoding="utf-8"))
    return {
        "output_dir": str(REAL_CHANNEL.parent),
        "outputs": {
            "dn_real_channel_gate_summary": str(REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json"),
            "dn_real_channel_gate_matrix": str(REAL_CHANNEL.parent / "dn_real_channel_gate_matrix.csv"),
            "dn_trpc6_piezo_missingness_matrix": str(REAL_CHANNEL.parent / "dn_trpc6_piezo_missingness_matrix.csv"),
            "dn_real_channel_parameter_table": str(REAL_CHANNEL.parent / "dn_real_channel_parameter_table.csv"),
        },
        "gate_summary": gate,
    }


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def as_bool(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def build_mechanism_gates(dn30_gate: dict[str, Any], real_gate: dict[str, Any]) -> list[MechanismGateRecord]:
    real_count = int(real_gate.get("full_real_channel_dn_direct_tus_window_count", 0) or 0)
    proxy_count = int(dn30_gate.get("full_gate_accepted_count", 0) or 0)
    stress_count = int(dn30_gate.get("negative_or_stress_count", 0) or 0)
    return [
        MechanismGateRecord(
            gate="DN30_bidirectional_proxy_candidate",
            layer="network_result",
            status="pass_proxy" if dn30_gate.get("bidirectional_result_present") else "fail",
            pass_gate=bool(dn30_gate.get("bidirectional_result_present")),
            evidence_source=str(DN30_MICROZONE.parent / "dn_full_gate_summary.json"),
            evidence_value=f"accepted={proxy_count}; negative_or_stress={stress_count}",
            implication="DN direct spiking microzone can produce toward-normal and worsening candidates.",
            required_next_step="Keep as exploratory candidate unless all downstream mechanism gates pass.",
        ),
        MechanismGateRecord(
            gate="TRPC6_Piezo_DN_pressure_to_current",
            layer="mechanosensitive_channel",
            status="fail_blocked",
            pass_gate=False,
            evidence_source=str(REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json"),
            evidence_value="TRPC6/Piezo1 listed as blocked_missing_parameter_modules",
            implication="Cannot convert pressure/PRF/duty into DN_E or DN_I_local mechanosensitive ionic current.",
            required_next_step="Fit DN_E/DN_I TRPC6/Piezo conductance density, reversal, kinetics, and pressure-Popen curves.",
        ),
        MechanismGateRecord(
            gate="T_type_Ca_KCa_equation_level",
            layer="downstream_channel_dynamics",
            status="pass_equation_level",
            pass_gate=True,
            evidence_source=str(REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json"),
            evidence_value="T-type Ca and KCa/AHP equation-level modules pass; Ca_real remains internal scale",
            implication="Can model rebound/adaptation after an imposed current, but not the upstream TUS transduction.",
            required_next_step="Couple calibrated mechanosensitive current to Ca/KCa/T-type state equations.",
        ),
        MechanismGateRecord(
            gate="DN_E_DN_I_cell_type_TUS_response",
            layer="cell_type_calibration",
            status="fail_missing_dn_specific_response",
            pass_gate=False,
            evidence_source=str(REAL_CHANNEL.parent / "dn_sonic_recruitment_audit.csv"),
            evidence_value="Local DCN_Proj/DCN_Int recruitment table is pressure-flat or not DN subtype fit",
            implication="DN_E, DN_I_local, and DN_I_NO response polarity remains hypothesis/proxy.",
            required_next_step="Acquire DN cell-type calcium/ephys response curves across pressure x PRF x duty.",
        ),
        MechanismGateRecord(
            gate="skull_cerebellum_DN_acoustic_propagation",
            layer="acoustic_dose",
            status="fail_proxy_only",
            pass_gate=False,
            evidence_source=str(DN30_MICROZONE.parent / "dn_tus_response_provenance.csv"),
            evidence_value="pressure_volume local dose proxy; no skull/cerebellum/DN propagation, heating, or cavitation solve",
            implication="Local pressure is not a calibrated DN acoustic dose.",
            required_next_step="Run subject/atlas skull-aware acoustic simulation with DN and off-target masks.",
        ),
        MechanismGateRecord(
            gate="DN_I_local_DN_I_NO_cell_ratio",
            layer="cell_type_proportion",
            status="fail_functional_proxy",
            pass_gate=False,
            evidence_source=str(DN30_MICROZONE.parent / "dn_microzone_nodes.csv"),
            evidence_value="DN_I_local and DN_I_NO are functional proxy populations, not validated DN subtype fractions",
            implication="Subtype-specific guardrails are useful but not anatomical cell-ratio evidence.",
            required_next_step="Constrain DN inhibitory subtype counts with histology/transcriptomics/anatomical literature.",
        ),
        MechanismGateRecord(
            gate="PC_DN_IO_full_loop",
            layer="network_circuit",
            status="fail_incomplete_loop",
            pass_gate=False,
            evidence_source=str(DN30_MICROZONE.parent / "dn_microzone_edges.csv"),
            evidence_value="DN local E-I/NO plus IO_proxy only; no calibrated PC-DN-IO closed loop",
            implication="Rebound and nucleo-olivary risk are proxies rather than full circuit predictions.",
            required_next_step="Add calibrated PC input, IO feedback, rebound timing, and negative controls without PC direct TUS gain.",
        ),
        MechanismGateRecord(
            gate="thermal_cavitation_safety_boundary",
            layer="safety_physics",
            status="fail_missing",
            pass_gate=False,
            evidence_source="not available in DN30/DN31 local branch",
            evidence_value="No temperature rise, MI, cavitation index, or skull absorption safety calculation",
            implication="High duty/high PRF rejection is model stress, not formal ultrasound safety validation.",
            required_next_step="Compute intensity, MI/TI proxies, temperature rise, and cavitation risk for each parameter window.",
        ),
        MechanismGateRecord(
            gate="Normal_TUS_true_physiology_validation",
            layer="healthy_control",
            status="partial_model_gate_only",
            pass_gate=False,
            evidence_source=str(DN30_MICROZONE.parent / "dn_spiking_summary.csv"),
            evidence_value="Normal+TUS healthy-cost is simulated only; no real healthy DN physiology validation",
            implication="Healthy-cost gate prevents obvious model over-suppression but is not biological validation.",
            required_next_step="Validate Normal+TUS against healthy DN firing, burstiness, rebound, and behavioral safety data.",
        ),
        MechanismGateRecord(
            gate="full_mechanism_calibrated_DN_direct_TUS_window",
            layer="final_acceptance",
            status="fail_blocked" if real_count == 0 else "unclear",
            pass_gate=False,
            evidence_source=str(REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json"),
            evidence_value=f"full_real_channel_dn_direct_tus_window_count={real_count}",
            implication="No DN direct TUS candidate may be called real-mechanism calibrated yet.",
            required_next_step="Repeat DN30 network scan only after all upstream gates pass.",
        ),
    ]


def build_candidate_records(
    spiking_rows: list[dict[str, str]],
    mechanism_gates: list[MechanismGateRecord],
) -> list[CandidateWindowRecord]:
    gate_pass = {gate.gate: gate.pass_gate for gate in mechanism_gates}
    rows: list[CandidateWindowRecord] = []
    for row in spiking_rows:
        if row.get("network_state") != "SCA_DN_I_high":
            continue
        if not as_bool(row.get("accepted_suppressive_window")) and row.get("polarity_label") not in {"mixed-worsening", "stress-only"}:
            continue
        dn30_pass = as_bool(row.get("full_gate_pass"))
        acoustic = gate_pass["skull_cerebellum_DN_acoustic_propagation"]
        cell_type = gate_pass["DN_E_DN_I_cell_type_TUS_response"]
        ratio = gate_pass["DN_I_local_DN_I_NO_cell_ratio"]
        loop = gate_pass["PC_DN_IO_full_loop"]
        safety = gate_pass["thermal_cavitation_safety_boundary"]
        normal_phys = gate_pass["Normal_TUS_true_physiology_validation"]
        real_channel = gate_pass["TRPC6_Piezo_DN_pressure_to_current"] and gate_pass["T_type_Ca_KCa_equation_level"]
        calibrated = all([dn30_pass, real_channel, acoustic, cell_type, ratio, loop, safety, normal_phys])
        reasons: list[str] = []
        if dn30_pass and not calibrated:
            reasons.append("proxy_candidate_only")
        if not real_channel:
            reasons.append("blocked_real_channel_transduction")
        if not acoustic:
            reasons.append("blocked_acoustic_propagation")
        if not cell_type:
            reasons.append("blocked_dn_cell_type_response")
        if not ratio:
            reasons.append("blocked_dn_i_subtype_ratio")
        if not loop:
            reasons.append("blocked_full_pc_dn_io_loop")
        if not safety:
            reasons.append("blocked_thermal_cavitation_safety")
        if not normal_phys:
            reasons.append("blocked_real_normal_tus_validation")
        if as_bool(row.get("rejected")):
            reasons.append(row.get("rejection_reasons", "rejected"))
        if calibrated:
            final = "mechanism-calibrated-accepted"
        elif dn30_pass:
            final = "exploratory-proxy-candidate"
        elif row.get("polarity_label") in {"mixed-worsening", "stress-only"}:
            final = "negative-or-stress-evidence"
        else:
            final = "rejected"
        rows.append(
            CandidateWindowRecord(
                scenario_id=row.get("scenario_id", ""),
                condition=row.get("condition", ""),
                network_state=row.get("network_state", ""),
                nominal_pressure_kpa=as_float(row.get("nominal_pressure_kpa")),
                prf_hz=as_float(row.get("prf_hz")),
                duty_cycle=as_float(row.get("duty_cycle")),
                polarity_label=row.get("polarity_label", ""),
                dn_e_rate_hz=as_float(row.get("dn_e_rate_hz")),
                dn_i_local_rate_hz=as_float(row.get("dn_i_local_rate_hz")),
                dn_i_no_rate_hz=as_float(row.get("dn_i_no_rate_hz")),
                toward_normal_score=as_float(row.get("toward_normal_score")),
                worsening_score=as_float(row.get("worsening_score")),
                healthy_cost_score=as_float(row.get("healthy_cost_score")),
                dn30_full_gate_pass=dn30_pass,
                real_channel_gate_pass=real_channel,
                acoustic_gate_pass=acoustic,
                cell_type_gate_pass=cell_type,
                subtype_ratio_gate_pass=ratio,
                full_loop_gate_pass=loop,
                thermal_cavitation_gate_pass=safety,
                normal_tus_physiology_gate_pass=normal_phys,
                calibrated_acceptance=calibrated,
                final_classification=final,
                rejection_reasons=";".join(reason for reason in reasons if reason),
            )
        )
    return rows


def build_summary(
    dn30_gate: dict[str, Any],
    real_gate: dict[str, Any],
    mechanism_gates: list[MechanismGateRecord],
    candidate_rows: list[CandidateWindowRecord],
    *,
    seed: int,
) -> dict[str, Any]:
    gate_status = {gate.gate: gate.status for gate in mechanism_gates}
    proxy_candidates = [row for row in candidate_rows if row.final_classification == "exploratory-proxy-candidate"]
    negative = [row for row in candidate_rows if row.final_classification == "negative-or-stress-evidence"]
    calibrated = [row for row in candidate_rows if row.calibrated_acceptance]
    representative_proxy = sorted(
        proxy_candidates,
        key=lambda row: (abs(row.dn_e_rate_hz - 48.15), row.healthy_cost_score),
    )[:5]
    representative_negative = sorted(negative, key=lambda row: row.worsening_score, reverse=True)[:5]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "mechanism-gated construction result; no therapy efficacy; no calibrated DN direct TUS window yet",
        "source_branches": {
            "dn30_spiking_microzone": str(DN30_MICROZONE.parent),
            "real_channel_audit": str(REAL_CHANNEL.parent),
        },
        "dn30_proxy_bidirectional_present": bool(dn30_gate.get("bidirectional_result_present")),
        "dn30_full_gate_accepted_count": int(dn30_gate.get("full_gate_accepted_count", 0) or 0),
        "dn30_negative_or_stress_count": int(dn30_gate.get("negative_or_stress_count", 0) or 0),
        "real_channel_bidirectional_result_present": bool(real_gate.get("real_channel_bidirectional_result_present")),
        "full_real_channel_dn_direct_tus_window_count": int(real_gate.get("full_real_channel_dn_direct_tus_window_count", 0) or 0),
        "exploratory_proxy_candidate_count": len(proxy_candidates),
        "negative_or_stress_candidate_count": len(negative),
        "mechanism_calibrated_accepted_count": len(calibrated),
        "all_required_mechanism_gates_pass": all(gate.pass_gate for gate in mechanism_gates),
        "mechanism_gate_status": gate_status,
        "equation_level_modules_available": real_gate.get("equation_level_calibrated_modules", []),
        "blocked_modules": real_gate.get("blocked_missing_parameter_modules", []),
        "representative_proxy_candidates": [asdict(row) for row in representative_proxy],
        "representative_negative_examples": [asdict(row) for row in representative_negative],
        "interpretation": (
            "DN30 bidirectional windows remain exploratory proxy candidates. DN31 blocks calibrated acceptance "
            "because DN-specific mechanosensitive current, skull/cerebellum/DN acoustic propagation, cell-type "
            "response curves, subtype ratios, full PC-DN-IO loop, safety physics, and real Normal+TUS validation "
            "are missing."
        ),
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    proxy_rows = "\n".join(
        "| {scenario_id} | {nominal_pressure_kpa:.0f} | {prf_hz:.0f} | {duty_cycle:.2f} | {polarity_label} | {dn_e_rate_hz:.2f} | {dn_i_local_rate_hz:.2f} | {dn_i_no_rate_hz:.2f} | {final_classification} |".format(**row)
        for row in summary["representative_proxy_candidates"]
    )
    negative_rows = "\n".join(
        "| {scenario_id} | {nominal_pressure_kpa:.0f} | {prf_hz:.0f} | {duty_cycle:.2f} | {polarity_label} | {dn_e_rate_hz:.2f} | {dn_i_local_rate_hz:.2f} | {dn_i_no_rate_hz:.2f} | {worsening_score:.3f} |".format(**row)
        for row in summary["representative_negative_examples"]
    )
    gate_rows = "\n".join(
        f"| {gate} | {status} |"
        for gate, status in summary["mechanism_gate_status"].items()
    )
    return f"""# DN direct TUS 机制守门 microzone 模型修订报告

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论摘要

本分支 `31_dn_direct_tus_mechanism_gated_microzone` 将 DN30 的 spiking microzone 双向候选结果与真实通道校准审计合并。修订后的核心结论是：

- DN30 仍显示 `dn30_proxy_bidirectional_present = {summary['dn30_proxy_bidirectional_present']}`，说明 reduced spiking microzone 层存在 DN direct 双向候选。
- 但 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`，即目前没有任何窗口可被写成真实生物物理校准后的 DN direct TUS 调控窗口。
- `T-type Ca` 与 `KCa/AHP` 已达到方程/单位可审计层；但 TRPC6/Piezo、DN 细胞型响应、完整声场传播、DN_I_local/DN_I_NO 真实比例、PC-DN-IO 环路、安全边界和真实 Normal+TUS 验证仍未完成。

因此，当前正确表述是：**DN direct TUS 可以产生机制约束的双向候选结果，但尚不能宣称已经具备真实通道-声场-细胞型校准后的双向调控机制。**

## 2. 机制守门矩阵

| gate | status |
| --- | --- |
{gate_rows}

## 3. 保留的 exploratory proxy 候选

这些窗口在 DN30 网络层通过 full gate，但在 DN31 被降级为 `exploratory-proxy-candidate`，原因是上游真实机制校准未通过。

| scenario | pressure kPa | PRF Hz | duty | polarity | DN_E Hz | DN_I_local Hz | DN_I_NO Hz | final |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
{proxy_rows}

## 4. 保留的 negative/stress 证据

这些窗口仍可作为参数风险证据，说明 high duty/high PRF 在当前构建模型中会破坏 DN_I_local/DN_I_NO 或诱发 rebound/worsening。

| scenario | pressure kPa | PRF Hz | duty | polarity | DN_E Hz | DN_I_local Hz | DN_I_NO Hz | worsening |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
{negative_rows}

## 5. 对模型的具体修改

1. 新增双层结果语义：`exploratory_proxy_candidate` 与 `mechanism_calibrated_accepted` 分离。
2. TRPC6/Piezo 不再允许隐式产生 DN direct current；只有完成 DN_E/DN_I pressure-to-current 校准后才可打开。
3. 声场从 local dose proxy 降级为 `acoustic_gate = fail_proxy_only`；需要颅骨-小脑-DN 传播、温升和空化计算。
4. `DN_I_local` / `DN_I_NO` 保留为功能分型 proxy，但不能写作已验证真实细胞比例。
5. PC-DN-IO 完整闭环和 Normal+TUS 生理验证被写成硬门控，而不是报告讨论里的软限制。

## 6. 当前允许与不允许的结论

允许写：中等 PRF/duty 的 DN direct 参数在 DN30 构建模型中可产生 toward-normal 候选，高 PRF/high duty 可产生 worsening/stress 候选。

不允许写：这些窗口已经是真实通道校准、完整声场校准或治疗有效参数。更不能写成“真实机制校准后的 DN direct TUS 双向窗口”。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN31 机制守门边界

Generated UTC: `{summary['generated_at_utc']}`

1. DN31 不替换 DN30；DN30 是 spiking microzone exploratory branch，DN31 是 mechanism-gated interpretation branch。
2. `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`，因此不能宣称已有真实机制校准后的 DN direct TUS 双向窗口。
3. `TRPC6/Piezo` 当前为文献机制锚点和缺口清单，不是 DN_E/DN_I 的真实通道方程。
4. `Ca_real`、KCa/AHP、T-type Ca 可用于下游动力学审计，但不能替代上游 TUS mechanotransduction。
5. `DN_I_local` 与 `DN_I_NO` 仍是功能分型 proxy；报告主线可以使用，但必须标明非真实细胞比例。
6. local pressure 仍不是完整颅骨-小脑-DN 声场传播；高 duty/high PRF stress 不是正式安全学结论。
7. PC direct TUS gain 仍必须为 0；PC 只允许作为 comparator/off-target/upstream control。
"""


def copy_reference_outputs(output_dir: Path) -> dict[str, str]:
    copied: dict[str, str] = {}
    references = {
        "dn30_spiking_summary": DN30_MICROZONE.parent / "dn_spiking_summary.csv",
        "dn30_full_gate_summary": DN30_MICROZONE.parent / "dn_full_gate_summary.json",
        "real_channel_gate_summary": REAL_CHANNEL.parent / "dn_real_channel_gate_summary.json",
        "real_channel_gate_matrix": REAL_CHANNEL.parent / "dn_real_channel_gate_matrix.csv",
    }
    for key, src in references.items():
        if src.exists():
            dest = output_dir / f"source_{src.name}"
            shutil.copyfile(src, dest)
            copied[key] = str(dest)
    return copied


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dn30_payload = ensure_dn30_outputs(seed)
    real_payload = ensure_real_channel_outputs(seed)
    dn30_gate = dn30_payload["gate_summary"]
    real_gate = real_payload["gate_summary"]

    mechanism_gates = build_mechanism_gates(dn30_gate, real_gate)
    spiking_rows = read_csv(DN30_MICROZONE.parent / "dn_spiking_summary.csv")
    candidate_rows = build_candidate_records(spiking_rows, mechanism_gates)
    summary = build_summary(dn30_gate, real_gate, mechanism_gates, candidate_rows, seed=seed)

    outputs = {
        "dn31_mechanism_gate_matrix": write_csv(output_dir / "dn31_mechanism_gate_matrix.csv", [asdict(row) for row in mechanism_gates]),
        "dn31_candidate_window_audit": write_csv(output_dir / "dn31_candidate_window_audit.csv", [asdict(row) for row in candidate_rows]),
        "dn31_mechanism_gate_summary": str(output_dir / "dn31_mechanism_gate_summary.json"),
        "report": str(output_dir / "dn31_mechanism_gated_microzone_report_zh.md"),
        "boundary": str(output_dir / "dn31_mechanism_gated_microzone_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["dn31_mechanism_gate_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    copied = copy_reference_outputs(output_dir)
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "copied_reference_outputs": copied,
            "source_branches": summary["source_branches"],
            "claim_boundary": summary["claim_boundary"],
            "figure_dir_default": str(DEFAULT_FIGURE_DIR),
        },
    )
    return {
        "output_dir": str(output_dir),
        "outputs": {**outputs, **copied},
        "gate_summary": summary,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed))
    print(
        json.dumps(
            {
                "output_dir": payload["output_dir"],
                "gate_summary": payload["gate_summary"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
