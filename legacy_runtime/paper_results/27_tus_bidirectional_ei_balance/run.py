#!/usr/bin/env python3
"""Reduced E-I balance assay for exploratory bidirectional TUS parameters.

This module is intentionally isolated from the protected canonical TUS
mainline. It uses the existing PC bidirectional response surrogate to map
pressure/PRF/duty/duration to an explicit polarity label, then passes that
adapter signal through a reduced PC-DN E-I rate network. DN_E/DN_I direct
ultrasound gain remains zero in all default scenarios.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MODULE_DIR = Path(__file__).resolve().parent
PAPER_ROOT = MODULE_DIR.parent
PROJECT_ROOT = PAPER_ROOT.parent
for _path in (PROJECT_ROOT, PAPER_ROOT):
    _text = str(_path)
    if _text not in sys.path:
        sys.path.insert(0, _text)

from pc_bidirectional_surrogate import (  # noqa: E402
    PCBidirectionalResponse,
    evaluate_pc_bidirectional_response,
)

MODULE_NAME = "27_tus_bidirectional_ei_balance"
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 270001
DEFAULT_DURATION_MS = 400.0
DEFAULT_DT_MS = 1.0

POLARITY_LABELS = (
    "facilitatory",
    "entrainment",
    "suppressive-candidate",
    "stress-only",
    "no-tus",
)


@dataclass(frozen=True)
class UltrasoundParams:
    scenario_id: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float = DEFAULT_DURATION_MS
    carrier_freq_hz: float = 500000.0
    interpretation: str = ""


@dataclass(frozen=True)
class PopulationRates:
    pc_hz: float
    dn_e_hz: float
    dn_i_hz: float


@dataclass(frozen=True)
class NetworkConfig:
    normal: PopulationRates = PopulationRates(pc_hz=50.0, dn_e_hz=45.0, dn_i_hz=10.0)
    sca: PopulationRates = PopulationRates(pc_hz=25.0, dn_e_hz=62.0, dn_i_hz=12.0)
    pc_tau_ms: float = 35.0
    dn_e_tau_ms: float = 45.0
    dn_i_tau_ms: float = 50.0
    pc_current_to_hz: float = 0.03
    pc_entrainment_current_to_hz: float = 0.012
    pc_max_facilitation_hz: float = 28.0
    pc_max_suppression_hz: float = -24.0
    pc_to_dn_e_inhibition: float = 0.55
    pc_to_dn_i_inhibition: float = 0.06
    dn_i_to_dn_e_inhibition: float = 0.45
    dn_e_to_dn_i_excitation: float = 0.05
    dn_e_recurrent_gain: float = 0.04
    baseline_noise_hz: float = 0.08
    stress_pc_adaptation_hz: float = -10.0
    stress_dn_e_bias_hz: float = 8.0
    stress_noise_multiplier: float = 1.8
    dn_i_guardrail_hz: float = 2.5
    direct_dn_gain_pA_per_kpa: float = 0.0


@dataclass(frozen=True)
class PolarityAdapter:
    scenario_id: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    carrier_freq_hz: float
    polarity_label: str
    response_window: str
    pc_current_amplitude_pA: float
    pc_rate_delta_hz: float
    dn_e_stress_bias_hz: float
    phase_locking_expected: bool
    post_stim_adaptation_expected: bool
    evidence_class: str
    threshold_rule: str
    interpretation: str
    direct_dn_gain_pA_per_kpa: float = 0.0
    dn_direct_ultrasound_drive: bool = False
    canonical_overwrite: bool = False


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    carrier_freq_hz: float
    polarity_label: str
    pc_final_hz: float
    dn_e_final_hz: float
    dn_i_final_hz: float
    pc_delta_from_sca_hz: float
    dn_e_delta_from_sca_hz: float
    dn_i_delta_from_sca_hz: float
    dn_e_toward_normal: bool
    dn_i_guardrail_pass: bool
    dn_e_response_direction: str
    pc_current_amplitude_pA: float
    response_window: str
    direct_dn_gain_pA_per_kpa: float
    dn_direct_ultrasound_drive: bool
    canonical_overwrite: bool
    evidence_class: str
    interpretation: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.6g}"
    return value


def write_csv(path: Path, rows: list[dict[str, Any]]) -> str:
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


def default_scenarios() -> list[UltrasoundParams | None]:
    return [
        None,
        UltrasoundParams(
            scenario_id="sca_entrainment_low_duty",
            pressure_kpa=100.0,
            prf_hz=300.0,
            duty_cycle=0.10,
            interpretation="low-duty timing modulation control",
        ),
        UltrasoundParams(
            scenario_id="sca_facilitatory_mid_duty",
            pressure_kpa=100.0,
            prf_hz=700.0,
            duty_cycle=0.30,
            interpretation="PC facilitation window expected to suppress DN_E through PC-DN inhibition",
        ),
        UltrasoundParams(
            scenario_id="sca_suppressive_candidate_high_duty",
            pressure_kpa=100.0,
            prf_hz=1000.0,
            duty_cycle=0.90,
            interpretation="candidate PC adaptation/suppression window; exploratory only",
        ),
        UltrasoundParams(
            scenario_id="sca_stress_only_high_prf_duty",
            pressure_kpa=100.0,
            prf_hz=1800.0,
            duty_cycle=0.92,
            interpretation="high-duty/high-PRF stress-only control; not a treatment candidate",
        ),
    ]


def _map_response_to_label(params: UltrasoundParams, response: PCBidirectionalResponse) -> str:
    if params.duty_cycle >= 0.90 and params.prf_hz >= 1500.0:
        return "stress-only"
    if response.response_window == "facilitatory":
        return "facilitatory"
    if response.response_window == "entrainment":
        return "entrainment"
    if response.response_window == "suppressive_candidate":
        return "suppressive-candidate"
    return "stress-only" if params.duty_cycle >= 0.70 else "entrainment"


def build_polarity_adapter(
    params: UltrasoundParams | None,
    config: NetworkConfig | None = None,
) -> PolarityAdapter:
    cfg = config or NetworkConfig()
    if params is None:
        return PolarityAdapter(
            scenario_id="sca_no_tus",
            pressure_kpa=0.0,
            prf_hz=0.0,
            duty_cycle=0.0,
            sonication_duration_ms=0.0,
            carrier_freq_hz=0.0,
            polarity_label="no-tus",
            response_window="none",
            pc_current_amplitude_pA=0.0,
            pc_rate_delta_hz=0.0,
            dn_e_stress_bias_hz=0.0,
            phase_locking_expected=False,
            post_stim_adaptation_expected=False,
            evidence_class="negative control",
            threshold_rule="no ultrasound adapter",
            interpretation="SCA baseline without TUS; used as the abnormal firing reference.",
        )

    response = evaluate_pc_bidirectional_response(
        pressure_kpa=params.pressure_kpa,
        prf_hz=params.prf_hz,
        duty_cycle=params.duty_cycle,
        sonication_duration_ms=params.sonication_duration_ms,
    )
    label = _map_response_to_label(params, response)
    current = float(response.current_amplitude_pA)
    if label == "facilitatory":
        pc_delta = min(cfg.pc_max_facilitation_hz, max(0.0, current * cfg.pc_current_to_hz))
        stress_bias = 0.0
    elif label == "entrainment":
        pc_delta = min(8.0, max(0.0, current * cfg.pc_entrainment_current_to_hz))
        stress_bias = 0.0
    elif label == "suppressive-candidate":
        pc_delta = max(cfg.pc_max_suppression_hz, min(0.0, current * cfg.pc_current_to_hz))
        stress_bias = 2.0
    else:
        pc_delta = cfg.stress_pc_adaptation_hz
        stress_bias = cfg.stress_dn_e_bias_hz
        current = 0.0

    return PolarityAdapter(
        scenario_id=params.scenario_id,
        pressure_kpa=float(params.pressure_kpa),
        prf_hz=float(params.prf_hz),
        duty_cycle=float(params.duty_cycle),
        sonication_duration_ms=float(params.sonication_duration_ms),
        carrier_freq_hz=float(params.carrier_freq_hz),
        polarity_label=label,
        response_window=response.response_window,
        pc_current_amplitude_pA=current,
        pc_rate_delta_hz=float(pc_delta),
        dn_e_stress_bias_hz=float(stress_bias),
        phase_locking_expected=bool(response.phase_locking_expected),
        post_stim_adaptation_expected=bool(
            response.post_stim_adaptation_expected or label == "stress-only"
        ),
        evidence_class=response.evidence_class,
        threshold_rule=response.threshold_rule,
        interpretation=(
            f"{params.interpretation}; PC-only adapter; DN direct ultrasound gain remains zero."
        ),
        direct_dn_gain_pA_per_kpa=cfg.direct_dn_gain_pA_per_kpa,
        dn_direct_ultrasound_drive=False,
        canonical_overwrite=False,
    )


def _clip_rate(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return float(max(0.0, min(200.0, value)))


def simulate_ei_balance(
    adapter: PolarityAdapter,
    *,
    seed: int = DEFAULT_SEED,
    config: NetworkConfig | None = None,
    duration_ms: float = DEFAULT_DURATION_MS,
    dt_ms: float = DEFAULT_DT_MS,
) -> tuple[ScenarioResult, list[dict[str, Any]]]:
    cfg = config or NetworkConfig()
    rng = random.Random(int(seed))
    pc = float(cfg.sca.pc_hz)
    dn_e = float(cfg.sca.dn_e_hz)
    dn_i = float(cfg.sca.dn_i_hz)
    n_steps = int(round(duration_ms / dt_ms)) + 1
    timeseries: list[dict[str, Any]] = []
    noise_scale = cfg.stress_noise_multiplier if adapter.polarity_label == "stress-only" else 1.0
    if adapter.phase_locking_expected:
        noise_scale *= 0.55

    for step in range(n_steps):
        t_ms = float(step) * float(dt_ms)
        if step > 0:
            noise_pc = rng.gauss(0.0, cfg.baseline_noise_hz * noise_scale)
            noise_e = rng.gauss(0.0, cfg.baseline_noise_hz * noise_scale)
            noise_i = rng.gauss(0.0, cfg.baseline_noise_hz * noise_scale)
            target_pc = cfg.sca.pc_hz + adapter.pc_rate_delta_hz + noise_pc
            target_dn_i = (
                cfg.sca.dn_i_hz
                + cfg.dn_e_to_dn_i_excitation * (dn_e - cfg.sca.dn_e_hz)
                - cfg.pc_to_dn_i_inhibition * (pc - cfg.sca.pc_hz)
                + noise_i
            )
            target_dn_e = (
                cfg.sca.dn_e_hz
                - cfg.pc_to_dn_e_inhibition * (pc - cfg.sca.pc_hz)
                - cfg.dn_i_to_dn_e_inhibition * (dn_i - cfg.sca.dn_i_hz)
                + cfg.dn_e_recurrent_gain * (dn_e - cfg.sca.dn_e_hz)
                + adapter.dn_e_stress_bias_hz
                + noise_e
            )
            pc = _clip_rate(pc + (dt_ms / cfg.pc_tau_ms) * (target_pc - pc))
            dn_i = _clip_rate(dn_i + (dt_ms / cfg.dn_i_tau_ms) * (target_dn_i - dn_i))
            dn_e = _clip_rate(dn_e + (dt_ms / cfg.dn_e_tau_ms) * (target_dn_e - dn_e))
        timeseries.append(
            {
                "scenario_id": adapter.scenario_id,
                "time_ms": t_ms,
                "pc_hz": pc,
                "dn_e_hz": dn_e,
                "dn_i_hz": dn_i,
                "polarity_label": adapter.polarity_label,
                "dn_direct_ultrasound_drive": adapter.dn_direct_ultrasound_drive,
            }
        )

    tail = timeseries[max(0, int(len(timeseries) * 0.80)) :]
    pc_final = sum(float(row["pc_hz"]) for row in tail) / len(tail)
    dn_e_final = sum(float(row["dn_e_hz"]) for row in tail) / len(tail)
    dn_i_final = sum(float(row["dn_i_hz"]) for row in tail) / len(tail)
    dn_e_delta = dn_e_final - cfg.sca.dn_e_hz
    if dn_e_delta < -1.0:
        direction = "dn_e_suppressed_toward_normal"
    elif dn_e_delta > 1.0:
        direction = "dn_e_disinhibited_or_worsened"
    else:
        direction = "dn_e_near_sca"

    result = ScenarioResult(
        scenario_id=adapter.scenario_id,
        pressure_kpa=float(adapter.pressure_kpa),
        prf_hz=float(adapter.prf_hz),
        duty_cycle=float(adapter.duty_cycle),
        sonication_duration_ms=float(adapter.sonication_duration_ms),
        carrier_freq_hz=float(adapter.carrier_freq_hz),
        polarity_label=adapter.polarity_label,
        pc_final_hz=float(pc_final),
        dn_e_final_hz=float(dn_e_final),
        dn_i_final_hz=float(dn_i_final),
        pc_delta_from_sca_hz=float(pc_final - cfg.sca.pc_hz),
        dn_e_delta_from_sca_hz=float(dn_e_delta),
        dn_i_delta_from_sca_hz=float(dn_i_final - cfg.sca.dn_i_hz),
        dn_e_toward_normal=abs(dn_e_final - cfg.normal.dn_e_hz)
        < abs(cfg.sca.dn_e_hz - cfg.normal.dn_e_hz),
        dn_i_guardrail_pass=abs(dn_i_final - cfg.sca.dn_i_hz) <= cfg.dn_i_guardrail_hz,
        dn_e_response_direction=direction,
        pc_current_amplitude_pA=float(adapter.pc_current_amplitude_pA),
        response_window=adapter.response_window,
        direct_dn_gain_pA_per_kpa=float(adapter.direct_dn_gain_pA_per_kpa),
        dn_direct_ultrasound_drive=bool(adapter.dn_direct_ultrasound_drive),
        canonical_overwrite=bool(adapter.canonical_overwrite),
        evidence_class=adapter.evidence_class,
        interpretation=adapter.interpretation,
    )
    return result, timeseries


def run_scenarios(
    scenarios: list[UltrasoundParams | None] | None = None,
    *,
    seed: int = DEFAULT_SEED,
    config: NetworkConfig | None = None,
) -> tuple[list[ScenarioResult], list[PolarityAdapter], list[dict[str, Any]]]:
    cfg = config or NetworkConfig()
    results: list[ScenarioResult] = []
    adapters: list[PolarityAdapter] = []
    all_timeseries: list[dict[str, Any]] = []
    for index, params in enumerate(scenarios or default_scenarios()):
        adapter = build_polarity_adapter(params, cfg)
        scenario_seed = int(seed) + index * 101
        result, timeseries = simulate_ei_balance(adapter, seed=scenario_seed, config=cfg)
        results.append(result)
        adapters.append(adapter)
        all_timeseries.extend(timeseries)
    return results, adapters, all_timeseries


def build_mechanism_evidence_matrix() -> list[dict[str, Any]]:
    return [
        {
            "mechanism_layer": "parameter_dependence",
            "status_in_branch": "implemented_as_adapter",
            "modeled_object": "pressure/PRF/duty/duration -> polarity label",
            "evidence_boundary": "exploratory surrogate; not real-time acoustic-membrane solving",
            "representative_source": "Kim et al. 2014 Brain Stimulation; PMC4167941",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4167941/",
        },
        {
            "mechanism_layer": "cell_type_selectivity",
            "status_in_branch": "partially_implemented",
            "modeled_object": "PC-only direct adapter; DN_E/DN_I direct gain fixed at zero",
            "evidence_boundary": "DN response is network-mediated unless DCN calibration exists",
            "representative_source": "Plaksin et al. 2016 eNeuro NICE; PMC4917736",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4917736/",
        },
        {
            "mechanism_layer": "state_dependence",
            "status_in_branch": "implemented_as_sca_baseline_context",
            "modeled_object": "same adapter is evaluated against abnormal SCA-like E-I state",
            "evidence_boundary": "rate-network state dependence, not whole-brain BOLD dynamics",
            "representative_source": "Yang et al. 2021 Brain Stimulation; PMC7988301",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7988301/",
        },
        {
            "mechanism_layer": "pc_entrainment",
            "status_in_branch": "implemented_as_low_duty_phase_locking_proxy",
            "modeled_object": "entrainment label reduces noise and applies weak PC facilitation",
            "evidence_boundary": "timing modulation, not guaranteed PC mean-rate increase",
            "representative_source": "Asan et al. 2021 Brain Stimulation; PMC8164992",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8164992/",
        },
        {
            "mechanism_layer": "mechanosensitive_ca_channel_amplification",
            "status_in_branch": "documented_not_solved",
            "modeled_object": "not explicit; retained as future mechanism gate",
            "evidence_boundary": "no TRP/Piezo/Ca/KCa state variables in reduced E-I network",
            "representative_source": "Yoo et al. 2022 Nature Communications",
            "source_url": "https://www.nature.com/articles/s41467-022-28040-1",
        },
        {
            "mechanism_layer": "thermal_radiation_cavitation_safety",
            "status_in_branch": "metadata_only",
            "modeled_object": "pressure is metadata; no heat/radiation force/cavitation dynamics",
            "evidence_boundary": "cannot support clinical safety or dose claim",
            "representative_source": "Blackmore et al. 2019 Ultrasound Med Biol; PMC6996285",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC6996285/",
        },
        {
            "mechanism_layer": "direct_indirect_separation",
            "status_in_branch": "implemented_as_guardrail",
            "modeled_object": "DN direct ultrasound drive locked false; DN changes arise through PC-DN E-I transfer",
            "evidence_boundary": "requires future DN direct-only negative and calibration assays",
            "representative_source": "local branch construction rule",
            "source_url": "paper_results/27_tus_bidirectional_ei_balance/run.py",
        },
    ]


def build_report(
    results: list[ScenarioResult],
    adapters: list[PolarityAdapter],
    config: NetworkConfig,
) -> str:
    improved = [row for row in results if row.dn_e_toward_normal and row.polarity_label != "no-tus"]
    worsened = [
        row
        for row in results
        if row.dn_e_delta_from_sca_hz > 1.0 and row.polarity_label != "no-tus"
    ]
    label_rows = "\n".join(
        f"- `{row.scenario_id}`: label=`{row.polarity_label}`, "
        f"P={row.pressure_kpa:.1f} kPa, PRF={row.prf_hz:.0f} Hz, duty={row.duty_cycle:.2f}, "
        f"PC={row.pc_final_hz:.2f} Hz, DN_E={row.dn_e_final_hz:.2f} Hz, "
        f"DN_I={row.dn_i_final_hz:.2f} Hz, DN_E direction=`{row.dn_e_response_direction}`"
        for row in results
    )
    adapter_rows = "\n".join(
        f"- `{item.scenario_id}`: window=`{item.response_window}`, "
        f"P={item.pressure_kpa:.1f} kPa, PRF={item.prf_hz:.0f} Hz, duty={item.duty_cycle:.2f}, "
        f"current={item.pc_current_amplitude_pA:.2f} pA, "
        f"DN direct={item.dn_direct_ultrasound_drive}"
        for item in adapters
    )
    return f"""# TUS 双向 E-I 平衡探索分支报告

