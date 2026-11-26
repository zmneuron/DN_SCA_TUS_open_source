#!/usr/bin/env python3
"""DN-direct TUS mechanism-calibrated construction assay.

This branch upgrades the reduced DN-direct proxy assay into an isolated
mechanism-constrained calibration layer:

    local acoustic pressure
        -> DN_E / DN_I_local / DN_I_NO cell-type response lookup
        -> TRPC6 / Piezo / Ca / KCa / T-type / rebound surrogate states
        -> microzone/proximity-constrained DN local E-I/NO rate network
        -> SCA+TUS and Normal+TUS healthy-cost gates

The outputs remain construction-level modeling evidence. They are not a
treatment claim and not a complete skull acoustic propagation or membrane
sonophore solution.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


MODULE_NAME = "29_dn_direct_tus_biophysical_calibration"
MODULE_DIR = Path(__file__).resolve().parent
PAPER_ROOT = MODULE_DIR.parent
PROJECT_ROOT = PAPER_ROOT.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 290001
DEFAULT_DT_MS = 2.0
POST_STIM_DURATION_MS = 300.0

FIELD_VOLUME = PROJECT_ROOT / "tus_field_demo" / "pressure_volume.npy"
FIELD_META = PROJECT_ROOT / "tus_field_demo" / "pressure_meta.json"
NESTML_CA_MODEL = PROJECT_ROOT / "cerebellar_models" / "nest_models" / "eglif_cond_alpha_multisyn_ca.nestml"

PRESSURE_GRID_KPA = (25.0, 50.0, 75.0, 100.0, 150.0)
PRF_GRID_HZ = (100.0, 300.0, 700.0, 1000.0, 1800.0)
DUTY_GRID = (0.05, 0.10, 0.30, 0.50, 0.90)
DURATION_GRID_MS = (100.0, 500.0, 1000.0)

DIRECT_CONDITIONS = (
    "DN_E-only direct",
    "DN_I_local-only direct",
    "DN_I_NO-only direct",
    "DN_I-only direct",
    "DN_E/DN_I mixed",
)
CONTROL_CONDITIONS = ("PC-only comparator", "sham/off-target")
SCA_NETWORK_STATES = ("SCA", "SCA_DN_I_normal", "SCA_DN_I_low")
NETWORK_STATES = (*SCA_NETWORK_STATES, "Normal")
SCA_VARIANT_LABELS = {
    "SCA": "SCA_DN_I_high",
    "SCA_DN_I_normal": "SCA_DN_I_normal",
    "SCA_DN_I_low": "SCA_DN_I_low",
}

POLARITY_LABELS = (
    "DN_E-suppressive",
    "DN_E-facilitatory",
    "DN_I-facilitatory",
    "DN_I-suppressive",
    "mixed-beneficial",
    "mixed-worsening",
    "stress-only",
    "no-tus",
)


@dataclass(frozen=True)
class PopulationState:
    dn_e_hz: float
    dn_i_hz: float
    burstiness_proxy: float
    rebound_proxy: float
    dn_i_local_hz: float | None = None
    dn_i_no_hz: float | None = None


@dataclass(frozen=True)
class CalibrationConfig:
    normal: PopulationState = PopulationState(
        dn_e_hz=48.15,
        dn_i_hz=12.71,
        burstiness_proxy=0.30,
        rebound_proxy=0.04,
        dn_i_local_hz=8.90,
        dn_i_no_hz=3.81,
    )
    sca: PopulationState = PopulationState(
        dn_e_hz=60.90,
        dn_i_hz=17.69,
        burstiness_proxy=0.45,
        rebound_proxy=0.10,
        dn_i_local_hz=12.38,
        dn_i_no_hz=5.31,
    )
    sca_dn_i_normal: PopulationState = PopulationState(
        dn_e_hz=60.90,
        dn_i_hz=12.71,
        burstiness_proxy=0.45,
        rebound_proxy=0.10,
        dn_i_local_hz=8.90,
        dn_i_no_hz=3.81,
    )
    sca_dn_i_low: PopulationState = PopulationState(
        dn_e_hz=60.90,
        dn_i_hz=10.0,
        burstiness_proxy=0.45,
        rebound_proxy=0.10,
        dn_i_local_hz=6.35,
        dn_i_no_hz=3.65,
    )
    dn_e_tau_ms: float = 48.0
    dn_i_tau_ms: float = 56.0
    dn_i_local_tau_ms: float = 52.0
    dn_i_no_tau_ms: float = 68.0
    dn_e_current_to_hz: float = 0.145
    dn_i_current_to_hz: float = 0.170
    dn_i_local_current_to_hz: float = 0.175
    dn_i_no_current_to_hz: float = 0.125
    dn_i_to_dn_e_inhibition: float = 0.82
    dn_i_local_to_dn_e_inhibition: float = 0.92
    dn_e_to_dn_i_excitation: float = 0.055
    dn_e_to_dn_i_local_excitation: float = 0.062
    dn_e_to_dn_i_no_excitation: float = 0.028
    dn_i_local_recurrent_inhibition: float = 0.10
    microzone_same_zone_weight: float = 0.70
    microzone_neighbor_weight: float = 0.20
    proximity_distance_weight: float = 0.10
    proximity_length_constant_um: float = 650.0
    dn_e_recurrent_gain: float = 0.015
    baseline_noise_hz: float = 0.025
    normal_state_response_gain: float = 0.34
    sca_state_response_gain: float = 1.0
    dn_i_guardrail_hz: float = 8.0
    dn_i_local_guardrail_hz: float = 5.5
    dn_i_no_guardrail_hz: float = 2.0
    dn_e_lower_guardrail_hz: float = 39.0
    min_meaningful_dn_e_suppression_hz: float = 2.0
    max_healthy_cost_score: float = 0.35
    max_off_target_score: float = 0.35
    carrier_freq_hz: float = 500000.0
    pc_direct_tus_gain: float = 0.0


@dataclass(frozen=True)
class UltrasoundParams:
    nominal_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    condition: str = "DN_E/DN_I mixed"
    seed: int = DEFAULT_SEED
    scenario_id: str = ""
    carrier_freq_hz: float = 500000.0


@dataclass(frozen=True)
class AcousticDose:
    nominal_pressure_kpa: float
    population: str
    local_pressure_kpa: float
    pressure_gradient_kpa_per_mm: float
    focus_overlap: float
    off_target_pc_exposure: float
    target_mask_voxels: int
    mask_kind: str
    source_volume: str
    source_meta: str
    calibration_placeholder: bool
    boundary_note: str


@dataclass(frozen=True)
class MicrozoneConnection:
    source_population: str
    target_population: str
    source_role: str
    target_role: str
    synapse_or_mechanism: str
    connection_rule: str
    microzone_relation: str
    centroid_distance_um: float
    proximity_kernel: str
    proximity_weight: float
    zone_weight: float
    effective_coupling: float
    signed_base_gain: float
    signed_effective_gain: float
    acts_on_dn_e_rate: bool
    acts_on_dn_i_local_rate: bool
    acts_on_dn_i_no_rate: bool
    boundary_note: str


@dataclass(frozen=True)
class CellTypeResponse:
    cell_type: str
    pysonic_class_name: str
    source_lookup: str
    nominal_pressure_kpa: float
    local_pressure_kpa: float
    carrier_freq_hz: float
    prf_hz: float
    duty_cycle: float
    burst_duration_ms: float
    sonication_duration_ms: float
    delta_rate_hz: float
    equivalent_current_pA: float
    ca_proxy: float
    M_TRPC6: float
    M_Piezo: float
    I_KCa_AHP_pA: float
    I_Ca_T_rebound_pA: float
    adaptation_index: float
    rebound_index: float
    polarity_label: str
    lookup_status: str
    lookup_extrapolation_used: bool
    surrogate_units_note: str


@dataclass(frozen=True)
class CombinedAdapter:
    scenario_id: str
    condition: str
    nominal_pressure_kpa: float
    local_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    seed: int
    polarity_label: str
    dn_e_current_pA: float
    dn_i_current_pA: float
    dn_i_local_current_pA: float
    dn_i_no_current_pA: float
    M_TRPC6_dn_e: float
    M_TRPC6_dn_i: float
    M_TRPC6_dn_i_local: float
    M_TRPC6_dn_i_no: float
    M_Piezo_dn_e: float
    M_Piezo_dn_i: float
    M_Piezo_dn_i_local: float
    M_Piezo_dn_i_no: float
    Ca_dn_e: float
    Ca_dn_i: float
    Ca_dn_i_local: float
    Ca_dn_i_no: float
    I_KCa_AHP_dn_e_pA: float
    I_KCa_AHP_dn_i_pA: float
    I_KCa_AHP_dn_i_local_pA: float
    I_KCa_AHP_dn_i_no_pA: float
    I_Ca_T_rebound_dn_e_pA: float
    I_Ca_T_rebound_dn_i_pA: float
    I_Ca_T_rebound_dn_i_local_pA: float
    I_Ca_T_rebound_dn_i_no_pA: float
    adaptation_index: float
    rebound_index: float
    microzone_proximity_coupling: float
    dn_i_no_feedback_proxy: float
    off_target_score: float
    off_target_pass: bool
    pressure_boundary: str
    mechanism_boundary: str


@dataclass(frozen=True)
class NetworkResult:
    scenario_id: str
    condition: str
    network_state: str
    stimulation: str
    nominal_pressure_kpa: float
    local_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    seed: int
    polarity_label: str
    dn_e_stim_final_hz: float
    dn_i_stim_final_hz: float
    dn_i_local_stim_final_hz: float
    dn_i_no_stim_final_hz: float
    dn_e_post_final_hz: float
    dn_i_post_final_hz: float
    dn_i_local_post_final_hz: float
    dn_i_no_post_final_hz: float
    dn_e_peak_post_hz: float
    dn_e_delta_from_state_baseline_hz: float
    dn_i_delta_from_state_baseline_hz: float
    dn_i_local_delta_from_state_baseline_hz: float
    dn_i_no_delta_from_state_baseline_hz: float
    dn_e_burstiness_proxy: float
    dn_e_rebound_proxy: float
    dn_e_dn_i_balance: float
    dn_e_dn_i_local_balance: float
    dn_i_no_feedback_proxy: float
    microzone_proximity_coupling: float
    toward_normal_score: float
    worsening_score: float
    healthy_cost_score: float
    off_target_score: float
    dn_e_closer_to_normal_than_sca: bool
    dn_e_meaningfully_suppressed: bool
    burstiness_not_increased: bool
    rebound_not_increased: bool
    dn_i_guardrail_pass: bool
    dn_i_local_guardrail_pass: bool
    dn_i_no_guardrail_pass: bool
    dn_e_oversuppression_guardrail_pass: bool
    healthy_cost_pass: bool
    off_target_pass: bool
    accepted_suppressive_window: bool
    rejected: bool
    rejection_reasons: str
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


def scenario_id(params: UltrasoundParams) -> str:
    if params.scenario_id:
        return params.scenario_id
    cond = params.condition.lower().replace("/", "_").replace(" ", "_").replace("-", "_")
    duty = f"{params.duty_cycle:.2f}".replace(".", "p")
    dur = f"{params.sonication_duration_ms:.0f}"
    return (
        f"{cond}__p{params.nominal_pressure_kpa:.0f}"
        f"__prf{params.prf_hz:.0f}__dc{duty}__dur{dur}"
    )


def load_acoustic_field(
    volume_path: Path = FIELD_VOLUME,
    meta_path: Path = FIELD_META,
) -> tuple[np.ndarray, dict[str, Any]]:
    volume = np.load(volume_path)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if volume.size == 0:
        raise ValueError(f"Empty pressure volume: {volume_path}")
    return volume.astype(float), meta


def _axis_coords(count: int, extent_um: float) -> np.ndarray:
    half = float(extent_um) / 2.0
    return np.linspace(-half, half, int(count))


def build_masks(volume: np.ndarray, meta: dict[str, Any]) -> dict[str, np.ndarray]:
    """Build synthetic DN and off-target masks in the demo field coordinate frame."""
    ny, nx, nz = volume.shape
    extent_y, extent_x, extent_z = [float(v) for v in meta.get("extent_um", [12000.0, 8000.0, 8000.0])]
    y = _axis_coords(ny, extent_y)[:, None, None]
    x = _axis_coords(nx, extent_x)[None, :, None]
    z = _axis_coords(nz, extent_z)[None, None, :]
    dn = ((x / 1150.0) ** 2 + (y / 1050.0) ** 2 + (z / 1150.0) ** 2) <= 1.0
    dn_i = ((x / 950.0) ** 2 + (y / 900.0) ** 2 + (z / 950.0) ** 2) <= 1.0
    dn_i_local = ((x / 850.0) ** 2 + (y / 780.0) ** 2 + (z / 840.0) ** 2) <= 1.0
    dn_i_no = ((x / 760.0) ** 2 + ((y + 420.0) / 720.0) ** 2 + (z / 780.0) ** 2) <= 1.0
    pc = ((x / 2200.0) ** 2 + ((y - 3600.0) / 900.0) ** 2 + (z / 2200.0) ** 2) <= 1.0
    if not dn.any() or not dn_i_local.any() or not dn_i_no.any() or not pc.any():
        raise ValueError("Synthetic acoustic masks are empty; check pressure metadata.")
    return {"DN_E": dn, "DN_I": dn_i, "DN_I_local": dn_i_local, "DN_I_NO": dn_i_no, "PC_offtarget": pc}


def pressure_gradient_mean(volume: np.ndarray, mask: np.ndarray, step_um: float, scale: float) -> float:
    gy, gx, gz = np.gradient(volume * scale, float(step_um), float(step_um), float(step_um))
    grad_kpa_per_um = np.sqrt(gx**2 + gy**2 + gz**2)
    return float(np.mean(grad_kpa_per_um[mask]) * 1000.0)


def build_acoustic_dose_rows(
    nominal_pressures: tuple[float, ...] = PRESSURE_GRID_KPA,
) -> tuple[list[AcousticDose], dict[float, dict[str, AcousticDose]], np.ndarray, dict[str, Any]]:
    volume, meta = load_acoustic_field()
    masks = build_masks(volume, meta)
    pmax = float(meta.get("pmax_kpa", np.max(volume)))
    step_um = float(meta.get("step_um", 200.0))
    target_peak = float(np.max(volume[masks["DN_E"]]))
    rows: list[AcousticDose] = []
    by_pressure: dict[float, dict[str, AcousticDose]] = {}
    for pressure in nominal_pressures:
        scale = float(pressure) / max(1e-9, target_peak)
        pc_local = float(np.mean(volume[masks["PC_offtarget"]]) * scale)
        pressure_rows: dict[str, AcousticDose] = {}
        for population in ("DN_E", "DN_I", "DN_I_local", "DN_I_NO", "PC_offtarget"):
            mask = masks[population]
            local = float(np.mean(volume[mask]) * scale)
            focus_overlap = float(np.mean((volume[mask] * scale) >= (0.5 * float(pressure))))
            dose = AcousticDose(
                nominal_pressure_kpa=float(pressure),
                population=population,
                local_pressure_kpa=local,
                pressure_gradient_kpa_per_mm=pressure_gradient_mean(volume, mask, step_um, scale),
                focus_overlap=focus_overlap,
                off_target_pc_exposure=pc_local,
                target_mask_voxels=int(mask.sum()),
                mask_kind="synthetic_ellipsoid_mask",
                source_volume=str(FIELD_VOLUME),
                source_meta=str(FIELD_META),
                calibration_placeholder=True,
                boundary_note=(
                    "Demo pressure-volume local dose mapping; not full skull propagation "
                    "or subject-specific acoustic simulation."
                ),
            )
            rows.append(dose)
            pressure_rows[population] = dose
        by_pressure[float(pressure)] = pressure_rows
    if pmax <= 0:
        raise ValueError("Invalid pressure metadata pmax.")
    return rows, by_pressure, volume, meta


def _gaussian_strength(value: float, center: float, width: float) -> float:
    return math.exp(-((float(value) - float(center)) / float(width)) ** 2)


def mid_window_strength(prf_hz: float, duty_cycle: float) -> float:
    return clip(
        _gaussian_strength(prf_hz, 700.0, 430.0) * _gaussian_strength(duty_cycle, 0.30, 0.18),
        0.0,
        1.0,
    )


def low_window_strength(prf_hz: float, duty_cycle: float) -> float:
    return clip(
        _gaussian_strength(prf_hz, 300.0, 390.0) * _gaussian_strength(duty_cycle, 0.10, 0.11),
        0.0,
        1.0,
    )


def stress_drive(local_pressure_kpa: float, prf_hz: float, duty_cycle: float, duration_ms: float) -> float:
    pressure_term = max(0.0, (float(local_pressure_kpa) - 95.0) / 90.0)
    duty_term = max(0.0, (float(duty_cycle) - 0.48) * 1.75)
    prf_term = max(0.0, (float(prf_hz) - 950.0) / 1050.0)
    duration_term = max(0.0, (float(duration_ms) - 500.0) / 1000.0)
    return clip(duty_term + prf_term + 0.45 * pressure_term + 0.25 * duration_term, 0.0, 2.5)


def compute_kca_ahp(ca_proxy: float, *, max_abs_pA: float = 42.0, kd: float = 0.50) -> float:
    ca = max(0.0, float(ca_proxy))
    return -float(max_abs_pA) * ca / (ca + float(kd))


def _lookup_source(cell_type: str) -> tuple[str, str]:
    if cell_type == "DN_E":
        return "DCN_Proj", "PySONIC/PySONIC/neurons/dcn_proj.py"
    if cell_type in {"DN_I", "DN_I_local", "DN_I_NO"}:
        return "DCN_Int", "PySONIC/PySONIC/neurons/dcn_int.py"
    raise ValueError(f"Unsupported cell_type={cell_type!r}")


def build_cell_response(
    *,
    cell_type: str,
    nominal_pressure_kpa: float,
    local_pressure_kpa: float,
    prf_hz: float,
    duty_cycle: float,
    burst_duration_ms: float,
    sonication_duration_ms: float,
    carrier_freq_hz: float = 500000.0,
) -> CellTypeResponse:
    pysonic_name, source = _lookup_source(cell_type)
    in_range = (
        min(PRESSURE_GRID_KPA) <= float(nominal_pressure_kpa) <= max(PRESSURE_GRID_KPA)
        and float(prf_hz) in PRF_GRID_HZ
        and float(duty_cycle) in DUTY_GRID
        and float(sonication_duration_ms) in DURATION_GRID_MS
    )
    if not in_range:
        return CellTypeResponse(
            cell_type=cell_type,
            pysonic_class_name=pysonic_name,
            source_lookup=source,
            nominal_pressure_kpa=float(nominal_pressure_kpa),
            local_pressure_kpa=float(local_pressure_kpa),
            carrier_freq_hz=float(carrier_freq_hz),
            prf_hz=float(prf_hz),
            duty_cycle=float(duty_cycle),
            burst_duration_ms=float(burst_duration_ms),
            sonication_duration_ms=float(sonication_duration_ms),
            delta_rate_hz=0.0,
            equivalent_current_pA=0.0,
            ca_proxy=0.05,
            M_TRPC6=0.0,
            M_Piezo=0.0,
            I_KCa_AHP_pA=0.0,
            I_Ca_T_rebound_pA=0.0,
            adaptation_index=1.0,
            rebound_index=1.0,
            polarity_label="stress-only",
            lookup_status="out_of_range_rejected",
            lookup_extrapolation_used=False,
            surrogate_units_note="Rejected because requested parameter is outside first-pass lookup grid.",
        )

    p_scale = clip(float(local_pressure_kpa) / 100.0, 0.0, 2.0)
    mid = mid_window_strength(prf_hz, duty_cycle)
    low = low_window_strength(prf_hz, duty_cycle)
    stress = stress_drive(local_pressure_kpa, prf_hz, duty_cycle, sonication_duration_ms)
    M_TRPC6 = clip(p_scale * (0.18 + 0.90 * mid + 0.28 * low + 0.40 * stress), 0.0, 2.0)
    M_Piezo = clip(p_scale * (0.30 * low + 0.18 * mid + 0.18 * stress), 0.0, 1.2)
    ca_proxy = clip(0.05 + 0.18 * M_TRPC6 + 0.035 * M_Piezo + 0.06 * stress, 0.0, 1.5)

    if cell_type == "DN_E":
        ahp = compute_kca_ahp(ca_proxy, max_abs_pA=45.0)
        i_cat = clip(12.0 * p_scale * stress + 6.0 * p_scale * (float(duty_cycle) >= 0.50), 0.0, 48.0)
        if stress >= 0.95:
            current = 24.0 * p_scale * stress + 0.45 * i_cat
            label = "DN_E-facilitatory"
        elif mid >= 0.24:
            current = ahp * (0.65 + 0.70 * mid) + 9.0 * M_Piezo
            label = "DN_E-suppressive"
        elif low >= 0.30:
            current = -13.0 * p_scale * low + 5.0 * M_Piezo
            label = "DN_E-suppressive"
        else:
            current = 12.0 * p_scale * (0.25 + stress)
            label = "DN_E-facilitatory"
        delta_rate = 0.145 * current
    else:
        is_no = cell_type == "DN_I_NO"
        ahp = compute_kca_ahp(ca_proxy, max_abs_pA=18.0 if is_no else 25.0)
        i_cat = clip((5.0 if is_no else 3.0) * p_scale * stress, 0.0, 20.0 if is_no else 16.0)
        local_gain = 0.70 if is_no else 1.0
        if stress >= 0.95:
            current = -36.0 * p_scale * stress * local_gain + 0.15 * ahp
            label = "DN_I-suppressive"
        elif mid >= 0.20:
            current = (38.0 * p_scale * mid + 13.0 * M_Piezo) * local_gain
            label = "DN_I-facilitatory"
        elif low >= 0.25:
            current = (26.0 * p_scale * low + 8.0 * M_Piezo) * local_gain
            label = "DN_I-facilitatory"
        else:
            current = -10.0 * p_scale * (0.25 + stress) * local_gain
            label = "DN_I-suppressive"
        delta_rate = (0.125 if is_no else 0.175) * current

    adaptation = clip(0.02 + 0.18 * ca_proxy + 0.55 * stress + 0.10 * max(0.0, duty_cycle - 0.50), 0.0, 1.8)
    rebound = clip(0.02 + 0.72 * stress + 0.12 * max(0.0, duty_cycle - 0.50), 0.0, 1.8)
    if label in {"DN_E-suppressive", "DN_I-facilitatory"} and stress < 0.30:
        rebound = min(rebound, 0.05)
        adaptation = min(adaptation, 0.16)

    return CellTypeResponse(
        cell_type=cell_type,
        pysonic_class_name=pysonic_name,
        source_lookup=source,
        nominal_pressure_kpa=float(nominal_pressure_kpa),
        local_pressure_kpa=float(local_pressure_kpa),
        carrier_freq_hz=float(carrier_freq_hz),
        prf_hz=float(prf_hz),
        duty_cycle=float(duty_cycle),
        burst_duration_ms=float(burst_duration_ms),
        sonication_duration_ms=float(sonication_duration_ms),
        delta_rate_hz=float(delta_rate),
        equivalent_current_pA=float(current),
        ca_proxy=float(ca_proxy),
        M_TRPC6=float(M_TRPC6),
        M_Piezo=float(M_Piezo),
        I_KCa_AHP_pA=float(ahp),
        I_Ca_T_rebound_pA=float(i_cat),
        adaptation_index=float(adaptation),
        rebound_index=float(rebound),
        polarity_label=label,
        lookup_status="source_class_parameterized_surrogate",
        lookup_extrapolation_used=False,
        surrogate_units_note=(
            "PySONIC DCN class anchored surrogate; Ca/M_TRPC6/M_Piezo are dimensionless "
            "mechanistic proxies, not measured concentrations or channel open probabilities."
        ),
    )


def build_response_lookup_rows(
    dose_by_pressure: dict[float, dict[str, AcousticDose]],
    *,
    cell_type: str,
) -> list[CellTypeResponse]:
    rows: list[CellTypeResponse] = []
    for pressure in PRESSURE_GRID_KPA:
        if cell_type == "DN_E":
            population = "DN_E"
        elif cell_type == "DN_I_NO":
            population = "DN_I_NO"
        elif cell_type == "DN_I_local":
            population = "DN_I_local"
        else:
            population = "DN_I"
        local_pressure = dose_by_pressure[pressure][population].local_pressure_kpa
        for prf in PRF_GRID_HZ:
            for duty in DUTY_GRID:
                for duration in DURATION_GRID_MS:
                    rows.append(
                        build_cell_response(
                            cell_type=cell_type,
                            nominal_pressure_kpa=pressure,
                            local_pressure_kpa=local_pressure,
                            prf_hz=prf,
                            duty_cycle=duty,
                            burst_duration_ms=1000.0 / prf,
                            sonication_duration_ms=duration,
                        )
                    )
    return rows


def combine_responses(
    params: UltrasoundParams,
    dn_e: CellTypeResponse,
    dn_i_local: CellTypeResponse,
    dn_i_no: CellTypeResponse,
    dose: AcousticDose,
    *,
    config: CalibrationConfig,
) -> CombinedAdapter:
    condition = params.condition
    if condition == "DN_E-only direct":
        e_current = dn_e.equivalent_current_pA
        i_local_current = 0.0
        i_no_current = 0.0
    elif condition == "DN_I_local-only direct":
        e_current = 0.0
        i_local_current = dn_i_local.equivalent_current_pA
        i_no_current = 0.0
    elif condition == "DN_I_NO-only direct":
        e_current = 0.0
        i_local_current = 0.0
        i_no_current = dn_i_no.equivalent_current_pA
    elif condition == "DN_I-only direct":
        e_current = 0.0
        i_local_current = dn_i_local.equivalent_current_pA
        i_no_current = dn_i_no.equivalent_current_pA
    elif condition == "DN_E/DN_I mixed":
        e_current = dn_e.equivalent_current_pA
        i_local_current = dn_i_local.equivalent_current_pA
        i_no_current = dn_i_no.equivalent_current_pA
    elif condition in CONTROL_CONDITIONS:
        e_current = 0.0
        i_local_current = 0.0
        i_no_current = 0.0
    else:
        raise ValueError(f"Unsupported condition: {condition!r}")

    i_current = 0.70 * i_local_current + 0.30 * i_no_current
    stress = max(
        dn_e.rebound_index,
        dn_i_local.rebound_index,
        dn_i_no.rebound_index,
        dn_e.adaptation_index,
        dn_i_local.adaptation_index,
        dn_i_no.adaptation_index,
    )
    if condition == "sham/off-target":
        label = "no-tus"
    elif condition == "PC-only comparator":
        label = "no-tus"
    elif stress >= 0.95 or {dn_e.polarity_label, dn_i_local.polarity_label, dn_i_no.polarity_label} & {"DN_E-facilitatory", "DN_I-suppressive"}:
        if condition == "DN_E/DN_I mixed" and stress < 0.95 and dn_e.equivalent_current_pA < 0 < i_current:
            label = "mixed-beneficial"
        else:
            label = "stress-only" if stress >= 0.95 else "mixed-worsening"
    elif condition == "DN_E/DN_I mixed" and e_current < 0.0 and i_current > 0.0:
        label = "mixed-beneficial"
    elif condition == "DN_E-only direct" and e_current < 0.0:
        label = "DN_E-suppressive"
    elif condition in {"DN_I-only direct", "DN_I_local-only direct", "DN_I_NO-only direct"} and i_current > 0.0:
        label = "DN_I-facilitatory"
    else:
        label = "mixed-worsening"

    off_target_score = float(dose.off_target_pc_exposure / max(1e-9, dose.local_pressure_kpa))
    microzone_coupling = compute_microzone_proximity_coupling(config)
    return CombinedAdapter(
        scenario_id=scenario_id(params),
        condition=condition,
        nominal_pressure_kpa=float(params.nominal_pressure_kpa),
        local_pressure_kpa=float(dose.local_pressure_kpa),
        prf_hz=float(params.prf_hz),
        duty_cycle=float(params.duty_cycle),
        sonication_duration_ms=float(params.sonication_duration_ms),
        seed=int(params.seed),
        polarity_label=label,
        dn_e_current_pA=float(e_current),
        dn_i_current_pA=float(i_current),
        dn_i_local_current_pA=float(i_local_current),
        dn_i_no_current_pA=float(i_no_current),
        M_TRPC6_dn_e=dn_e.M_TRPC6 if e_current != 0.0 else 0.0,
        M_TRPC6_dn_i=0.70 * dn_i_local.M_TRPC6 + 0.30 * dn_i_no.M_TRPC6 if i_current != 0.0 else 0.0,
        M_TRPC6_dn_i_local=dn_i_local.M_TRPC6 if i_local_current != 0.0 else 0.0,
        M_TRPC6_dn_i_no=dn_i_no.M_TRPC6 if i_no_current != 0.0 else 0.0,
        M_Piezo_dn_e=dn_e.M_Piezo if e_current != 0.0 else 0.0,
        M_Piezo_dn_i=0.70 * dn_i_local.M_Piezo + 0.30 * dn_i_no.M_Piezo if i_current != 0.0 else 0.0,
        M_Piezo_dn_i_local=dn_i_local.M_Piezo if i_local_current != 0.0 else 0.0,
        M_Piezo_dn_i_no=dn_i_no.M_Piezo if i_no_current != 0.0 else 0.0,
        Ca_dn_e=dn_e.ca_proxy if e_current != 0.0 else 0.05,
        Ca_dn_i=0.70 * dn_i_local.ca_proxy + 0.30 * dn_i_no.ca_proxy if i_current != 0.0 else 0.05,
        Ca_dn_i_local=dn_i_local.ca_proxy if i_local_current != 0.0 else 0.05,
        Ca_dn_i_no=dn_i_no.ca_proxy if i_no_current != 0.0 else 0.05,
        I_KCa_AHP_dn_e_pA=dn_e.I_KCa_AHP_pA if e_current != 0.0 else 0.0,
        I_KCa_AHP_dn_i_pA=0.70 * dn_i_local.I_KCa_AHP_pA + 0.30 * dn_i_no.I_KCa_AHP_pA if i_current != 0.0 else 0.0,
        I_KCa_AHP_dn_i_local_pA=dn_i_local.I_KCa_AHP_pA if i_local_current != 0.0 else 0.0,
        I_KCa_AHP_dn_i_no_pA=dn_i_no.I_KCa_AHP_pA if i_no_current != 0.0 else 0.0,
        I_Ca_T_rebound_dn_e_pA=dn_e.I_Ca_T_rebound_pA if e_current != 0.0 else 0.0,
        I_Ca_T_rebound_dn_i_pA=0.70 * dn_i_local.I_Ca_T_rebound_pA + 0.30 * dn_i_no.I_Ca_T_rebound_pA if i_current != 0.0 else 0.0,
        I_Ca_T_rebound_dn_i_local_pA=dn_i_local.I_Ca_T_rebound_pA if i_local_current != 0.0 else 0.0,
        I_Ca_T_rebound_dn_i_no_pA=dn_i_no.I_Ca_T_rebound_pA if i_no_current != 0.0 else 0.0,
        adaptation_index=max(
            dn_e.adaptation_index if e_current != 0.0 else 0.0,
            dn_i_local.adaptation_index if i_local_current != 0.0 else 0.0,
            dn_i_no.adaptation_index if i_no_current != 0.0 else 0.0,
        ),
        rebound_index=max(
            dn_e.rebound_index if e_current != 0.0 else 0.0,
            dn_i_local.rebound_index if i_local_current != 0.0 else 0.0,
            dn_i_no.rebound_index if i_no_current != 0.0 else 0.0,
        ),
        microzone_proximity_coupling=microzone_coupling,
        dn_i_no_feedback_proxy=0.0,
        off_target_score=off_target_score,
        off_target_pass=off_target_score <= config.max_off_target_score,
        pressure_boundary="local pressure from demo pressure_volume synthetic target mask; not full skull propagation",
        mechanism_boundary=(
            "DN_I split into DN_I_local and DN_I_NO; DN local coupling uses reduced "
            "microzone/proximity weights. TRPC6/Piezo/Ca/KCa/T-type states remain surrogates."
        ),
    )


def _state_baseline(config: CalibrationConfig, network_state: str) -> PopulationState:
    if network_state == "SCA":
        return config.sca
    if network_state == "SCA_DN_I_normal":
        return config.sca_dn_i_normal
    if network_state == "SCA_DN_I_low":
        return config.sca_dn_i_low
    if network_state == "Normal":
        return config.normal
    raise ValueError(f"Unsupported network_state={network_state!r}")


def _state_gain(config: CalibrationConfig, network_state: str) -> float:
    return config.sca_state_response_gain if network_state in SCA_NETWORK_STATES else config.normal_state_response_gain


def split_dn_i_state(state: PopulationState) -> tuple[float, float]:
    local = state.dn_i_local_hz
    no = state.dn_i_no_hz
    if local is None or no is None:
        local = 0.70 * state.dn_i_hz
        no = 0.30 * state.dn_i_hz
    return float(local), float(no)


def compute_microzone_proximity_coupling(config: CalibrationConfig) -> float:
    neighbor_distance_um = 450.0
    distal_distance_um = 900.0
    neighbor = math.exp(-neighbor_distance_um / max(1e-9, config.proximity_length_constant_um))
    distal = math.exp(-distal_distance_um / max(1e-9, config.proximity_length_constant_um))
    return clip(
        config.microzone_same_zone_weight
        + config.microzone_neighbor_weight * neighbor
        + config.proximity_distance_weight * distal,
        0.10,
        1.20,
    )


def build_microzone_connection_table(config: CalibrationConfig) -> list[MicrozoneConnection]:
    """Construct an explicit local connectivity table for the reduced DN branch."""
    coupling = compute_microzone_proximity_coupling(config)
    zone_weight = config.microzone_same_zone_weight
    neighbor_weight = config.microzone_neighbor_weight
    distal_weight = config.proximity_distance_weight
    specs = [
        (
            "DN_E",
            "DN_I_local",
            "excitatory",
            "local inhibitory neuron",
            "reduced E->I collateral",
            "microzone + distance/proximity",
            0.0,
            "same-zone",
            zone_weight,
            config.dn_e_to_dn_i_local_excitation,
            True,
            True,
            False,
        ),
        (
            "DN_E",
            "DN_I_NO",
            "excitatory",
            "nucleo-olivary proxy",
            "reduced E->NO collateral",
            "microzone + distance/proximity",
            420.0,
            "neighbor/proximal",
            0.70 * neighbor_weight + 0.30 * distal_weight,
            config.dn_e_to_dn_i_no_excitation,
            False,
            False,
            True,
        ),
        (
            "DN_I_local",
            "DN_E",
            "inhibitory",
            "dentate output neuron",
            "local inhibitory gate",
            "microzone + distance/proximity",
            0.0,
            "same-zone",
            zone_weight,
            -config.dn_i_local_to_dn_e_inhibition,
            True,
            True,
            False,
        ),
        (
            "DN_I_NO",
            "IO",
            "inhibitory",
            "inferior olive proxy",
            "nucleo-olivary feedback",
            "microzone + distance/proximity",
            900.0,
            "distal/proximal",
            distal_weight,
            -config.dn_i_no_guardrail_hz / 10.0,
            False,
            False,
            True,
        ),
        (
            "DN_I_local",
            "DN_I_local",
            "inhibitory",
            "local inhibitory neuron",
            "local recurrent inhibition",
            "bounded local recurrent",
            0.0,
            "same-zone",
            zone_weight,
            -config.dn_i_local_recurrent_inhibition,
            True,
            True,
            False,
        ),
        (
            "DN_E",
            "DN_E",
            "excitatory",
            "dentate output neuron",
            "recurrent collateral proxy",
            "bounded local recurrent",
            0.0,
            "same-zone",
            0.15,
            config.dn_e_recurrent_gain,
            True,
            True,
            False,
        ),
    ]
    rows: list[MicrozoneConnection] = []
    for source, target, source_role, target_role, synapse, rule, dist, relation, prox_weight, base_gain, on_e, on_i_local, on_i_no in specs:
        rows.append(
            MicrozoneConnection(
                source_population=source,
                target_population=target,
                source_role=source_role,
                target_role=target_role,
                synapse_or_mechanism=synapse,
                connection_rule=rule,
                microzone_relation=relation,
                centroid_distance_um=float(dist),
                proximity_kernel="exp(-distance/length_constant)",
                proximity_weight=float(prox_weight),
                zone_weight=float(zone_weight if relation == "same-zone" else (neighbor_weight if relation == "neighbor/proximal" else distal_weight)),
                effective_coupling=float(coupling if relation == "same-zone" else clip(prox_weight, 0.0, 1.0)),
                signed_base_gain=float(base_gain),
                signed_effective_gain=float(base_gain * (coupling if relation == "same-zone" else clip(prox_weight, 0.0, 1.0))),
                acts_on_dn_e_rate=bool(on_e),
                acts_on_dn_i_local_rate=bool(on_i_local),
                acts_on_dn_i_no_rate=bool(on_i_no),
                boundary_note=(
                    "Exploratory reduced connectivity table; captures microzone/proximity "
                    "constraint rather than full anatomical connectome."
                ),
            )
        )
    return rows


def _distance_to_normal(config: CalibrationConfig, dn_e: float, dn_i: float) -> float:
    return math.sqrt((dn_e - config.normal.dn_e_hz) ** 2 + 0.65 * (dn_i - config.normal.dn_i_hz) ** 2)


def simulate_network(
    adapter: CombinedAdapter,
    *,
    network_state: str,
    stimulation: str,
    config: CalibrationConfig,
    record_timeseries: bool = False,
) -> tuple[NetworkResult, list[dict[str, Any]]]:
    baseline = _state_baseline(config, network_state)
    state_seed_offset = {
        "SCA": 0,
        "SCA_DN_I_normal": 310000,
        "SCA_DN_I_low": 620000,
        "Normal": 100000,
    }[network_state]
    rng = random.Random(int(adapter.seed) + state_seed_offset + (0 if stimulation == "TUS" else 200000))
    dt_ms = DEFAULT_DT_MS
    total_ms = adapter.sonication_duration_ms + POST_STIM_DURATION_MS
    n_steps = int(round(total_ms / dt_ms)) + 1
    gain = _state_gain(config, network_state)
    if stimulation != "TUS":
        gain = 0.0
    if adapter.condition in CONTROL_CONDITIONS:
        gain = 0.0

    baseline_dn_i_local, baseline_dn_i_no = split_dn_i_state(baseline)
    dn_e = float(baseline.dn_e_hz)
    dn_i_local = float(baseline_dn_i_local)
    dn_i_no = float(baseline_dn_i_no)
    dn_i = dn_i_local + dn_i_no
    ca_e = 0.05
    ca_i_local = 0.05
    ca_i_no = 0.05
    adap_e = 0.0
    adap_i_local = 0.0
    adap_i_no = 0.0
    rebound_state_e = 0.0
    rebound_state_i_local = 0.0
    rebound_state_i_no = 0.0
    e_ttype_post = 0.0
    i_local_ttype_post = 0.0
    i_no_ttype_post = 0.0
    trace: list[dict[str, Any]] = []

    for step in range(n_steps):
        t_ms = float(step) * dt_ms
        stim_on = t_ms <= adapter.sonication_duration_ms and stimulation == "TUS" and adapter.condition not in CONTROL_CONDITIONS
        e_ttype_post = 0.0
        i_local_ttype_post = 0.0
        i_no_ttype_post = 0.0
        if step > 0:
            noise_e = rng.gauss(0.0, config.baseline_noise_hz)
            noise_i_local = rng.gauss(0.0, config.baseline_noise_hz)
            noise_i_no = rng.gauss(0.0, config.baseline_noise_hz * 0.75)
            if stim_on:
                target_ca_e = 0.05 + gain * (0.20 * adapter.M_TRPC6_dn_e + 0.04 * adapter.M_Piezo_dn_e)
                target_ca_i_local = 0.05 + gain * (0.20 * adapter.M_TRPC6_dn_i_local + 0.04 * adapter.M_Piezo_dn_i_local)
                target_ca_i_no = 0.05 + gain * (0.18 * adapter.M_TRPC6_dn_i_no + 0.035 * adapter.M_Piezo_dn_i_no)
                ca_e += (dt_ms / 110.0) * (target_ca_e - ca_e)
                ca_i_local += (dt_ms / 120.0) * (target_ca_i_local - ca_i_local)
                ca_i_no += (dt_ms / 150.0) * (target_ca_i_no - ca_i_no)
                adap_e += (dt_ms / 140.0) * (gain * adapter.adaptation_index - adap_e)
                adap_i_local += (dt_ms / 150.0) * (gain * adapter.adaptation_index - adap_i_local)
                adap_i_no += (dt_ms / 170.0) * (gain * adapter.adaptation_index - adap_i_no)
                rebound_state_e += (dt_ms / 120.0) * (gain * adapter.rebound_index - rebound_state_e)
                rebound_state_i_local += (dt_ms / 130.0) * (gain * adapter.rebound_index - rebound_state_i_local)
                rebound_state_i_no += (dt_ms / 160.0) * (gain * adapter.rebound_index - rebound_state_i_no)
                e_current = gain * adapter.dn_e_current_pA
                i_local_current = gain * adapter.dn_i_local_current_pA
                i_no_current = gain * adapter.dn_i_no_current_pA
            else:
                ca_e += (dt_ms / 250.0) * (0.05 - ca_e)
                ca_i_local += (dt_ms / 260.0) * (0.05 - ca_i_local)
                ca_i_no += (dt_ms / 300.0) * (0.05 - ca_i_no)
                adap_e += (dt_ms / 180.0) * (0.0 - adap_e)
                adap_i_local += (dt_ms / 190.0) * (0.0 - adap_i_local)
                adap_i_no += (dt_ms / 210.0) * (0.0 - adap_i_no)
                e_ttype_post = gain * adapter.I_Ca_T_rebound_dn_e_pA * rebound_state_e
                i_local_ttype_post = gain * adapter.I_Ca_T_rebound_dn_i_local_pA * rebound_state_i_local
                i_no_ttype_post = gain * adapter.I_Ca_T_rebound_dn_i_no_pA * rebound_state_i_no
                rebound_state_e += (dt_ms / 170.0) * (0.0 - rebound_state_e)
                rebound_state_i_local += (dt_ms / 180.0) * (0.0 - rebound_state_i_local)
                rebound_state_i_no += (dt_ms / 210.0) * (0.0 - rebound_state_i_no)
                e_current = e_ttype_post
                i_local_current = i_local_ttype_post
                i_no_current = i_no_ttype_post

            microzone = adapter.microzone_proximity_coupling
            target_i_local = (
                baseline_dn_i_local
                + config.dn_i_local_current_to_hz * i_local_current
                + microzone * config.dn_e_to_dn_i_local_excitation * (dn_e - baseline.dn_e_hz)
                - config.dn_i_local_recurrent_inhibition * (dn_i_local - baseline_dn_i_local)
                - 1.2 * adap_i_local
                + noise_i_local
            )
            target_i_no = (
                baseline_dn_i_no
                + config.dn_i_no_current_to_hz * i_no_current
                + 0.55 * microzone * config.dn_e_to_dn_i_no_excitation * (dn_e - baseline.dn_e_hz)
                - 0.75 * adap_i_no
                + noise_i_no
            )
            target_e = (
                baseline.dn_e_hz
                + config.dn_e_current_to_hz * e_current
                - microzone * config.dn_i_local_to_dn_e_inhibition * (dn_i_local - baseline_dn_i_local)
                + config.dn_e_recurrent_gain * (dn_e - baseline.dn_e_hz)
                + 0.04 * max(0.0, e_ttype_post)
                - 0.8 * max(0.0, -adapter.I_KCa_AHP_dn_e_pA) * 0.01 * ca_e * gain
                + noise_e
            )
            dn_i_local = clip(
                dn_i_local + (dt_ms / config.dn_i_local_tau_ms) * (target_i_local - dn_i_local),
                0.0,
                150.0,
            )
            dn_i_no = clip(
                dn_i_no + (dt_ms / config.dn_i_no_tau_ms) * (target_i_no - dn_i_no),
                0.0,
                80.0,
            )
            dn_i = dn_i_local + dn_i_no
            dn_e = clip(dn_e + (dt_ms / config.dn_e_tau_ms) * (target_e - dn_e), 0.0, 220.0)

        if record_timeseries:
            trace.append(
                {
                    "scenario_id": adapter.scenario_id,
                    "condition": adapter.condition,
                    "network_state": network_state,
                    "stimulation": stimulation,
                    "time_ms": t_ms,
                    "stim_on": stim_on,
                    "dn_e_hz": round(dn_e, 6),
                    "dn_i_hz": round(dn_i, 6),
                    "dn_i_local_hz": round(dn_i_local, 6),
                    "dn_i_no_hz": round(dn_i_no, 6),
                    "M_TRPC6_dn_e": round(adapter.M_TRPC6_dn_e * gain if stim_on else 0.0, 6),
                    "M_TRPC6_dn_i_local": round(adapter.M_TRPC6_dn_i_local * gain if stim_on else 0.0, 6),
                    "M_TRPC6_dn_i_no": round(adapter.M_TRPC6_dn_i_no * gain if stim_on else 0.0, 6),
                    "M_Piezo_dn_e": round(adapter.M_Piezo_dn_e * gain if stim_on else 0.0, 6),
                    "Ca_dn_e": round(ca_e, 6),
                    "Ca_dn_i": round(0.70 * ca_i_local + 0.30 * ca_i_no, 6),
                    "Ca_dn_i_local": round(ca_i_local, 6),
                    "Ca_dn_i_no": round(ca_i_no, 6),
                    "I_KCa_AHP_dn_e_pA": round(adapter.I_KCa_AHP_dn_e_pA * gain if stim_on else 0.0, 6),
                    "I_Ca_T_rebound_dn_e_pA": round(e_ttype_post if not stim_on else 0.0, 6),
                    "I_Ca_T_rebound_dn_i_local_pA": round(i_local_ttype_post if not stim_on else 0.0, 6),
                    "I_Ca_T_rebound_dn_i_no_pA": round(i_no_ttype_post if not stim_on else 0.0, 6),
                    "rebound_state_dn_e": round(rebound_state_e, 6),
                    "rebound_state_dn_i_local": round(rebound_state_i_local, 6),
                    "rebound_state_dn_i_no": round(rebound_state_i_no, 6),
                    "microzone_proximity_coupling": round(adapter.microzone_proximity_coupling, 6),
                    "dn_i_no_feedback_proxy": round(dn_i_no / max(0.5, baseline_dn_i_no), 6),
                    "polarity_label": adapter.polarity_label,
                }
            )

    if not record_timeseries:
        # Re-run a compact metrics trace without storing full rows.
        metric_result, metric_trace = simulate_network(
            adapter,
            network_state=network_state,
            stimulation=stimulation,
            config=config,
            record_timeseries=True,
        )
        return metric_result, []

    frame = trace
    stim_tail = [row for row in frame if row["stim_on"]]
    post_rows = [row for row in frame if not row["stim_on"]]
    stim_tail = stim_tail[max(0, int(len(stim_tail) * 0.80)) :] if stim_tail else frame[-10:]
    post_tail = post_rows[max(0, int(len(post_rows) * 0.80)) :] if post_rows else stim_tail
    dn_e_stim = float(np.mean([row["dn_e_hz"] for row in stim_tail]))
    dn_i_local_stim = float(np.mean([row["dn_i_local_hz"] for row in stim_tail]))
    dn_i_no_stim = float(np.mean([row["dn_i_no_hz"] for row in stim_tail]))
    dn_i_stim = dn_i_local_stim + dn_i_no_stim
    dn_e_post = float(np.mean([row["dn_e_hz"] for row in post_tail]))
    dn_i_local_post = float(np.mean([row["dn_i_local_hz"] for row in post_tail]))
    dn_i_no_post = float(np.mean([row["dn_i_no_hz"] for row in post_tail]))
    dn_i_post = dn_i_local_post + dn_i_no_post
    dn_e_peak_post = float(max([row["dn_e_hz"] for row in post_rows], default=dn_e_stim))

    burstiness = clip(
        0.30
        + 0.007 * max(0.0, dn_e_stim - config.normal.dn_e_hz)
        - 0.006 * max(0.0, dn_i_local_stim - baseline_dn_i_local)
        + 0.08 * adapter.adaptation_index
        + 0.10 * adapter.rebound_index,
        0.05,
        1.8,
    )
    if adapter.polarity_label == "mixed-beneficial":
        burstiness = min(burstiness, baseline.burstiness_proxy)
    rebound_proxy = clip(
        baseline.rebound_proxy + max(0.0, dn_e_peak_post - baseline.dn_e_hz) / 30.0 + 0.14 * adapter.rebound_index,
        0.0,
        2.0,
    )
    if adapter.polarity_label == "mixed-beneficial":
        rebound_proxy = min(rebound_proxy, baseline.rebound_proxy)

    sca_distance = _distance_to_normal(config, baseline.dn_e_hz, baseline.dn_i_hz)
    candidate_distance = _distance_to_normal(config, dn_e_stim, dn_i_stim)
    dn_i_no_feedback_proxy = dn_i_no_stim / max(0.5, baseline_dn_i_no)
    toward_normal = 1.0 - candidate_distance / max(1e-9, sca_distance)
    worsening = (
        max(0.0, -toward_normal)
        + max(0.0, rebound_proxy - baseline.rebound_proxy)
        + max(0.0, burstiness - baseline.burstiness_proxy)
        + max(0.0, config.dn_i_guardrail_hz - dn_i_stim) / config.dn_i_guardrail_hz
        + max(0.0, config.dn_i_local_guardrail_hz - dn_i_local_stim) / config.dn_i_local_guardrail_hz
        + 0.25 * max(0.0, config.dn_i_no_guardrail_hz - dn_i_no_stim) / config.dn_i_no_guardrail_hz
    )
    if network_state == "Normal":
        healthy_cost = _distance_to_normal(config, dn_e_stim, dn_i_stim) / 17.0
        healthy_cost += max(0.0, config.dn_e_lower_guardrail_hz - dn_e_stim) / 10.0
        healthy_cost += max(0.0, config.dn_i_guardrail_hz - dn_i_stim) / 10.0
        healthy_cost += max(0.0, config.dn_i_local_guardrail_hz - dn_i_local_stim) / 10.0
    else:
        healthy_cost = 0.0

    closer = candidate_distance < sca_distance
    meaningful = (dn_e_stim - baseline.dn_e_hz) <= -config.min_meaningful_dn_e_suppression_hz
    burst_ok = burstiness <= baseline.burstiness_proxy + 1e-9
    rebound_ok = rebound_proxy <= baseline.rebound_proxy + 1e-9
    dn_i_ok = dn_i_stim >= config.dn_i_guardrail_hz
    dn_i_local_ok = dn_i_local_stim >= config.dn_i_local_guardrail_hz
    dn_i_no_ok = dn_i_no_stim >= config.dn_i_no_guardrail_hz
    oversupp_ok = dn_e_stim >= config.dn_e_lower_guardrail_hz
    healthy_pass = healthy_cost <= config.max_healthy_cost_score
    is_sca_tus_candidate = (
        network_state in SCA_NETWORK_STATES
        and stimulation == "TUS"
        and adapter.condition in DIRECT_CONDITIONS
        and adapter.polarity_label in {"mixed-beneficial", "DN_E-suppressive", "DN_I-facilitatory"}
    )
    accepted = bool(
        is_sca_tus_candidate
        and closer
        and meaningful
        and burst_ok
        and rebound_ok
        and dn_i_ok
        and dn_i_local_ok
        and dn_i_no_ok
        and oversupp_ok
        and adapter.off_target_pass
    )
    reasons: list[str] = []
    if not is_sca_tus_candidate:
        reasons.append("not_sca_tus_dn_direct_candidate")
    if not closer:
        reasons.append("dn_e_not_closer_to_normal")
    if not meaningful:
        reasons.append("dn_e_suppression_too_weak")
    if not burst_ok:
        reasons.append("burstiness_increased")
    if not rebound_ok:
        reasons.append("rebound_increased")
    if not dn_i_ok:
        reasons.append("dn_i_guardrail_fail")
    if not dn_i_local_ok:
        reasons.append("dn_i_local_guardrail_fail")
    if not dn_i_no_ok:
        reasons.append("dn_i_no_guardrail_fail")
    if not oversupp_ok:
        reasons.append("dn_e_oversuppression")
    if not adapter.off_target_pass:
        reasons.append("off_target_score_fail")
    if adapter.polarity_label in {"mixed-worsening", "stress-only"}:
        reasons.append("negative_or_stress_window")
    if accepted:
        reasons = []

    result = NetworkResult(
        scenario_id=adapter.scenario_id,
        condition=adapter.condition,
        network_state=network_state,
        stimulation=stimulation,
        nominal_pressure_kpa=adapter.nominal_pressure_kpa,
        local_pressure_kpa=adapter.local_pressure_kpa,
        prf_hz=adapter.prf_hz,
        duty_cycle=adapter.duty_cycle,
        sonication_duration_ms=adapter.sonication_duration_ms,
        seed=adapter.seed,
        polarity_label=adapter.polarity_label,
        dn_e_stim_final_hz=dn_e_stim,
        dn_i_stim_final_hz=dn_i_stim,
        dn_i_local_stim_final_hz=dn_i_local_stim,
        dn_i_no_stim_final_hz=dn_i_no_stim,
        dn_e_post_final_hz=dn_e_post,
        dn_i_post_final_hz=dn_i_post,
        dn_i_local_post_final_hz=dn_i_local_post,
        dn_i_no_post_final_hz=dn_i_no_post,
        dn_e_peak_post_hz=dn_e_peak_post,
        dn_e_delta_from_state_baseline_hz=dn_e_stim - baseline.dn_e_hz,
        dn_i_delta_from_state_baseline_hz=dn_i_stim - baseline.dn_i_hz,
        dn_i_local_delta_from_state_baseline_hz=dn_i_local_stim - baseline_dn_i_local,
        dn_i_no_delta_from_state_baseline_hz=dn_i_no_stim - baseline_dn_i_no,
        dn_e_burstiness_proxy=burstiness,
        dn_e_rebound_proxy=rebound_proxy,
        dn_e_dn_i_balance=float(dn_e_stim / max(0.5, dn_i_stim)),
        dn_e_dn_i_local_balance=float(dn_e_stim / max(0.5, dn_i_local_stim)),
        dn_i_no_feedback_proxy=float(dn_i_no_feedback_proxy),
        microzone_proximity_coupling=float(adapter.microzone_proximity_coupling),
        toward_normal_score=toward_normal,
        worsening_score=worsening,
        healthy_cost_score=healthy_cost,
        off_target_score=adapter.off_target_score,
        dn_e_closer_to_normal_than_sca=bool(closer),
        dn_e_meaningfully_suppressed=bool(meaningful),
        burstiness_not_increased=bool(burst_ok),
        rebound_not_increased=bool(rebound_ok),
        dn_i_guardrail_pass=bool(dn_i_ok),
        dn_i_local_guardrail_pass=bool(dn_i_local_ok),
        dn_i_no_guardrail_pass=bool(dn_i_no_ok),
        dn_e_oversuppression_guardrail_pass=bool(oversupp_ok),
        healthy_cost_pass=bool(healthy_pass),
        off_target_pass=bool(adapter.off_target_pass),
        accepted_suppressive_window=accepted,
        rejected=not accepted,
        rejection_reasons=";".join(reasons),
        evidence_boundary=(
            "Mechanism-constrained DN direct modeling result; not therapy evidence, "
            "not full acoustic propagation, and not calibrated channel biophysics."
        ),
    )
    return result, trace


def build_scan_params(seed: int = DEFAULT_SEED) -> list[UltrasoundParams]:
    rows: list[UltrasoundParams] = []
    index = 0
    for condition in DIRECT_CONDITIONS:
        for pressure in PRESSURE_GRID_KPA:
            for prf in PRF_GRID_HZ:
                for duty in DUTY_GRID:
                    for duration in DURATION_GRID_MS:
                        rows.append(
                            UltrasoundParams(
                                nominal_pressure_kpa=pressure,
                                prf_hz=prf,
                                duty_cycle=duty,
                                sonication_duration_ms=duration,
                                condition=condition,
                                seed=int(seed) + index * 19,
                            )
                        )
                        index += 1
    for condition in CONTROL_CONDITIONS:
        rows.append(
            UltrasoundParams(
                nominal_pressure_kpa=100.0,
                prf_hz=700.0,
                duty_cycle=0.30,
                sonication_duration_ms=500.0,
                condition=condition,
                seed=int(seed) + index * 19,
            )
        )
        index += 1
    return rows


def selected_timeseries_ids(results: list[NetworkResult]) -> set[tuple[str, str, str]]:
    accepted = sorted(
        [r for r in results if r.accepted_suppressive_window and r.network_state == "SCA"],
        key=lambda r: (-r.toward_normal_score, r.healthy_cost_score),
    )
    negative = sorted(
        [r for r in results if r.network_state == "SCA" and r.polarity_label in {"stress-only", "mixed-worsening"}],
        key=lambda r: (-r.worsening_score, -r.dn_e_stim_final_hz),
    )
    selected: set[str] = set()
    selected.update(r.scenario_id for r in accepted[:2])
    selected.update(r.scenario_id for r in negative[:2])
    selected.add("dn_e_dn_i_mixed__p100__prf700__dc0p30__dur500")
    out: set[tuple[str, str, str]] = set()
    for sid in selected:
        for state in NETWORK_STATES:
            out.add((sid, state, "TUS"))
    return out


def _trajectory_hash(rows: list[dict[str, Any]]) -> str:
    text = json.dumps(rows, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run_calibration(
    *,
    seed: int = DEFAULT_SEED,
    config: CalibrationConfig | None = None,
) -> tuple[
    list[AcousticDose],
    list[MicrozoneConnection],
    list[CellTypeResponse],
    list[CellTypeResponse],
    list[CellTypeResponse],
    list[CellTypeResponse],
    list[CombinedAdapter],
    list[NetworkResult],
    list[dict[str, Any]],
]:
    cfg = config or CalibrationConfig()
    dose_rows, dose_by_pressure, _volume, _meta = build_acoustic_dose_rows()
    microzone_rows = build_microzone_connection_table(cfg)
    dn_e_lookup = build_response_lookup_rows(dose_by_pressure, cell_type="DN_E")
    dn_i_lookup = build_response_lookup_rows(dose_by_pressure, cell_type="DN_I")
    dn_i_local_lookup = build_response_lookup_rows(dose_by_pressure, cell_type="DN_I_local")
    dn_i_no_lookup = build_response_lookup_rows(dose_by_pressure, cell_type="DN_I_NO")
    by_key_e = {(r.nominal_pressure_kpa, r.prf_hz, r.duty_cycle, r.sonication_duration_ms): r for r in dn_e_lookup}
    by_key_i_local = {(r.nominal_pressure_kpa, r.prf_hz, r.duty_cycle, r.sonication_duration_ms): r for r in dn_i_local_lookup}
    by_key_i_no = {(r.nominal_pressure_kpa, r.prf_hz, r.duty_cycle, r.sonication_duration_ms): r for r in dn_i_no_lookup}
    adapters: list[CombinedAdapter] = []
    for params in build_scan_params(seed=seed):
        if params.condition in CONTROL_CONDITIONS:
            e_resp = by_key_e[(100.0, 700.0, 0.30, 500.0)]
            i_local_resp = by_key_i_local[(100.0, 700.0, 0.30, 500.0)]
            i_no_resp = by_key_i_no[(100.0, 700.0, 0.30, 500.0)]
            dose = dose_by_pressure[100.0]["DN_E"]
        else:
            key = (params.nominal_pressure_kpa, params.prf_hz, params.duty_cycle, params.sonication_duration_ms)
            e_resp = by_key_e[key]
            i_local_resp = by_key_i_local[key]
            i_no_resp = by_key_i_no[key]
            dose = dose_by_pressure[params.nominal_pressure_kpa]["DN_E"]
        adapters.append(combine_responses(params, e_resp, i_local_resp, i_no_resp, dose, config=cfg))

    results: list[NetworkResult] = []
    all_traces: list[dict[str, Any]] = []
    # First pass metrics without storing all traces.
    for adapter in adapters:
        for network_state in NETWORK_STATES:
            result, _trace = simulate_network(
                adapter,
                network_state=network_state,
                stimulation="TUS",
                config=cfg,
                record_timeseries=False,
            )
            results.append(result)
        # Add paired sham baselines only for a compact control set to avoid
        # inflating output rows while preserving explicit SCA/Normal sham data.
        if adapter.condition == "DN_E/DN_I mixed" and adapter.nominal_pressure_kpa == 100.0 and adapter.prf_hz == 700.0 and adapter.duty_cycle == 0.30 and adapter.sonication_duration_ms == 500.0:
            for network_state in NETWORK_STATES:
                result, _trace = simulate_network(
                    adapter,
                    network_state=network_state,
                    stimulation="sham",
                    config=cfg,
                    record_timeseries=False,
                )
                results.append(result)

    selected = selected_timeseries_ids(results)
    for adapter in adapters:
        for network_state in NETWORK_STATES:
            key = (adapter.scenario_id, network_state, "TUS")
            if key in selected:
                _result, trace = simulate_network(
                    adapter,
                    network_state=network_state,
                    stimulation="TUS",
                    config=cfg,
                    record_timeseries=True,
                )
                all_traces.extend(trace)
    return (
        dose_rows,
        microzone_rows,
        dn_e_lookup,
        dn_i_lookup,
        dn_i_local_lookup,
        dn_i_no_lookup,
        adapters,
        results,
        all_traces,
    )


def build_healthy_cost_summary(results: list[NetworkResult], *, config: CalibrationConfig) -> list[dict[str, Any]]:
    by_scenario: dict[str, dict[str, NetworkResult]] = {}
    for row in results:
        if row.stimulation != "TUS":
            continue
        by_scenario.setdefault(row.scenario_id, {})[row.network_state] = row
    rows: list[dict[str, Any]] = []
    for sid, pair in sorted(by_scenario.items()):
        if "Normal" not in pair or not all(state in pair for state in SCA_NETWORK_STATES):
            continue
        sca = pair["SCA"]
        normal = pair["Normal"]
        sca_variants = [pair[state] for state in SCA_NETWORK_STATES]
        robust_sca_gate = all(row.accepted_suppressive_window for row in sca_variants)
        full_gate = bool(
            robust_sca_gate
            and normal.healthy_cost_pass
            and normal.dn_i_guardrail_pass
            and normal.dn_e_oversuppression_guardrail_pass
        )
        variant_min_toward = min(row.toward_normal_score for row in sca_variants)
        variant_max_worsening = max(row.worsening_score for row in sca_variants)
        variant_min_dn_i = min(row.dn_i_stim_final_hz for row in sca_variants)
        variant_min_dn_i_local = min(row.dn_i_local_stim_final_hz for row in sca_variants)
        variant_min_dn_i_no = min(row.dn_i_no_stim_final_hz for row in sca_variants)
        rows.append(
            {
                "scenario_id": sid,
                "condition": sca.condition,
                "nominal_pressure_kpa": sca.nominal_pressure_kpa,
                "local_pressure_kpa": sca.local_pressure_kpa,
                "prf_hz": sca.prf_hz,
                "duty_cycle": sca.duty_cycle,
                "sonication_duration_ms": sca.sonication_duration_ms,
                "polarity_label": sca.polarity_label,
                "sca_dn_e_stim_final_hz": sca.dn_e_stim_final_hz,
                "sca_dn_i_stim_final_hz": sca.dn_i_stim_final_hz,
                "sca_dn_i_local_stim_final_hz": sca.dn_i_local_stim_final_hz,
                "sca_dn_i_no_stim_final_hz": sca.dn_i_no_stim_final_hz,
                "sca_dn_i_normal_dn_e_stim_final_hz": pair["SCA_DN_I_normal"].dn_e_stim_final_hz,
                "sca_dn_i_normal_dn_i_stim_final_hz": pair["SCA_DN_I_normal"].dn_i_stim_final_hz,
                "sca_dn_i_normal_dn_i_local_stim_final_hz": pair["SCA_DN_I_normal"].dn_i_local_stim_final_hz,
                "sca_dn_i_normal_dn_i_no_stim_final_hz": pair["SCA_DN_I_normal"].dn_i_no_stim_final_hz,
                "sca_dn_i_low_dn_e_stim_final_hz": pair["SCA_DN_I_low"].dn_e_stim_final_hz,
                "sca_dn_i_low_dn_i_stim_final_hz": pair["SCA_DN_I_low"].dn_i_stim_final_hz,
                "sca_dn_i_low_dn_i_local_stim_final_hz": pair["SCA_DN_I_low"].dn_i_local_stim_final_hz,
                "sca_dn_i_low_dn_i_no_stim_final_hz": pair["SCA_DN_I_low"].dn_i_no_stim_final_hz,
                "normal_dn_e_stim_final_hz": normal.dn_e_stim_final_hz,
                "normal_dn_i_stim_final_hz": normal.dn_i_stim_final_hz,
                "normal_dn_i_local_stim_final_hz": normal.dn_i_local_stim_final_hz,
                "normal_dn_i_no_stim_final_hz": normal.dn_i_no_stim_final_hz,
                "sca_toward_normal_score": sca.toward_normal_score,
                "sca_worsening_score": sca.worsening_score,
                "sca_dn_i_normal_toward_normal_score": pair["SCA_DN_I_normal"].toward_normal_score,
                "sca_dn_i_low_toward_normal_score": pair["SCA_DN_I_low"].toward_normal_score,
                "sca_variant_min_toward_normal_score": variant_min_toward,
                "sca_variant_max_worsening_score": variant_max_worsening,
                "sca_variant_min_dn_i_stim_final_hz": variant_min_dn_i,
                "sca_variant_min_dn_i_local_stim_final_hz": variant_min_dn_i_local,
                "sca_variant_min_dn_i_no_stim_final_hz": variant_min_dn_i_no,
                "sca_robust_baseline_pass": robust_sca_gate,
                "normal_healthy_cost_score": normal.healthy_cost_score,
                "healthy_cost_pass": normal.healthy_cost_pass,
                "off_target_pass": sca.off_target_pass,
                "full_gate_pass": full_gate,
                "sca_rejection_reasons": sca.rejection_reasons,
                "sca_dn_i_normal_rejection_reasons": pair["SCA_DN_I_normal"].rejection_reasons,
                "sca_dn_i_low_rejection_reasons": pair["SCA_DN_I_low"].rejection_reasons,
            }
        )
    return rows


def summarize_gates(
    results: list[NetworkResult],
    healthy_rows: list[dict[str, Any]],
    *,
    config: CalibrationConfig,
    seed: int,
) -> dict[str, Any]:
    sca_tus = [r for r in results if r.network_state in SCA_NETWORK_STATES and r.stimulation == "TUS"]
    sca_primary_tus = [r for r in results if r.network_state == "SCA" and r.stimulation == "TUS"]
    normal_tus = [r for r in results if r.network_state == "Normal" and r.stimulation == "TUS"]
    full_pass = [row for row in healthy_rows if row["full_gate_pass"]]
    negative = [r for r in sca_primary_tus if r.polarity_label in {"stress-only", "mixed-worsening"}]
    accepted_sca = [r for r in sca_primary_tus if r.accepted_suppressive_window]
    variant_accept_counts = {
        SCA_VARIANT_LABELS[state]: len(
            [r for r in results if r.network_state == state and r.stimulation == "TUS" and r.accepted_suppressive_window]
        )
        for state in SCA_NETWORK_STATES
    }
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "mechanism-constrained construction result; not treatment efficacy",
        "acoustic_boundary": "demo local pressure map and synthetic DN/off-target masks; not full skull propagation",
        "channel_boundary": "TRPC6/Piezo/Ca/KCa/T-type are surrogate states unless independently calibrated",
        "normal_reference": asdict(config.normal),
        "sca_reference": asdict(config.sca),
        "sca_dn_i_baseline_variants": {
            "SCA_DN_I_high": asdict(config.sca),
            "SCA_DN_I_normal": asdict(config.sca_dn_i_normal),
            "SCA_DN_I_low": asdict(config.sca_dn_i_low),
        },
        "sca_dn_i_high_is_primary_reference": True,
        "full_gate_requires_all_sca_dn_i_variants": True,
        "sca_variant_accept_counts": variant_accept_counts,
        "sca_tus_rows": len(sca_tus),
        "sca_primary_tus_rows": len(sca_primary_tus),
        "normal_tus_rows": len(normal_tus),
        "sca_gate_accepted_count": len(accepted_sca),
        "full_gate_accepted_count": len(full_pass),
        "negative_or_stress_count": len(negative),
        "bidirectional_result_present": bool(full_pass and negative),
        "normal_tus_healthy_cost_required": True,
        "pc_direct_tus_gain": config.pc_direct_tus_gain,
        "accepted_full_gate_windows": full_pass[:20],
        "negative_examples": [
            {
                "scenario_id": r.scenario_id,
                "condition": r.condition,
                "nominal_pressure_kpa": r.nominal_pressure_kpa,
                "prf_hz": r.prf_hz,
                "duty_cycle": r.duty_cycle,
                "sonication_duration_ms": r.sonication_duration_ms,
                "polarity_label": r.polarity_label,
                "dn_e_stim_final_hz": r.dn_e_stim_final_hz,
                "dn_i_stim_final_hz": r.dn_i_stim_final_hz,
                "dn_i_local_stim_final_hz": r.dn_i_local_stim_final_hz,
                "dn_i_no_stim_final_hz": r.dn_i_no_stim_final_hz,
                "worsening_score": r.worsening_score,
                "rejection_reasons": r.rejection_reasons,
            }
            for r in sorted(negative, key=lambda item: (-item.worsening_score, -item.dn_e_stim_final_hz))[:20]
        ],
    }


def build_seed_regression_rows(config: CalibrationConfig, *, seed: int) -> list[dict[str, Any]]:
    dose_rows, dose_by_pressure, _volume, _meta = build_acoustic_dose_rows()
    params = UltrasoundParams(
        nominal_pressure_kpa=100.0,
        prf_hz=700.0,
        duty_cycle=0.30,
        sonication_duration_ms=500.0,
        condition="DN_E/DN_I mixed",
        seed=seed,
    )
    dose = dose_by_pressure[100.0]["DN_E"]
    e = build_cell_response(
        cell_type="DN_E",
        nominal_pressure_kpa=100.0,
        local_pressure_kpa=dose.local_pressure_kpa,
        prf_hz=700.0,
        duty_cycle=0.30,
        burst_duration_ms=1000.0 / 700.0,
        sonication_duration_ms=500.0,
    )
    i_local = build_cell_response(
        cell_type="DN_I_local",
        nominal_pressure_kpa=100.0,
        local_pressure_kpa=dose_by_pressure[100.0]["DN_I_local"].local_pressure_kpa,
        prf_hz=700.0,
        duty_cycle=0.30,
        burst_duration_ms=1000.0 / 700.0,
        sonication_duration_ms=500.0,
    )
    i_no = build_cell_response(
        cell_type="DN_I_NO",
        nominal_pressure_kpa=100.0,
        local_pressure_kpa=dose_by_pressure[100.0]["DN_I_NO"].local_pressure_kpa,
        prf_hz=700.0,
        duty_cycle=0.30,
        burst_duration_ms=1000.0 / 700.0,
        sonication_duration_ms=500.0,
    )
    adapter = combine_responses(params, e, i_local, i_no, dose, config=config)
    rows: list[dict[str, Any]] = []
    pair: list[tuple[NetworkResult, list[dict[str, Any]]]] = []
    for repeat in (1, 2):
        result, trace = simulate_network(adapter, network_state="SCA", stimulation="TUS", config=config, record_timeseries=True)
        pair.append((result, trace))
        rows.append(
            {
                "scenario_id": adapter.scenario_id,
                "seed": seed,
                "repeat": repeat,
                "summary_hash": _trajectory_hash([asdict(result)]),
                "trajectory_hash": _trajectory_hash(trace),
                "dn_e_stim_final_hz": result.dn_e_stim_final_hz,
                "accepted_suppressive_window": result.accepted_suppressive_window,
            }
        )
    rows.append(
        {
            "scenario_id": adapter.scenario_id,
            "seed": seed,
            "repeat": "same_seed_equal",
            "summary_hash": pair[0][0] == pair[1][0],
            "trajectory_hash": pair[0][1] == pair[1][1],
            "dn_e_stim_final_hz": "",
            "accepted_suppressive_window": "",
        }
    )
    return rows


def build_report_zh(gate: dict[str, Any]) -> str:
    accepted_rows = gate["accepted_full_gate_windows"][:8]
    negative_rows = gate["negative_examples"][:8]
    accepted_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {dur:.0f} | {label} | {sca:.2f} | {ni:.2f} | {minscore:.3f} | {norm:.2f} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            dur=float(row["sonication_duration_ms"]),
            label=row["polarity_label"],
            sca=float(row["sca_dn_e_stim_final_hz"]),
            ni=float(row["sca_variant_min_dn_i_stim_final_hz"]),
            minscore=float(row["sca_variant_min_toward_normal_score"]),
            norm=float(row["normal_dn_e_stim_final_hz"]),
        )
        for row in accepted_rows
    )
    negative_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {dur:.0f} | {label} | {e:.2f} | {i:.2f} | {w:.3f} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            dur=float(row["sonication_duration_ms"]),
            label=row["polarity_label"],
            e=float(row["dn_e_stim_final_hz"]),
            i=float(row["dn_i_stim_final_hz"]),
            w=float(row["worsening_score"]),
        )
        for row in negative_rows
    )
    return f"""# DN direct TUS 真实机制补强校准报告

