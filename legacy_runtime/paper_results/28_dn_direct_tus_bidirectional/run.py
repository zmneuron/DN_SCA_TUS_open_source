#!/usr/bin/env python3
"""Exploratory DN-direct TUS bidirectional modulation assay.

This branch is intentionally isolated from the protected PC/canonical TUS
mainline. It implements a reduced construction-level model:

    PRF x duty x pressure
        -> DN_E/DN_I response adapter
        -> local DN_E/DN_I E-I rate network
        -> toward-normal / worsening / rejection gates

The adapter is a hypothesis layer, not a calibrated acoustic-membrane solver.
Pressure is retained as metadata/proxy. PC direct TUS gain is locked at zero.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MODULE_NAME = "28_dn_direct_tus_bidirectional"
MODULE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 280001
DEFAULT_SONICATION_DURATION_MS = 500.0
DEFAULT_TOTAL_DURATION_MS = DEFAULT_SONICATION_DURATION_MS
DEFAULT_DT_MS = 2.0

PRESSURE_GRID_KPA = (50.0, 100.0, 150.0)
PRF_GRID_HZ = (300.0, 700.0, 1000.0, 1800.0)
DUTY_GRID = (0.10, 0.30, 0.50, 0.90)

DN_DIRECT_CONDITIONS = (
    "DN_E-only direct",
    "DN_I-only direct",
    "DN_E/DN_I mixed",
)
CONTROL_CONDITIONS = (
    "PC-only comparator",
    "sham/off-target",
)

POLARITY_LABELS = (
    "DN_E-suppressive",
    "DN_I-facilitatory",
    "mixed-beneficial",
    "mixed-worsening",
    "stress-only",
    "no-tus",
)


@dataclass(frozen=True)
class UltrasoundParams:
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float = DEFAULT_SONICATION_DURATION_MS
    seed: int = DEFAULT_SEED
    condition: str = "DN_E/DN_I mixed"
    scenario_id: str = ""


@dataclass(frozen=True)
class PopulationState:
    dn_e_hz: float
    dn_i_hz: float


@dataclass(frozen=True)
class DNNetworkConfig:
    normal: PopulationState = PopulationState(dn_e_hz=45.0, dn_i_hz=14.0)
    sca: PopulationState = PopulationState(dn_e_hz=62.0, dn_i_hz=10.0)
    dn_e_tau_ms: float = 45.0
    dn_i_tau_ms: float = 55.0
    dn_e_current_to_hz: float = 0.15
    dn_i_current_to_hz: float = 0.18
    dn_i_to_dn_e_inhibition: float = 0.85
    dn_e_to_dn_i_excitation: float = 0.06
    dn_e_recurrent_gain: float = 0.02
    sca_hyperactivity_bias_hz: float = 0.0
    baseline_noise_hz: float = 0.035
    stress_noise_multiplier: float = 2.0
    dn_i_guardrail_hz: float = 8.0
    sca_burstiness_proxy: float = 0.45
    sca_rebound_proxy: float = 0.10
    dn_e_lower_guardrail_hz: float = 39.0
    min_meaningful_dn_e_suppression_hz: float = 2.0
    pc_direct_tus_gain: float = 0.0
    pc_background_hz: float = 25.0


@dataclass(frozen=True)
class DNResponseAdapter:
    scenario_id: str
    condition: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    seed: int
    polarity_label: str
    dn_e_current_proxy_pA: float
    dn_i_current_proxy_pA: float
    adaptation_proxy: float
    rebound_risk: float
    pressure_metadata_only: bool
    adapter_is_calibrated_biophysics: bool
    dn_direct_gain_enabled: bool
    pc_direct_tus_gain: float
    pc_direct_tus_gain_locked_zero: bool
    mechanism_hypothesis: str


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    condition: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    seed: int
    polarity_label: str
    dn_e_current_proxy_pA: float
    dn_i_current_proxy_pA: float
    adaptation_proxy: float
    rebound_risk: float
    dn_e_final_hz: float
    dn_i_final_hz: float
    dn_e_delta_from_sca_hz: float
    dn_i_delta_from_sca_hz: float
    dn_e_burstiness_proxy: float
    rebound_proxy: float
    dn_e_dn_i_balance: float
    toward_normal_score: float
    worsening_score: float
    dn_e_closer_to_normal_than_sca: bool
    dn_e_meaningfully_suppressed: bool
    dn_e_oversuppression_guardrail_pass: bool
    burstiness_not_increased: bool
    rebound_not_increased: bool
    dn_i_guardrail_pass: bool
    pc_direct_tus_gain: float
    pc_direct_tus_gain_locked_zero: bool
    accepted_suppressive_window: bool
    rejected: bool
    rejection_reasons: str
    response_direction: str
    evidence_boundary: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clip(value: float, lower: float, upper: float) -> float:
    if not math.isfinite(value):
        return float(lower)
    return float(max(lower, min(upper, value)))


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


def _scenario_id(params: UltrasoundParams) -> str:
    if params.scenario_id:
        return params.scenario_id
    safe_condition = (
        params.condition.lower()
        .replace("/", "_")
        .replace(" ", "_")
        .replace("-", "_")
    )
    duty = f"{params.duty_cycle:.2f}".replace(".", "p")
    return f"{safe_condition}__p{params.pressure_kpa:.0f}__prf{params.prf_hz:.0f}__dc{duty}"


def _pressure_scale(pressure_kpa: float) -> float:
    return clip(float(pressure_kpa) / 100.0, 0.25, 1.80)


def _mid_window_strength(prf_hz: float, duty_cycle: float) -> float:
    prf_term = math.exp(-((float(prf_hz) - 700.0) / 420.0) ** 2)
    duty_term = math.exp(-((float(duty_cycle) - 0.30) / 0.18) ** 2)
    return clip(prf_term * duty_term, 0.0, 1.0)


def _low_window_strength(prf_hz: float, duty_cycle: float) -> float:
    prf_term = math.exp(-((float(prf_hz) - 300.0) / 430.0) ** 2)
    duty_term = math.exp(-((float(duty_cycle) - 0.10) / 0.11) ** 2)
    return clip(prf_term * duty_term, 0.0, 1.0)


def _stress_drive(pressure_kpa: float, prf_hz: float, duty_cycle: float) -> float:
    pressure_term = max(0.0, (_pressure_scale(pressure_kpa) - 0.8) * 0.45)
    duty_term = max(0.0, (float(duty_cycle) - 0.48) * 1.65)
    prf_term = max(0.0, (float(prf_hz) - 900.0) / 1100.0)
    return clip(duty_term + prf_term + pressure_term, 0.0, 2.0)


def build_dn_response_adapter(
    params: UltrasoundParams,
    *,
    config: DNNetworkConfig | None = None,
) -> DNResponseAdapter:
    """Map TUS metadata to DN_E/DN_I current proxies and explicit polarity."""
    cfg = config or DNNetworkConfig()
    scenario_id = _scenario_id(params)
    condition = params.condition
    pressure_scale = _pressure_scale(params.pressure_kpa)
    low_strength = _low_window_strength(params.prf_hz, params.duty_cycle)
    mid_strength = _mid_window_strength(params.prf_hz, params.duty_cycle)
    stress = _stress_drive(params.pressure_kpa, params.prf_hz, params.duty_cycle)
    adaptation = clip(0.05 + 0.58 * stress + 0.05 * pressure_scale, 0.0, 1.6)
    rebound = clip(0.03 + 0.70 * stress, 0.0, 1.6)
    dn_e_current = 0.0
    dn_i_current = 0.0
    label = "no-tus"
    hypothesis = "negative-control/no-direct-DN-current"

    if condition == "sham/off-target":
        adaptation = 0.0
        rebound = 0.0
    elif condition == "PC-only comparator":
        adaptation = 0.0
        rebound = 0.0
        hypothesis = "PC comparator retained only as off-target control; PC direct TUS gain remains zero"
    elif stress >= 0.95:
        label = "stress-only"
        dn_e_current = 12.0 * pressure_scale + 12.0 * stress
        dn_i_current = -20.0 * pressure_scale - 10.0 * stress
        hypothesis = "high-duty/high-PRF stress/adaptation proxy; rejected unless independent calibration refutes worsening"
    elif condition == "DN_E-only direct":
        if mid_strength >= 0.20:
            label = "DN_E-suppressive"
            dn_e_current = -65.0 * pressure_scale * mid_strength
            hypothesis = "direct DN_E suppressive-current proxy"
        elif low_strength >= 0.25:
            label = "DN_E-suppressive"
            dn_e_current = -22.0 * pressure_scale * low_strength
            hypothesis = "weak DN_E suppressive proxy at low duty"
        else:
            label = "mixed-worsening"
            dn_e_current = 15.0 * pressure_scale * (0.35 + stress)
            rebound = max(rebound, 0.22)
            hypothesis = "unsupported DN_E-only window with rebound/worsening risk"
    elif condition == "DN_I-only direct":
        if low_strength >= 0.25:
            label = "DN_I-facilitatory"
            dn_i_current = 40.0 * pressure_scale * low_strength
            hypothesis = "direct DN_I facilitation can indirectly suppress DN_E"
        elif mid_strength >= 0.20:
            label = "DN_I-facilitatory"
            dn_i_current = 58.0 * pressure_scale * mid_strength
            hypothesis = "mid-duty DN_I facilitation proxy"
        else:
            label = "mixed-worsening"
            dn_i_current = -18.0 * pressure_scale * (0.30 + stress)
            rebound = max(rebound, 0.25)
            hypothesis = "DN_I loss-of-guardrail risk"
    elif condition == "DN_E/DN_I mixed":
        if mid_strength >= 0.25 and stress < 0.45:
            label = "mixed-beneficial"
            dn_e_current = -72.0 * pressure_scale * mid_strength
            dn_i_current = 46.0 * pressure_scale * mid_strength
            rebound = 0.0
            adaptation = 0.0
            hypothesis = "DN_E direct suppression plus DN_I facilitation"
        elif low_strength >= 0.35 and stress < 0.35:
            label = "DN_I-facilitatory"
            dn_i_current = 26.0 * pressure_scale * low_strength
            dn_e_current = -10.0 * pressure_scale * low_strength
            rebound = 0.0
            adaptation = 0.0
            hypothesis = "low-duty weak DN_I-biased indirect DN_E suppression"
        else:
            label = "mixed-worsening"
            dn_e_current = 18.0 * pressure_scale * (0.30 + stress)
            dn_i_current = -14.0 * pressure_scale * (0.25 + stress)
            rebound = max(rebound, 0.24)
            hypothesis = "mixed DN_E excitation/DN_I mismatch risk"
    else:
        raise ValueError(f"Unsupported condition: {condition!r}")

    if label not in POLARITY_LABELS:
        raise AssertionError(f"Unexpected polarity label: {label!r}")

    return DNResponseAdapter(
        scenario_id=scenario_id,
        condition=condition,
        pressure_kpa=float(params.pressure_kpa),
        prf_hz=float(params.prf_hz),
        duty_cycle=float(params.duty_cycle),
        sonication_duration_ms=float(params.sonication_duration_ms),
        seed=int(params.seed),
        polarity_label=label,
        dn_e_current_proxy_pA=float(dn_e_current),
        dn_i_current_proxy_pA=float(dn_i_current),
        adaptation_proxy=float(adaptation),
        rebound_risk=float(rebound),
        pressure_metadata_only=True,
        adapter_is_calibrated_biophysics=False,
        dn_direct_gain_enabled=condition in DN_DIRECT_CONDITIONS and label != "no-tus",
        pc_direct_tus_gain=float(cfg.pc_direct_tus_gain),
        pc_direct_tus_gain_locked_zero=cfg.pc_direct_tus_gain == 0.0,
        mechanism_hypothesis=hypothesis,
    )


def _rate_distance(dn_e_hz: float, dn_i_hz: float, target: PopulationState) -> float:
    return math.sqrt((float(dn_e_hz) - target.dn_e_hz) ** 2 + 0.65 * (float(dn_i_hz) - target.dn_i_hz) ** 2)


def _trajectory_hash(rows: list[dict[str, Any]]) -> str:
    text = json.dumps(rows, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def simulate_dn_local_network(
    adapter: DNResponseAdapter,
    *,
    config: DNNetworkConfig | None = None,
    total_duration_ms: float = DEFAULT_TOTAL_DURATION_MS,
    dt_ms: float = DEFAULT_DT_MS,
) -> tuple[ScenarioResult, list[dict[str, Any]]]:
    """Run a deterministic seeded reduced DN_E/DN_I rate simulation."""
    cfg = config or DNNetworkConfig()
    rng = random.Random(int(adapter.seed))
    dn_e = float(cfg.sca.dn_e_hz)
    dn_i = float(cfg.sca.dn_i_hz)
    timeseries: list[dict[str, Any]] = []
    n_steps = int(round(float(total_duration_ms) / float(dt_ms))) + 1
    noise_scale = cfg.stress_noise_multiplier if adapter.polarity_label == "stress-only" else 1.0

    for step in range(n_steps):
        t_ms = float(step) * float(dt_ms)
        sonication_on = t_ms <= adapter.sonication_duration_ms
        if step > 0:
            e_current = adapter.dn_e_current_proxy_pA if sonication_on else 0.0
            i_current = adapter.dn_i_current_proxy_pA if sonication_on else 0.0
            post_fraction = 0.0
            if not sonication_on:
                post_fraction = clip(
                    (t_ms - adapter.sonication_duration_ms)
                    / max(1.0, total_duration_ms - adapter.sonication_duration_ms),
                    0.0,
                    1.0,
                )
            rebound_bias = adapter.rebound_risk * 10.0 * post_fraction
            adaptation_i_penalty = adapter.adaptation_proxy * 4.0 * post_fraction
            noise_e = rng.gauss(0.0, cfg.baseline_noise_hz * noise_scale)
            noise_i = rng.gauss(0.0, cfg.baseline_noise_hz * noise_scale)
            target_i = (
                cfg.sca.dn_i_hz
                + cfg.dn_i_current_to_hz * i_current
                + cfg.dn_e_to_dn_i_excitation * (dn_e - cfg.sca.dn_e_hz)
                - adaptation_i_penalty
                + noise_i
            )
            target_e = (
                cfg.sca.dn_e_hz
                + cfg.sca_hyperactivity_bias_hz
                + cfg.dn_e_current_to_hz * e_current
                - cfg.dn_i_to_dn_e_inhibition * (dn_i - cfg.sca.dn_i_hz)
                + cfg.dn_e_recurrent_gain * (dn_e - cfg.sca.dn_e_hz)
                + rebound_bias
                + noise_e
            )
            dn_i = clip(dn_i + (dt_ms / cfg.dn_i_tau_ms) * (target_i - dn_i), 0.0, 180.0)
            dn_e = clip(dn_e + (dt_ms / cfg.dn_e_tau_ms) * (target_e - dn_e), 0.0, 220.0)
        timeseries.append(
            {
                "scenario_id": adapter.scenario_id,
                "condition": adapter.condition,
                "time_ms": t_ms,
                "sonication_on": sonication_on,
                "dn_e_hz": round(dn_e, 6),
                "dn_i_hz": round(dn_i, 6),
                "polarity_label": adapter.polarity_label,
                "seed": adapter.seed,
            }
        )

    tail = timeseries[max(0, int(len(timeseries) * 0.80)) :]
    dn_e_final = sum(float(row["dn_e_hz"]) for row in tail) / len(tail)
    dn_i_final = sum(float(row["dn_i_hz"]) for row in tail) / len(tail)
    dn_e_delta = dn_e_final - cfg.sca.dn_e_hz
    dn_i_delta = dn_i_final - cfg.sca.dn_i_hz
    burstiness = clip(
        0.31
        + 0.0075 * (dn_e_final - cfg.normal.dn_e_hz)
        - 0.0055 * (dn_i_final - cfg.sca.dn_i_hz)
        + 0.045 * adapter.adaptation_proxy
        + 0.10 * adapter.rebound_risk,
        0.05,
        1.50,
    )
    rebound_proxy = clip(
        cfg.sca_rebound_proxy
        + 0.30 * adapter.rebound_risk
        + 0.04 * adapter.adaptation_proxy
        + max(0.0, -adapter.dn_i_current_proxy_pA) / 180.0,
        0.0,
        1.60,
    )
    balance = float(dn_e_final / max(0.5, dn_i_final))
    sca_distance = _rate_distance(cfg.sca.dn_e_hz, cfg.sca.dn_i_hz, cfg.normal)
    candidate_distance = _rate_distance(dn_e_final, dn_i_final, cfg.normal)
    toward_score = 1.0 - (candidate_distance / max(1e-9, sca_distance))
    worsening_score = max(0.0, -toward_score) + max(0.0, rebound_proxy - cfg.sca_rebound_proxy) + max(
        0.0, burstiness - cfg.sca_burstiness_proxy
    ) + max(0.0, cfg.dn_i_guardrail_hz - dn_i_final) / cfg.dn_i_guardrail_hz

    closer = candidate_distance < sca_distance
    meaningful_suppression = dn_e_delta <= -cfg.min_meaningful_dn_e_suppression_hz
    no_oversuppression = dn_e_final >= cfg.dn_e_lower_guardrail_hz
    burst_ok = burstiness <= cfg.sca_burstiness_proxy + 1e-9
    rebound_ok = rebound_proxy <= cfg.sca_rebound_proxy + 1e-9
    dn_i_ok = dn_i_final >= cfg.dn_i_guardrail_hz
    is_dn_direct_candidate = adapter.condition in DN_DIRECT_CONDITIONS and adapter.dn_direct_gain_enabled
    accepted = bool(
        is_dn_direct_candidate
        and adapter.polarity_label in {"mixed-beneficial", "DN_E-suppressive", "DN_I-facilitatory"}
        and closer
        and meaningful_suppression
        and no_oversuppression
        and burst_ok
        and rebound_ok
        and dn_i_ok
        and adapter.pc_direct_tus_gain_locked_zero
    )
    reasons: list[str] = []
    if not is_dn_direct_candidate:
        reasons.append("not_dn_direct_candidate")
    if not closer:
        reasons.append("dn_e_not_closer_to_normal")
    if not meaningful_suppression:
        reasons.append("dn_e_suppression_too_weak")
    if not no_oversuppression:
        reasons.append("dn_e_oversuppression")
    if not burst_ok:
        reasons.append("burstiness_increased")
    if not rebound_ok:
        reasons.append("rebound_increased")
    if not dn_i_ok:
        reasons.append("dn_i_guardrail_fail")
    if adapter.polarity_label in {"mixed-worsening", "stress-only"}:
        reasons.append("negative_or_stress_window")
    if not adapter.pc_direct_tus_gain_locked_zero:
        reasons.append("pc_direct_gain_not_zero")
    if accepted:
        reasons = []

    if dn_e_delta < -2.0 and closer:
        direction = "toward-normal DN_E suppression"
    elif dn_e_delta > 2.0 or worsening_score > 0.25:
        direction = "worsening/disinhibition"
    else:
        direction = "weak_or_ambiguous"

    result = ScenarioResult(
        scenario_id=adapter.scenario_id,
        condition=adapter.condition,
        pressure_kpa=adapter.pressure_kpa,
        prf_hz=adapter.prf_hz,
        duty_cycle=adapter.duty_cycle,
        sonication_duration_ms=adapter.sonication_duration_ms,
        seed=adapter.seed,
        polarity_label=adapter.polarity_label,
        dn_e_current_proxy_pA=adapter.dn_e_current_proxy_pA,
        dn_i_current_proxy_pA=adapter.dn_i_current_proxy_pA,
        adaptation_proxy=adapter.adaptation_proxy,
        rebound_risk=adapter.rebound_risk,
        dn_e_final_hz=float(dn_e_final),
        dn_i_final_hz=float(dn_i_final),
        dn_e_delta_from_sca_hz=float(dn_e_delta),
        dn_i_delta_from_sca_hz=float(dn_i_delta),
        dn_e_burstiness_proxy=float(burstiness),
        rebound_proxy=float(rebound_proxy),
        dn_e_dn_i_balance=float(balance),
        toward_normal_score=float(toward_score),
        worsening_score=float(worsening_score),
        dn_e_closer_to_normal_than_sca=bool(closer),
        dn_e_meaningfully_suppressed=bool(meaningful_suppression),
        dn_e_oversuppression_guardrail_pass=bool(no_oversuppression),
        burstiness_not_increased=bool(burst_ok),
        rebound_not_increased=bool(rebound_ok),
        dn_i_guardrail_pass=bool(dn_i_ok),
        pc_direct_tus_gain=adapter.pc_direct_tus_gain,
        pc_direct_tus_gain_locked_zero=adapter.pc_direct_tus_gain_locked_zero,
        accepted_suppressive_window=accepted,
        rejected=not accepted,
        rejection_reasons=";".join(reasons),
        response_direction=direction,
        evidence_boundary=(
            "DN direct exploratory construction result; pressure is metadata/proxy; "
            "adapter is a mechanism hypothesis, not calibrated biophysics or therapy evidence"
        ),
    )
    return result, timeseries


def build_scan_params(seed: int = DEFAULT_SEED) -> list[UltrasoundParams]:
    params: list[UltrasoundParams] = []
    scenario_index = 0
    for condition in DN_DIRECT_CONDITIONS:
        for pressure in PRESSURE_GRID_KPA:
            for prf in PRF_GRID_HZ:
                for duty in DUTY_GRID:
                    params.append(
                        UltrasoundParams(
                            pressure_kpa=pressure,
                            prf_hz=prf,
                            duty_cycle=duty,
                            seed=int(seed) + scenario_index * 17,
                            condition=condition,
                        )
                    )
                    scenario_index += 1

    for condition in CONTROL_CONDITIONS:
        params.append(
            UltrasoundParams(
                pressure_kpa=100.0,
                prf_hz=700.0,
                duty_cycle=0.30,
                seed=int(seed) + scenario_index * 17,
                condition=condition,
            )
        )
        scenario_index += 1
    return params


def run_scan(
    params_list: list[UltrasoundParams] | None = None,
    *,
    seed: int = DEFAULT_SEED,
    config: DNNetworkConfig | None = None,
) -> tuple[list[ScenarioResult], list[DNResponseAdapter], list[dict[str, Any]]]:
    cfg = config or DNNetworkConfig()
    results: list[ScenarioResult] = []
    adapters: list[DNResponseAdapter] = []
    timeseries: list[dict[str, Any]] = []
    for params in params_list or build_scan_params(seed=seed):
        adapter = build_dn_response_adapter(params, config=cfg)
        result, trace = simulate_dn_local_network(adapter, config=cfg)
        adapters.append(adapter)
        results.append(result)
        timeseries.extend(trace)
    return results, adapters, timeseries


def reference_rows(config: DNNetworkConfig) -> list[dict[str, Any]]:
    normal_balance = config.normal.dn_e_hz / config.normal.dn_i_hz
    sca_balance = config.sca.dn_e_hz / config.sca.dn_i_hz
    return [
        {
            "reference": "Normal",
            "dn_e_hz": config.normal.dn_e_hz,
            "dn_i_hz": config.normal.dn_i_hz,
            "dn_e_dn_i_balance": normal_balance,
            "burstiness_proxy": 0.30,
            "rebound_proxy": 0.04,
        },
        {
            "reference": "SCA baseline",
            "dn_e_hz": config.sca.dn_e_hz,
            "dn_i_hz": config.sca.dn_i_hz,
            "dn_e_dn_i_balance": sca_balance,
            "burstiness_proxy": config.sca_burstiness_proxy,
            "rebound_proxy": config.sca_rebound_proxy,
        },
    ]


def build_seed_regression_rows(
    *,
    seed: int,
    config: DNNetworkConfig,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    focus = [
        UltrasoundParams(pressure_kpa=100.0, prf_hz=700.0, duty_cycle=0.30, seed=seed, condition="DN_E/DN_I mixed"),
        UltrasoundParams(pressure_kpa=100.0, prf_hz=1800.0, duty_cycle=0.90, seed=seed + 1, condition="DN_E/DN_I mixed"),
    ]
    for params in focus:
        pair: list[tuple[ScenarioResult, list[dict[str, Any]]]] = []
        for repeat in (1, 2):
            adapter = build_dn_response_adapter(params, config=config)
            result, trace = simulate_dn_local_network(adapter, config=config)
            pair.append((result, trace))
            rows.append(
                {
                    "scenario_id": adapter.scenario_id,
                    "condition": adapter.condition,
                    "seed": params.seed,
                    "repeat": repeat,
                    "summary_hash": _trajectory_hash([asdict(result)]),
                    "trajectory_hash": _trajectory_hash(trace),
                    "dn_e_final_hz": result.dn_e_final_hz,
                    "dn_i_final_hz": result.dn_i_final_hz,
                    "accepted_suppressive_window": result.accepted_suppressive_window,
                    "polarity_label": result.polarity_label,
                }
            )
        rows.append(
            {
                "scenario_id": params.condition.replace("/", "_").replace(" ", "_") + "_same_seed_check",
                "condition": params.condition,
                "seed": params.seed,
                "repeat": "same_seed_equal",
                "summary_hash": pair[0][0] == pair[1][0],
                "trajectory_hash": pair[0][1] == pair[1][1],
                "dn_e_final_hz": "",
                "dn_i_final_hz": "",
                "accepted_suppressive_window": "",
                "polarity_label": "",
            }
        )
    return rows


def summarize_gates(results: list[ScenarioResult], config: DNNetworkConfig, *, seed: int) -> dict[str, Any]:
    accepted = [row for row in results if row.accepted_suppressive_window]
    rejected = [row for row in results if row.rejected]
    mixed_beneficial = [row for row in results if row.polarity_label == "mixed-beneficial"]
    negative = [row for row in results if row.polarity_label in {"mixed-worsening", "stress-only"}]
    controls = [row for row in results if row.condition in CONTROL_CONDITIONS]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "construction-level DN direct exploratory result; not treatment efficacy",
        "pressure_boundary": "pressure_kpa is metadata/proxy, not complete acoustic propagation",
        "adapter_boundary": "DN_E/DN_I response adapter is a mechanism hypothesis, not calibrated biophysics",
        "pc_direct_tus_gain_all_zero": all(row.pc_direct_tus_gain == 0.0 for row in results),
        "pc_only_comparator_direct_currents_zero": all(
            row.dn_e_current_proxy_pA == 0.0 and row.dn_i_current_proxy_pA == 0.0
            for row in controls
            if row.condition == "PC-only comparator"
        ),
        "sham_direct_currents_zero": all(
            row.dn_e_current_proxy_pA == 0.0 and row.dn_i_current_proxy_pA == 0.0
            for row in controls
            if row.condition == "sham/off-target"
        ),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "mixed_beneficial_count": len(mixed_beneficial),
        "negative_or_stress_count": len(negative),
        "bidirectional_result_present": bool(accepted and negative),
        "dn_i_guardrail_hz": config.dn_i_guardrail_hz,
        "dn_e_lower_guardrail_hz": config.dn_e_lower_guardrail_hz,
        "min_meaningful_dn_e_suppression_hz": config.min_meaningful_dn_e_suppression_hz,
        "sca_reference": asdict(config.sca),
        "normal_reference": asdict(config.normal),
        "accepted_suppressive_windows": [
            {
                "scenario_id": row.scenario_id,
                "condition": row.condition,
                "pressure_kpa": row.pressure_kpa,
                "prf_hz": row.prf_hz,
                "duty_cycle": row.duty_cycle,
                "polarity_label": row.polarity_label,
                "dn_e_final_hz": row.dn_e_final_hz,
                "dn_i_final_hz": row.dn_i_final_hz,
                "toward_normal_score": row.toward_normal_score,
                "rebound_proxy": row.rebound_proxy,
                "burstiness_proxy": row.dn_e_burstiness_proxy,
            }
            for row in accepted
        ],
        "explicit_rejected_examples": [
            {
                "scenario_id": row.scenario_id,
                "condition": row.condition,
                "pressure_kpa": row.pressure_kpa,
                "prf_hz": row.prf_hz,
                "duty_cycle": row.duty_cycle,
                "polarity_label": row.polarity_label,
                "dn_e_final_hz": row.dn_e_final_hz,
                "dn_i_final_hz": row.dn_i_final_hz,
                "worsening_score": row.worsening_score,
                "rejection_reasons": row.rejection_reasons,
            }
            for row in negative[:12]
        ],
    }


def build_report_zh(results: list[ScenarioResult], gate_summary: dict[str, Any]) -> str:
    accepted = sorted(
        [row for row in results if row.accepted_suppressive_window],
        key=lambda row: (-row.toward_normal_score, row.rebound_proxy, row.dn_e_final_hz),
    )
    negative = sorted(
        [row for row in results if row.polarity_label in {"mixed-worsening", "stress-only"}],
        key=lambda row: (-row.worsening_score, -row.dn_e_final_hz),
    )
    top_rows = "\n".join(
        "| {sid} | {cond} | {p:.0f} | {prf:.0f} | {duty:.2f} | {label} | {e:.2f} | {i:.2f} | {score:.3f} |".format(
            sid=row.scenario_id,
            cond=row.condition,
            p=row.pressure_kpa,
            prf=row.prf_hz,
            duty=row.duty_cycle,
            label=row.polarity_label,
            e=row.dn_e_final_hz,
            i=row.dn_i_final_hz,
            score=row.toward_normal_score,
        )
        for row in accepted[:12]
    )
    bad_rows = "\n".join(
        "| {sid} | {cond} | {p:.0f} | {prf:.0f} | {duty:.2f} | {label} | {e:.2f} | {i:.2f} | {w:.3f} | {reason} |".format(
            sid=row.scenario_id,
            cond=row.condition,
            p=row.pressure_kpa,
            prf=row.prf_hz,
            duty=row.duty_cycle,
            label=row.polarity_label,
            e=row.dn_e_final_hz,
            i=row.dn_i_final_hz,
            w=row.worsening_score,
            reason=row.rejection_reasons,
        )
        for row in negative[:12]
    )
    return f"""# DN direct TUS 双向调控候选结果报告