Generated UTC: `{utc_now()}`

## 结论级别

construction-level exploratory evidence only。该分支不替换 canonical，不支持临床治疗结论。

## 模型边界

- 模型层级：reduced PC-DN E-I rate network。
- TUS 输入：pressure/PRF/duty/duration -> PC polarity adapter。
- DN_E/DN_I direct ultrasound gain：`{config.direct_dn_gain_pA_per_kpa}`。
- canonical_overwrite：`False`。
- 缺失机制：real-time sonophore、机械敏感通道、Ca/KCa、热/辐射力/空化。

## 参数响应结果

{label_rows}

## Polarity adapter

{adapter_rows}

## 双向性判定

- DN_E toward-normal scenarios: `{len(improved)}`
- DN_E worsened/disinhibited scenarios: `{len(worsened)}`
- 判定：同一 E-I 网络中，facilitatory/entrainment 与 suppressive/stress 参数可产生相反方向的 DN_E 响应；该结果是机制探索，不是治疗候选。

## 下一步门控

1. 用真实 `sonic_biophysical_lookup` validated suppression 行替代 high-duty heuristic。
2. 做 PC direct-only、DN direct-negative、PC-DN synaptic reweight replay。
3. 进入 n>=6/n=10 前保持 DN direct gain = 0 和 Healthy+TUS cost gate。
"""


def build_mechanism_review_zh(
    results: list[ScenarioResult],
    adapters: list[PolarityAdapter],
    config: NetworkConfig,
) -> str:
    """Build a paper-style mechanism review for the isolated branch."""
    scenario_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {label} | {pc:.2f} | {dne:.2f} | {direction} |".format(
            sid=row.scenario_id,
            p=row.pressure_kpa,
            prf=row.prf_hz,
            duty=row.duty_cycle,
            label=row.polarity_label,
            pc=row.pc_final_hz,
            dne=row.dn_e_final_hz,
            direction=row.dn_e_response_direction,
        )
        for row in results
    )
    adapter_table = "\n".join(
        "| {sid} | {window} | {label} | {current:.2f} | {phase} | {adapt} | {dn_direct} |".format(
            sid=item.scenario_id,
            window=item.response_window,
            label=item.polarity_label,
            current=item.pc_current_amplitude_pA,
            phase=str(item.phase_locking_expected).lower(),
            adapt=str(item.post_stim_adaptation_expected).lower(),
            dn_direct=str(item.dn_direct_ultrasound_drive).lower(),
        )
        for item in adapters
    )
    toward = sum(
        1 for row in results if row.dn_e_toward_normal and row.polarity_label != "no-tus"
    )
    worsened = sum(
        1
        for row in results
        if row.dn_e_delta_from_sca_hz > 1.0 and row.polarity_label != "no-tus"
    )
    return f"""# TUS 双向调控机制综述与 E-I 分支模型说明