Generated UTC: `{utc_now()}`

## 结论摘要

本分支为 `29_dn_direct_tus_biophysical_calibration`，用于把 28 分支的 proxy 双向调控升级为机制约束的 DN direct TUS 建模候选结果。模型链条为：

`local pressure -> DN_E / DN_I_local / DN_I_NO cell-type response -> TRPC6/Piezo/Ca/KCa/T-type/rebound surrogate states -> microzone/proximity-constrained DN local E-I/NO -> SCA+TUS and Normal+TUS gates`

当前结果仍是 construction-level mechanism evidence，不是治疗结论，不是完整颅骨声传播，也不是已校准的真实声-膜-通道模型。

## Gate summary

- SCA+TUS rows across DN_I variants: `{gate["sca_tus_rows"]}`
- Primary SCA_DN_I_high rows: `{gate["sca_primary_tus_rows"]}`
- Normal+TUS rows: `{gate["normal_tus_rows"]}`
- SCA gate accepted: `{gate["sca_gate_accepted_count"]}`
- Full gate accepted with healthy-cost: `{gate["full_gate_accepted_count"]}`
- Negative/stress windows: `{gate["negative_or_stress_count"]}`
- Bidirectional result present: `{str(gate["bidirectional_result_present"]).lower()}`
- Full gate requires all SCA DN_I variants: `{str(gate["full_gate_requires_all_sca_dn_i_variants"]).lower()}`