Generated UTC: `{utc_now()}`

## 结论摘要

本分支首次给出 `齿状核 DN 直接超声刺激产生双向调控` 的构建层候选结果。模型主线为 `PRF × duty × pressure -> DN_E/DN_I response adapter -> DN local E-I network`。结果显示，同一 SCA-like DN 异常发放背景下，低/中 duty 的 DN_E/DN_I 混合响应可产生 DN_E toward-normal 抑制，而高 duty/high PRF 或 DN_I 失配窗口可产生 worsening/stress 方向。

该结果是 `DN direct exploratory result`，不是治疗结论；`pressure_kpa` 只是 metadata/proxy，不是完整声场传播；`DN_E/DN_I response adapter` 是机制假说，不是已校准生物物理模型。

## 参考状态与守门标准

- Normal reference: DN_E = 45 Hz, DN_I = 14 Hz。
- SCA baseline: DN_E = 62 Hz, DN_I = 10 Hz。
- Accepted suppressive window 必须同时满足：DN_E 更接近 Normal、DN_E burstiness proxy 不升高、rebound proxy 不升高、DN_I 不低于 guardrail、PC direct TUS gain = 0。
- Rejected window 包括：DN_E rebound/worsening、DN_I guardrail 失败、burstiness 增高、stress-only、或 comparator/sham 非 DN direct 条件。