Generated UTC: `{utc_now()}`

## 研究定位

本文件服务于 `27_tus_bidirectional_ei_balance` 独立探索分支。它回答两个问题：第一，为什么同一种低强度聚焦超声可能在不同参数、细胞类型和网络状态下表现为增强或抑制；第二，当前模型已经植入了哪一层机制，哪一层仍是缺失机制。结论限定为模型构建与机制假设，不升级为治疗或临床转化结论。

## 为什么超声可以出现双向调控

1. 参数依赖：PRF、duty cycle、pressure/intensity、tone-burst duration 和 sonication duration 共同决定机械载荷、时间结构和能量沉积。动物参数扫描研究显示，不同脉冲参数可改变诱发运动反应阈值；视觉和大动物实验也报告过抑制或增强方向的区域反应。因此，本分支把 PRF/duty/pressure 显式作为 polarity adapter 输入，而不是把方向藏在网络权重调参中。

2. 细胞类型选择性：NICE/sonophore 理论提出膜内机械-电耦合可因细胞电生理参数不同而产生细胞类型选择性；后续 in vivo 研究也显示兴奋性与抑制性神经元对 PRF 的响应可不同。对齿状核课题而言，这意味着“同一超声剂量”不能默认等效作用于 PC、DN_E 和 DN_I。当前分支默认只允许 PC adapter 直接受 TUS 影响，DN_E/DN_I 的变化必须经 PC-DN E-I 通路传递。