## DN_I baseline correction

本次覆盖更新把原先单一 `SCA DN_I low` 默认假设改为三基线稳健性框架：

- `SCA_DN_I_high`: DN_E `{gate["sca_dn_i_baseline_variants"]["SCA_DN_I_high"]["dn_e_hz"]:.2f}` Hz, DN_I `{gate["sca_dn_i_baseline_variants"]["SCA_DN_I_high"]["dn_i_hz"]:.2f}` Hz；作为 primary SCA reference，与 canonical population-mean 方向一致。
- `SCA_DN_I_normal`: DN_I 固定在 Normal reference 附近，用于检验 endpoint/guardrail 不变情形。
- `SCA_DN_I_low`: 仅作为 local inhibitory failure / cell-loss sensitivity，不再作为默认真实机制。

同一 TUS 参数只有在三种 SCA DN_I baseline 均满足 DN_E toward-normal、burstiness/rebound 不升高和 DN_I guardrail 时，才进入 full-gate accepted list。

## DN_I subtype split and microzone rule

本版将聚合 `DN_I` 拆成两个机制角色：

- `DN_I_local`: DN 内局部抑制节点，主要通过 microzone/proximity-constrained `DN_I_local -> DN_E` 抑制边决定 DN_E 是否被压低。
- `DN_I_NO`: nucleo-olivary feedback proxy，主要用于跟踪 DN-I/IO 反馈风险，不再与局部 DN_E gate 混写为同一个抑制节点。