## Accepted DN 抑制候选窗口

| scenario | condition | pressure_kPa | PRF_Hz | duty | polarity | DN_E_final_Hz | DN_I_final_Hz | toward_normal_score |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
{top_rows}

## 明确拒绝或负向证据窗口

| scenario | condition | pressure_kPa | PRF_Hz | duty | polarity | DN_E_final_Hz | DN_I_final_Hz | worsening_score | rejection |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
{bad_rows}

## 双向性判定

- accepted_count = `{gate_summary["accepted_count"]}`
- mixed_beneficial_count = `{gate_summary["mixed_beneficial_count"]}`
- negative_or_stress_count = `{gate_summary["negative_or_stress_count"]}`
- bidirectional_result_present = `{str(gate_summary["bidirectional_result_present"]).lower()}`

解释上，本分支支持“DN direct TUS 可以通过参数响应极性产生候选双向网络结果”这一建模假说：中等 PRF/低中 duty 时，DN_E 直接抑制与 DN_I facilitation 协同压低异常 DN_E；高 duty/high PRF 时，adaptation/rebound 或 DN_I 失配可使 DN_E 反弹或恶化。

## 论文语境建议

该结果适合放在方法学探索或机制建模补充段，表述为：我们构建了一个 DN_E/DN_I reduced E-I assay，用于把 TUS 参数映射到显式极性标签，并以 rate、burstiness、rebound、E/I balance 四类读出筛选候选窗口。不能写成已发现最优 TUS 剂量，也不能写成已证明 TUS 治疗 SCA。
"""


def build_mechanism_boundary_zh(gate_summary: dict[str, Any]) -> str:
    return f"""# DN direct TUS 双向调控机制边界说明