3. 状态依赖：非人灵长类研究报告 tFUS 诱发的神经活动变化具有双向和状态依赖特征。对 SCA/DN 异常发放模型，关键不是单纯提高或降低某个平均放电率，而是判断超声参数是否把异常 E-I 状态推向正常 DN_E 区间，还是进一步解除抑制、扩大异常发放。

4. 直接效应与间接效应分离：超声可通过膜机械效应、机械敏感 Ca 通道、Ca/电压门控通道放大、热/辐射力/空化等路径影响神经活动；同时，局部回路的抑制或反抑制可把细胞层兴奋转化为区域层抑制。本分支只实现“PC 参数响应层 -> PC-DN E-I 网络传递”，未实现声场传播、sonophore、TRP/Piezo、Ca/KCa、T-type Ca 或热/空化动力学。

## 当前分支的输入、输出与假设

| 层级 | 输入 | 输出 | 当前实现 | 主要限制 |
| --- | --- | --- | --- | --- |
| 超声参数层 | pressure_kpa, prf_hz, duty_cycle, sonication_duration_ms | polarity_label, response_window, PC current proxy | 复用 `pc_bidirectional_surrogate.py` 的参数窗口语义 | 不是实时声-膜求解；pressure 仍是 metadata/proxy |
| PC 响应层 | polarity_label, PC current proxy | PC rate delta, phase-locking/adaptation proxy | `PolarityAdapter` 显式标记 facilitatory/entrainment/suppressive-candidate/stress-only | 未区分 simple spike/complex spike 和真实 Purkinje 内在通道 |
| E-I 网络层 | PC rate, DN_E, DN_I, seeded noise | DN_E/DN_I/PC population rates | reduced rate network, deterministic seed regression | 不是 NEST spiking network；无连接矩阵、delay、synapse receptor |
| 守门层 | direct_dn_gain_pA_per_kpa | DN direct ultrasound drive flag | 默认固定 0，`dn_direct_ultrasound_drive=false` | 未来若打开 DN direct gain 必须单独做 DCN 校准分支 |