输出文件 `dn_microzone_connection_table.csv` 明确记录 `source_population`, `target_population`, `microzone_relation`, `centroid_distance_um`, `proximity_weight`, `signed_effective_gain`。因此本分支不再把 DN 局部连接写成全局 AllToAll + affinity，而是 reduced microzone/proximity 约束。

## Full-gate accepted examples

| scenario | pressure kPa | PRF Hz | duty | duration ms | polarity | SCA_DN_I_high DN_E Hz | min DN_I across variants Hz | min toward score | Normal+TUS DN_E Hz |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
{accepted_table}

## Explicit negative examples

| scenario | pressure kPa | PRF Hz | duty | duration ms | polarity | SCA DN_E Hz | SCA DN_I Hz | worsening |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
{negative_table}

## 机制边界

1. `pressure_volume.npy` 只作为第一版 local acoustic dose map；DN/PC mask 是 synthetic calibration placeholder。
2. `DCN_Proj` 与 `DCN_Int` 作为 PySONIC class provenance；当前 lookup 是 source-class-anchored surrogate，不是完整重新运行 PySONIC 求解。
3. `M_TRPC6`, `M_Piezo`, `Ca_real`, `I_KCa/AHP`, `I_Ca_T`, `rebound_state` 均为机制代理变量。
4. accepted window 必须通过三种 SCA DN_I baseline 的 SCA toward-normal、rebound、burstiness、DN_I guardrail，以及 Normal+TUS healthy-cost、off-target 守门。
"""


def build_boundary_zh() -> str:
    return f"""# DN direct TUS 机制校准边界