Generated UTC: `{utc_now()}`

## 模型层级

- Biological object: 齿状核 DN_E/DN_I 局部 E-I 调控。
- Code object: `paper_results/28_dn_direct_tus_bidirectional/run.py`。
- Input boundary: `pressure_kpa, prf_hz, duty_cycle, sonication_duration_ms, seed, condition`。
- Output boundary: `polarity_label, dn_e_current_proxy_pA, dn_i_current_proxy_pA, adaptation_proxy, rebound_risk, DN_E/DN_I rate metrics, toward-normal/worsening gate`。
- Connection rule: DN_I -> DN_E 抑制，DN_E -> DN_I 兴奋，SCA baseline 提供 DN_E hyperactivity 背景。
- Randomness: seed-controlled Gaussian background；同一 seed 必须产生相同 summary 与 trajectory hash。

## 机制解释边界

1. `DN_E/DN_I response adapter` 是机制假说，不是已校准生物物理事实。
2. `pressure_kpa` 是 metadata/proxy，不包含颅骨传播、焦点声场、I_sppa/I_spta、MI、温升或空化计算。
3. PC direct TUS gain 被锁定为 0；PC-only comparator 只作为 off-target/control，不写入 DN direct accepted list。
4. 当前 DN_I 形态、电生理与声敏感性仍是 proxy；结果只能作为 construction-level mechanism evidence。
5. 平均 firing rate 下降本身不足以接受窗口；必须同时检查 rebound、burstiness 和 DN_I guardrail。