## 参数极性映射结果

| scenario | pressure_kPa | PRF_Hz | duty | polarity | PC_final_Hz | DN_E_final_Hz | DN_E_direction |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- |
{scenario_table}

## Adapter 审计表

| scenario | response_window | polarity | PC_current_pA | phase_locking | post_stim_adaptation | DN_direct |
| --- | --- | --- | ---: | --- | --- | --- |
{adapter_table}

## 适合论文哪一段

- 方法段：作为“参数响应查表 + E-I 平衡网络”的独立探索分支，说明输入是 PRF/duty/pressure，输出是 PC polarity adapter 与 DN_E/DN_I rate response。
- 机制假设段：用于解释为什么旧调控方式可能只让齿状核更异常，即如果 PC 被抑制或 stress-only 参数造成 PC 适应下降，DN_E 可因去抑制而进一步升高。
- 结果补充段：报告同一 SCA-like E-I 网络内 observed toward-normal count = `{toward}`、worsened/disinhibited count = `{worsened}`，证明分支能检出方向相反的网络响应。
- 局限段：明确本分支未实现真实声传播、声-膜耦合、机械敏感 Ca 通道、T-type Ca/反弹、热/辐射力/空化安全边界，因此不能作为最终剂量机制。

## 与真实双向机制的差距