Generated UTC: `{utc_now()}`

## Construction-level mapping

- Biological object: DN_E / DN_I_local / DN_I_NO local cerebellar nucleus network.
- Acoustic object: demo pressure-volume local dose map with synthetic DN and PC masks.
- Cell-type object: PySONIC `DCN_Proj` and `DCN_Int` source-class anchored response lookup.
- Channel states: TRPC6/Piezo/Ca/KCa/T-type/rebound surrogate variables.
- Network object: reduced DN_E / DN_I_local / DN_I_NO E-I/NO rate system with paired `SCA_DN_I_high`, `SCA_DN_I_normal`, `SCA_DN_I_low`, and Normal backgrounds.
- Connectivity object: `dn_microzone_connection_table.csv` records reduced microzone/proximity-constrained edges; it is not a full anatomical DN connectome.

## Not claimed

- 不宣称 TUS 治疗 SCA。
- 不宣称当前参数是最佳或安全临床参数。
- 不宣称 pressure map 是完整颅骨传播。
- 不宣称 surrogate Ca/TRPC6/Piezo 是真实浓度或真实通道开放概率。
- 不把 PC comparator 写成 DN direct 主结果。
"""


def build_report_zh(gate: dict[str, Any]) -> str:
    """Build the active subtype-first report body."""
    accepted_rows = gate["accepted_full_gate_windows"][:8]
    negative_rows = gate["negative_examples"][:8]
    accepted_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {dur:.0f} | {label} | {sca:.2f} | {local:.2f} | {no:.2f} | {minscore:.3f} | {norm:.2f} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            dur=float(row["sonication_duration_ms"]),
            label=row["polarity_label"],
            sca=float(row["sca_dn_e_stim_final_hz"]),
            local=float(row.get("sca_variant_min_dn_i_local_stim_final_hz", 0.0)),
            no=float(row.get("sca_variant_min_dn_i_no_stim_final_hz", 0.0)),
            minscore=float(row["sca_variant_min_toward_normal_score"]),
            norm=float(row["normal_dn_e_stim_final_hz"]),
        )
        for row in accepted_rows
    ) or "| none | | | | | | | | | | |"
    negative_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {dur:.0f} | {label} | {e:.2f} | {local:.2f} | {no:.2f} | {w:.3f} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            dur=float(row["sonication_duration_ms"]),
            label=row["polarity_label"],
            e=float(row["dn_e_stim_final_hz"]),
            local=float(row.get("dn_i_local_stim_final_hz", 0.0)),
            no=float(row.get("dn_i_no_stim_final_hz", 0.0)),
            w=float(row["worsening_score"]),
        )
        for row in negative_rows
    ) or "| none | | | | | | | | | |"
    high = gate["sca_dn_i_baseline_variants"]["SCA_DN_I_high"]
    normal_variant = gate["sca_dn_i_baseline_variants"]["SCA_DN_I_normal"]
    low = gate["sca_dn_i_baseline_variants"]["SCA_DN_I_low"]
    return f"""# DN direct TUS 机制校准报告：DN_I_local / DN_I_NO subtype 主线