## 当前通过的构建检查

- pc_direct_tus_gain_all_zero = `{str(gate_summary["pc_direct_tus_gain_all_zero"]).lower()}`
- pc_only_comparator_direct_currents_zero = `{str(gate_summary["pc_only_comparator_direct_currents_zero"]).lower()}`
- sham_direct_currents_zero = `{str(gate_summary["sham_direct_currents_zero"]).lower()}`
- bidirectional_result_present = `{str(gate_summary["bidirectional_result_present"]).lower()}`

## 下一步优化路线

1. 用 DN/DCN direct 实验或 PySONIC/sonophore/机械敏感通道模型校准 DN_E 与 DN_I 的真实参数响应。
2. 将 pressure metadata 接入 k-Wave 或等价声场传播，再把局部 pressure/intensity 映射到 adapter 输入。
3. 增加 Ca/KCa/T-type Ca/adaptation/rebound 状态变量，避免把 rebound 只作为经验 proxy。
4. 做三类负对照：DN_E-only direct、DN_I-only direct、DN_E/DN_I mixed，并保留 sham、auditory/off-target 与 PC comparator。
5. 在进入治疗或论文主结论前，使用多 seed、独立参数留出集、DN direct 校准证据和安全边界重新过门。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = DNNetworkConfig()
    results, adapters, timeseries = run_scan(seed=seed, config=config)
    summary_rows = [asdict(row) for row in results]
    adapter_rows = [asdict(row) for row in adapters]
    gate_summary = summarize_gates(results, config, seed=seed)
    seed_rows = build_seed_regression_rows(seed=seed, config=config)
    reference = reference_rows(config)

    outputs = {
        "dn_direct_tus_summary": write_csv(output_dir / "dn_direct_tus_summary.csv", summary_rows),
        "dn_direct_tus_parameter_response_map": write_csv(
            output_dir / "dn_direct_tus_parameter_response_map.csv", adapter_rows
        ),
        "dn_direct_tus_timeseries": write_csv(output_dir / "dn_direct_tus_timeseries.csv", timeseries),
        "dn_direct_tus_seed_regression": write_csv(output_dir / "dn_direct_tus_seed_regression.csv", seed_rows),
        "dn_direct_tus_reference_states": write_csv(output_dir / "dn_direct_tus_reference_states.csv", reference),
        "dn_direct_tus_gate_summary": str(output_dir / "dn_direct_tus_gate_summary.json"),
        "dn_direct_tus_bidirectional_report": str(output_dir / "dn_direct_tus_bidirectional_report_zh.md"),
        "dn_direct_tus_mechanism_boundary": str(output_dir / "dn_direct_tus_mechanism_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["dn_direct_tus_gate_summary"]), gate_summary)
    Path(outputs["dn_direct_tus_bidirectional_report"]).write_text(
        build_report_zh(results, gate_summary),
        encoding="utf-8",
    )
    Path(outputs["dn_direct_tus_mechanism_boundary"]).write_text(
        build_mechanism_boundary_zh(gate_summary),
        encoding="utf-8",
    )
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "config": asdict(config),
            "parameter_grid": {
                "pressure_kpa": list(PRESSURE_GRID_KPA),
                "prf_hz": list(PRF_GRID_HZ),
                "duty_cycle": list(DUTY_GRID),
                "conditions": list(DN_DIRECT_CONDITIONS) + list(CONTROL_CONDITIONS),
            },
            "claim_boundary": "DN direct construction-level exploratory assay; not canonical replacement or therapy claim",
            "canonical_protection": "No canonical PC/TUS source file is imported or modified by this branch.",
        },
    )
    return {
        "output_dir": str(output_dir),
        "outputs": outputs,
        "summary_rows": summary_rows,
        "adapter_rows": adapter_rows,
        "gate_summary": gate_summary,
        "seed_regression_rows": seed_rows,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(Path(args.output_dir), seed=int(args.seed))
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