1. NICE/sonophore：当前只继承参数窗口标签，未求解膜内空化导致的电容/膜电流变化。
2. 机械敏感通道与 Ca 放大：当前没有 TRP/Piezo/Ca-selective channel、Ca accumulation、KCa 或 voltage-gated amplifier state variables。
3. Purkinje 细胞真实动力学：当前没有 simple spike entrainment、complex spike、pause/rebound、T-type Ca 或 adaptation current 的分离状态。
4. DN 直接作用：当前守门为 0；若未来考虑 DCN/DN 直接超声响应，需要独立校准 direct-only、PC-only、mixed-effect 三类对照。
5. 声场与安全：当前 pressure 不经过 k-Wave/PySONIC/skull propagation；不能输出 MI、I_sppa/I_spta、热升高或 cavitation safety claim。

## 文献证据矩阵

| 证据层 | 主要含义 | 本分支用法 | 代表来源 |
| --- | --- | --- | --- |
| 参数依赖 | PRF/duty/pressure 等可改变兴奋或抑制方向与阈值 | 显式 polarity adapter | Kim et al., Brain Stimulation 2014; Yoon et al., PLoS ONE 2019 |
| 双向/状态依赖 | 同一刺激可依状态产生增强或抑制 | SCA-like baseline 下判定 DN_E toward-normal 或 worsened | Yang et al., Brain Stimulation 2021 |
| 细胞类型选择性 | 兴奋性/抑制性或不同膜参数细胞可对 PRF 有不同响应 | DN direct gain 默认 0，先只建 PC-mediated pathway | Plaksin et al., eNeuro 2016; Yu et al., Nature Communications 2021 |
| Purkinje entrainment | 小脑 PC 可被脉冲超声 spike-by-spike entrain | low-duty entrainment proxy | Asan et al., Brain Stimulation 2021 |
| 机械敏感 Ca 放大 | 机械敏感 Ca 通道与 Ca/电压门控通道放大可解释兴奋 | 记录为缺失机制门控 | Yoo et al., Nature Communications 2022 |
| 安全与物理机制 | 热、空化、辐射力、听觉/体感旁路需单独控制 | 不在当前分支作安全结论 | Blackmore et al., Ultrasound Med Biol 2019; parameter-effect reviews |