Generated UTC: `{utc_now()}`

## 结论摘要

本分支为 `29_dn_direct_tus_biophysical_calibration`，用于把 28 分支的 proxy 双向调控结果升级为机制约束的 DN direct TUS 建模候选结果。报告正文以 `DN_I_local` 和 `DN_I_NO` 为主线，不再使用单一聚合抑制节点解释 DN direct TUS 的双向结果。

- `DN_I_local`: DN 内局部抑制节点，直接参与 microzone/proximity-constrained `DN_I_local -> DN_E` 局部抑制 gate。
- `DN_I_NO`: nucleo-olivary feedback proxy，用于跟踪 DN-IO 反馈和反弹风险；它不再与局部 DN_E 抑制混写。

模型链条为：

`local pressure -> DN_E / DN_I_local / DN_I_NO response -> TRPC6/Piezo/Ca/KCa/T-type/rebound surrogate states -> microzone/proximity-constrained DN local E-I/NO -> SCA+TUS and Normal+TUS gates`

当前结果仍是 construction-level mechanism evidence，不是治疗结论，不是完整颅骨声传播，也不是已校准的真实声-膜-通道模型。

## Gate Summary

- SCA+TUS rows across subtype-baseline variants: `{gate["sca_tus_rows"]}`
- Primary legacy state id `SCA_DN_I_high` rows: `{gate["sca_primary_tus_rows"]}`
- Normal+TUS rows: `{gate["normal_tus_rows"]}`
- SCA gate accepted: `{gate["sca_gate_accepted_count"]}`
- Full gate accepted with healthy-cost: `{gate["full_gate_accepted_count"]}`
- Negative/stress windows: `{gate["negative_or_stress_count"]}`
- Bidirectional result present: `{str(gate["bidirectional_result_present"]).lower()}`
- Full gate requires all subtype-baseline variants: `{str(gate["full_gate_requires_all_sca_dn_i_variants"]).lower()}`