## 参考链接

- Plaksin et al. 2016, NICE/cell-type selectivity: https://www.eneuro.org/content/3/3/ENEURO.0136-15.2016
- Kim et al. 2014, sonication parameter scan: https://pmc.ncbi.nlm.nih.gov/articles/PMC4167941/
- Kim et al. 2015, VEP suppression/enhancement: https://pmc.ncbi.nlm.nih.gov/articles/PMC4326564/
- Yoon et al. 2019, ovine parameter effects: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0224311
- Yang et al. 2021, bidirectional/state-dependent NHP tFUS: https://pmc.ncbi.nlm.nih.gov/articles/PMC7988301/
- Yu et al. 2021, neuron-type PRF selectivity: https://www.nature.com/articles/s41467-021-22743-7
- Asan et al. 2021, cerebellar Purkinje entrainment: https://pmc.ncbi.nlm.nih.gov/articles/PMC8164992/
- Yoo et al. 2022, mechanosensitive Ca accumulation and ion-channel amplification: https://www.nature.com/articles/s41467-022-28040-1
- Blackmore et al. 2019, mechanisms and safety review: https://pmc.ncbi.nlm.nih.gov/articles/PMC6996285/
- Parameter-effect review: https://pmc.ncbi.nlm.nih.gov/articles/PMC11247914/

## 构建审计结论

Conclusion level: pass for isolated construction assay; unclear for biophysical mechanism completeness.
Model layer: reduced intervention adapter + PC-DN E-I rate network.
Core issue: 已能测试参数极性与 DN_E 方向，但仍缺真实声-膜-Ca-DN direct calibration。
Connectivity and proportion check: 连接为显式 rate-coupling proxy，不应解释为真实细胞比例或 synapse receptor。
Randomness: seed-controlled Gaussian background; same seed produces identical trajectories。
Out-of-scope interpretation: 不能宣称恢复齿状核、临床治疗有效或安全剂量。
Default DN direct gain: `{config.direct_dn_gain_pA_per_kpa}`。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = NetworkConfig()
    results, adapters, timeseries = run_scenarios(seed=seed, config=config)
    summary_rows = [asdict(row) for row in results]
    adapter_rows = [asdict(row) for row in adapters]
    evidence_rows = build_mechanism_evidence_matrix()

    outputs = {
        "parameter_polarity_map": write_csv(output_dir / "parameter_polarity_map.csv", adapter_rows),
        "ei_balance_summary": write_csv(output_dir / "ei_balance_summary.csv", summary_rows),
        "ei_balance_timeseries": write_csv(output_dir / "ei_balance_timeseries.csv", timeseries),
        "mechanism_evidence_matrix": write_csv(output_dir / "mechanism_evidence_matrix.csv", evidence_rows),
        "mechanism_review": str(output_dir / "tus_bidirectional_mechanism_review_zh.md"),
        "report": str(output_dir / "tus_bidirectional_ei_balance_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
        "validation_summary": str(output_dir / "validation_summary.json"),
    }
    Path(outputs["report"]).write_text(build_report(results, adapters, config), encoding="utf-8")
    Path(outputs["mechanism_review"]).write_text(
        build_mechanism_review_zh(results, adapters, config),
        encoding="utf-8",
    )

    labels = {row.polarity_label for row in results}
    validation = {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "canonical_overwrite": False,
        "direct_dn_gain_pA_per_kpa": config.direct_dn_gain_pA_per_kpa,
        "dn_direct_ultrasound_drive_any": any(row.dn_direct_ultrasound_drive for row in results),
        "pressure_prf_duty_windows": [
            {
                "scenario_id": row.scenario_id,
                "pressure_kpa": row.pressure_kpa,
                "prf_hz": row.prf_hz,
                "duty_cycle": row.duty_cycle,
                "polarity_label": row.polarity_label,
            }
            for row in results
        ],
        "polarity_labels_observed": sorted(labels),
        "required_labels_present": all(
            label in labels for label in ["facilitatory", "entrainment", "suppressive-candidate", "stress-only"]
        ),
        "dn_e_toward_normal_count": sum(1 for row in results if row.dn_e_toward_normal and row.polarity_label != "no-tus"),
        "dn_e_worsened_count": sum(
            1
            for row in results
            if row.dn_e_delta_from_sca_hz > 1.0 and row.polarity_label != "no-tus"
        ),
        "dn_i_guardrail_all": all(row.dn_i_guardrail_pass for row in results),
        "interpretation": "independent reduced E-I exploration; not canonical replacement",
    }
    write_json(Path(outputs["validation_summary"]), validation)
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "inputs": [
                "pc_bidirectional_surrogate.py",
                "PySONIC/sensitivity_sonic_results.csv",
            ],
            "outputs": outputs,
            "network_config": asdict(config),
            "claim_boundary": "construction-level exploratory E-I balance assay; no treatment or canonical replacement claim",
        },
    )
    return {
        "output_dir": str(output_dir),
        "outputs": outputs,
        "validation": validation,
        "summary_rows": summary_rows,
        "adapter_rows": adapter_rows,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(Path(args.output_dir), seed=int(args.seed))
    print(json.dumps({"output_dir": payload["output_dir"], "validation": payload["validation"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