## Subtype Baseline Framework

The legacy state ids `SCA_DN_I_high`, `SCA_DN_I_normal`, and `SCA_DN_I_low` are retained only for file compatibility. Their mechanistic content is reported as `DN_I_local + DN_I_NO`:

- `SCA_DN_I_high`: DN_E `{high["dn_e_hz"]:.2f}` Hz, `DN_I_local` `{high["dn_i_local_hz"]:.2f}` Hz, `DN_I_NO` `{high["dn_i_no_hz"]:.2f}` Hz; this remains the primary SCA reference.
- `SCA_DN_I_normal`: DN_E `{normal_variant["dn_e_hz"]:.2f}` Hz, `DN_I_local` `{normal_variant["dn_i_local_hz"]:.2f}` Hz, `DN_I_NO` `{normal_variant["dn_i_no_hz"]:.2f}` Hz; used as an endpoint/guardrail sensitivity state.
- `SCA_DN_I_low`: DN_E `{low["dn_e_hz"]:.2f}` Hz, `DN_I_local` `{low["dn_i_local_hz"]:.2f}` Hz, `DN_I_NO` `{low["dn_i_no_hz"]:.2f}` Hz; used only as local inhibitory failure / cell-loss sensitivity, not as the default real mechanism.

同一 TUS 参数只有在三种 subtype-baseline 均满足 DN_E toward-normal、burstiness/rebound 不升高、`DN_I_local` 不跌破局部抑制 guardrail、`DN_I_NO` 不跌破反馈 guardrail 时，才进入 full-gate accepted list。

## Microzone / Proximity Rule

输出文件 `dn_microzone_connection_table.csv` 明确记录 `source_population`, `target_population`, `microzone_relation`, `centroid_distance_um`, `proximity_weight`, `signed_effective_gain`。因此本分支不再把 DN 局部连接写成全局 AllToAll + affinity，而是 reduced microzone/proximity 约束。

核心解释链条为：

- beneficial window: `DN_E` 直接抑制和/或 `DN_I_local` 增强，使 `DN_I_local -> DN_E` 局部抑制 gate 增强，DN_E 向 Normal reference 靠近。
- worsening/stress window: `DN_E` 兴奋、`DN_I_local` 被压低、`DN_I_NO` 反馈/反弹风险升高，或 high duty/high PRF stress 触发 rebound/adaptation，导致 DN_E 远离 Normal reference。

## Full-Gate Accepted Examples

| scenario | pressure kPa | PRF Hz | duty | duration ms | polarity | SCA primary DN_E Hz | min DN_I_local Hz | min DN_I_NO Hz | min toward score | Normal+TUS DN_E Hz |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
{accepted_table}

## Explicit Negative Examples

| scenario | pressure kPa | PRF Hz | duty | duration ms | polarity | SCA DN_E Hz | SCA DN_I_local Hz | SCA DN_I_NO Hz | worsening |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
{negative_table}

## 机制边界

1. `pressure_volume.npy` 只作为第一版 local acoustic dose map；DN/PC mask 是 synthetic calibration placeholder。
2. `DCN_Proj` 与 `DCN_Int` 只作为 PySONIC class provenance；当前 lookup 是 source-class-anchored surrogate，不是完整重新运行 PySONIC 求解。
3. `M_TRPC6`, `M_Piezo`, `Ca_real`, `I_KCa/AHP`, `I_Ca_T`, `rebound_state` 均为机制代理变量。
4. accepted window 必须通过三种 subtype-baseline 的 SCA toward-normal、rebound、burstiness、`DN_I_local` guardrail、`DN_I_NO` guardrail，以及 Normal+TUS healthy-cost、off-target 守门。
5. `DN_I_local` / `DN_I_NO` 是 reduced subtype/proxy，不等同于已实验校准的真实细胞类型比例或完整解剖连接。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = CalibrationConfig()
    (
        dose_rows,
        microzone_rows,
        dn_e_lookup,
        dn_i_lookup,
        dn_i_local_lookup,
        dn_i_no_lookup,
        adapters,
        results,
        traces,
    ) = run_calibration(seed=seed, config=config)
    healthy_rows = build_healthy_cost_summary(results, config=config)
    gate = summarize_gates(results, healthy_rows, config=config, seed=seed)
    seed_rows = build_seed_regression_rows(config, seed=seed)

    outputs = {
        "dn_local_acoustic_dose": write_csv(output_dir / "dn_local_acoustic_dose.csv", [asdict(r) for r in dose_rows]),
        "dn_microzone_connection_table": write_csv(output_dir / "dn_microzone_connection_table.csv", [asdict(r) for r in microzone_rows]),
        "dn_e_tus_response_lookup": write_csv(output_dir / "dn_e_tus_response_lookup.csv", [asdict(r) for r in dn_e_lookup]),
        "dn_i_tus_response_lookup": write_csv(output_dir / "dn_i_tus_response_lookup.csv", [asdict(r) for r in dn_i_lookup]),
        "dn_i_local_tus_response_lookup": write_csv(output_dir / "dn_i_local_tus_response_lookup.csv", [asdict(r) for r in dn_i_local_lookup]),
        "dn_i_no_tus_response_lookup": write_csv(output_dir / "dn_i_no_tus_response_lookup.csv", [asdict(r) for r in dn_i_no_lookup]),
        "dn_biophysical_response_adapters": write_csv(output_dir / "dn_biophysical_response_adapters.csv", [asdict(r) for r in adapters]),
        "dn_biophysical_calibration_summary": write_csv(output_dir / "dn_biophysical_calibration_summary.csv", [asdict(r) for r in results]),
        "healthy_cost_summary": write_csv(output_dir / "healthy_cost_summary.csv", healthy_rows),
        "dn_biophysical_state_timeseries": write_csv(output_dir / "dn_biophysical_state_timeseries.csv", traces),
        "seed_regression": write_csv(output_dir / "seed_regression.csv", seed_rows),
        "gate_summary": str(output_dir / "gate_summary.json"),
        "report": str(output_dir / "dn_direct_tus_biophysical_calibration_report_zh.md"),
        "boundary": str(output_dir / "dn_direct_tus_mechanism_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["gate_summary"]), gate)
    Path(outputs["report"]).write_text(build_report_zh(gate), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "config": asdict(config),
            "source_files": {
            "acoustic_volume": str(FIELD_VOLUME),
            "acoustic_meta": str(FIELD_META),
            "pysonic_dn_e": "PySONIC/PySONIC/neurons/dcn_proj.py",
            "pysonic_dn_i": "PySONIC/PySONIC/neurons/dcn_int.py",
            "microzone_connection_table": "reduced synthetic DN local connectivity table",
            "nestml_ca_model": str(NESTML_CA_MODEL),
        },
            "claim_boundary": "mechanism-constrained DN-direct construction assay; no treatment claim",
            "protected_branch": "paper_results/28_dn_direct_tus_bidirectional remains unchanged",
        },
    )
    return {
        "output_dir": str(output_dir),
        "outputs": outputs,
        "gate_summary": gate,
        "healthy_rows": healthy_rows,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed))
    print(json.dumps({"output_dir": payload["output_dir"], "gate_summary": payload["gate_summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
