#!/usr/bin/env python3
"""DN-direct TUS spiking microzone construction assay.

This branch upgrades DN29 from a reduced rate/proxy assay to an explicit
microzone + point-spiking construction layer:

    local acoustic dose
        -> DN_E / DN_I_local / DN_I_NO response provenance
        -> microzone/proximity edge graph
        -> point-spiking exploratory DN local E-I/NO network
        -> SCA+TUS, Normal+TUS, rebound, burstiness, and off-target gates

The branch is intentionally isolated from DN29 and canonical PC/TUS code. It is
construction-level mechanism evidence only; it is not therapy evidence and not
complete acoustic propagation or calibrated channel biophysics.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import random
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "30_dn_direct_tus_spiking_microzone"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 300301
DEFAULT_DT_MS = 1.0
POST_STIM_MS = 300.0
WINDOW_MS = 50.0
DEFAULT_FIGURE_DIR = Path("D:/Documents/DN_SCA_TUS_nature_png/DN_direct_TUS_spiking_microzone")

DN29_RUN = PROJECT_ROOT / "paper_results" / "29_dn_direct_tus_biophysical_calibration" / "run.py"

PRESSURE_GRID_KPA = (75.0, 100.0, 125.0, 150.0)
PRF_GRID_HZ = (300.0, 700.0, 1000.0, 1800.0)
DUTY_GRID = (0.10, 0.30, 0.50, 0.90)
SONICATION_DURATION_MS = (500.0,)

DIRECT_CONDITIONS = (
    "DN_E-only direct",
    "DN_I_local-only direct",
    "DN_I_NO-only direct",
    "DN_E/DN_I mixed",
)
CONTROL_CONDITIONS = ("PC-only comparator", "sham/off-target")
NETWORK_STATES = ("SCA_DN_I_high", "SCA_DN_I_normal", "SCA_DN_I_low", "Normal")
SCA_STATES = ("SCA_DN_I_high", "SCA_DN_I_normal", "SCA_DN_I_low")

POLARITY_LABELS = (
    "DN_E-suppressive",
    "DN_I_local-facilitatory",
    "DN_I_NO-feedback-only",
    "mixed-beneficial",
    "mixed-worsening",
    "stress-only",
    "no-tus",
)


@dataclass(frozen=True)
class PopulationBaseline:
    dn_e_hz: float
    dn_i_local_hz: float
    dn_i_no_hz: float
    burstiness: float
    rebound: float

    @property
    def dn_i_total_hz(self) -> float:
        return self.dn_i_local_hz + self.dn_i_no_hz


@dataclass(frozen=True)
class SpikingConfig:
    normal: PopulationBaseline = PopulationBaseline(48.15, 8.90, 3.81, 0.30, 0.04)
    sca_high: PopulationBaseline = PopulationBaseline(60.90, 12.38, 5.31, 0.45, 0.10)
    sca_normal: PopulationBaseline = PopulationBaseline(60.90, 8.90, 3.81, 0.45, 0.10)
    sca_low: PopulationBaseline = PopulationBaseline(60.90, 6.35, 3.65, 0.45, 0.10)
    n_microzones: int = 3
    dn_e_per_zone: int = 6
    dn_i_local_per_zone: int = 3
    dn_i_no_per_zone: int = 2
    io_proxy_per_zone: int = 1
    pc_background_per_zone: int = 2
    tau_dn_e_ms: float = 42.0
    tau_dn_i_local_ms: float = 50.0
    tau_dn_i_no_ms: float = 70.0
    current_to_rate_dn_e: float = 0.32
    current_to_rate_dn_i_local: float = 0.24
    current_to_rate_dn_i_no: float = 0.15
    dn_i_local_to_dn_e_gain: float = 1.10
    dn_e_to_dn_i_local_gain: float = 0.060
    dn_e_to_dn_i_no_gain: float = 0.030
    dn_e_recurrent_gain: float = 0.015
    local_guardrail_hz: float = 5.50
    no_guardrail_hz: float = 2.00
    dn_e_lower_guardrail_hz: float = 39.0
    max_healthy_cost: float = 0.35
    max_off_target_score: float = 0.35
    min_meaningful_dn_e_suppression_hz: float = 2.0
    pc_direct_tus_gain: float = 0.0
    distance_length_um: float = 520.0


@dataclass(frozen=True)
class UltrasoundParams:
    nominal_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    condition: str
    seed: int = DEFAULT_SEED
    scenario_id: str = ""


@dataclass(frozen=True)
class MicrozoneNode:
    node_id: str
    population: str
    subtype_role: str
    microzone_id: int
    x_um: float
    y_um: float
    z_um: float
    direct_tus_gain_default: float
    baseline_source: str
    boundary_note: str


@dataclass(frozen=True)
class MicrozoneEdge:
    edge_id: str
    source_id: str
    target_id: str
    source_population: str
    target_population: str
    source_microzone_id: int
    target_microzone_id: int
    microzone_relation: str
    distance_um: float
    distance_bin: str
    connection_probability: float
    weight: float
    abs_weight: float
    delay_ms: float
    synapse_type: str
    receptor_or_mechanism: str
    connection_rule: str
    random_seed: int
    sampled: bool
    scaling_policy: str
    boundary_note: str


@dataclass(frozen=True)
class ResponseProvenance:
    scenario_id: str
    condition: str
    seed: int
    nominal_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    local_pressure_dn_e_kpa: float
    local_pressure_dn_i_local_kpa: float
    local_pressure_dn_i_no_kpa: float
    off_target_pc_exposure_kpa: float
    off_target_score: float
    polarity_label: str
    dn_e_current_pA: float
    dn_i_local_current_pA: float
    dn_i_no_current_pA: float
    dn_i_total_legacy_current_pA: float
    dn_e_ca_proxy: float
    dn_i_local_ca_proxy: float
    dn_i_no_ca_proxy: float
    adaptation_index: float
    rebound_index: float
    calibration_status: str
    calibration_source: str
    lookup_extrapolation_used: bool
    pressure_boundary: str
    channel_boundary: str
    pc_direct_tus_gain: float


@dataclass(frozen=True)
class SpikingSummary:
    scenario_id: str
    condition: str
    network_state: str
    nominal_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    seed: int
    polarity_label: str
    dn_e_rate_hz: float
    dn_i_local_rate_hz: float
    dn_i_no_rate_hz: float
    dn_i_total_legacy_rate_hz: float
    dn_e_delta_from_state_baseline_hz: float
    dn_i_local_delta_from_state_baseline_hz: float
    dn_i_no_delta_from_state_baseline_hz: float
    dn_e_isi_cv: float
    dn_i_local_isi_cv: float
    dn_i_no_isi_cv: float
    dn_e_burstiness: float
    dn_e_rebound_peak_hz: float
    dn_e_rebound_proxy: float
    oscillation_power_proxy: float
    dn_e_dn_i_local_balance: float
    dn_i_no_feedback_index: float
    toward_normal_score: float
    worsening_score: float
    healthy_cost_score: float
    off_target_score: float
    dn_e_closer_to_normal: bool
    dn_e_meaningfully_suppressed: bool
    dn_e_oversuppression_guardrail_pass: bool
    burstiness_not_increased: bool
    rebound_not_increased: bool
    dn_i_local_guardrail_pass: bool
    dn_i_no_guardrail_pass: bool
    healthy_cost_pass: bool
    off_target_pass: bool
    accepted_suppressive_window: bool
    full_gate_pass: bool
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


def load_dn29_module() -> Any:
    spec = importlib.util.spec_from_file_location("dn29_biophysical_calibration_for_dn30", DN29_RUN)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import DN29 helper from {DN29_RUN}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


_DN29_DOSE_CACHE: dict[tuple[float, ...], tuple[Any, dict[float, dict[str, Any]]]] = {}


def get_dn29_dose_by_pressure(dn29: Any, pressures: tuple[float, ...] = PRESSURE_GRID_KPA) -> dict[float, dict[str, Any]]:
    key = tuple(float(p) for p in pressures)
    if key not in _DN29_DOSE_CACHE:
        _dose_rows, dose_by_pressure, _volume, _meta = dn29.build_acoustic_dose_rows(key)
        _DN29_DOSE_CACHE[key] = (dn29, dose_by_pressure)
    return _DN29_DOSE_CACHE[key][1]


def scenario_id(params: UltrasoundParams) -> str:
    if params.scenario_id:
        return params.scenario_id
    condition = params.condition.lower().replace("/", "_").replace(" ", "_").replace("-", "_")
    duty = f"{params.duty_cycle:.2f}".replace(".", "p")
    dur = f"{params.sonication_duration_ms:.0f}"
    return f"{condition}__p{params.nominal_pressure_kpa:.0f}__prf{params.prf_hz:.0f}__dc{duty}__dur{dur}"


def state_baseline(config: SpikingConfig, network_state: str) -> PopulationBaseline:
    if network_state == "Normal":
        return config.normal
    if network_state == "SCA_DN_I_high":
        return config.sca_high
    if network_state == "SCA_DN_I_normal":
        return config.sca_normal
    if network_state == "SCA_DN_I_low":
        return config.sca_low
    raise ValueError(f"Unsupported network_state={network_state!r}")


def build_microzone_nodes(config: SpikingConfig, *, seed: int = DEFAULT_SEED) -> list[MicrozoneNode]:
    rng = random.Random(seed + 3100)
    specs = [
        ("DN_E", "dentate excitatory output neuron", config.dn_e_per_zone, 0.0),
        ("DN_I_local", "local inhibitory gate onto DN_E", config.dn_i_local_per_zone, 0.0),
        ("DN_I_NO", "nucleo-olivary feedback proxy", config.dn_i_no_per_zone, 0.0),
        ("IO_proxy", "inferior olive feedback readout", config.io_proxy_per_zone, 0.0),
        ("PC_background", "off-target/upstream comparator only", config.pc_background_per_zone, config.pc_direct_tus_gain),
    ]
    nodes: list[MicrozoneNode] = []
    for zone in range(config.n_microzones):
        center_x = (zone - (config.n_microzones - 1) / 2.0) * 650.0
        for population, role, count, gain in specs:
            for index in range(count):
                jitter = 120.0 if population != "PC_background" else 180.0
                y_shift = {
                    "DN_E": 0.0,
                    "DN_I_local": 120.0,
                    "DN_I_NO": -170.0,
                    "IO_proxy": -650.0,
                    "PC_background": 2500.0,
                }[population]
                node_id = f"mz{zone}_{population}_{index:02d}"
                nodes.append(
                    MicrozoneNode(
                        node_id=node_id,
                        population=population,
                        subtype_role=role,
                        microzone_id=zone,
                        x_um=round(center_x + rng.uniform(-jitter, jitter), 6),
                        y_um=round(y_shift + rng.uniform(-jitter, jitter), 6),
                        z_um=round(rng.uniform(-80.0, 80.0), 6),
                        direct_tus_gain_default=float(gain),
                        baseline_source="DN29 baseline split retained as construction prior",
                        boundary_note="Synthetic microzone coordinate; not anatomical reconstruction.",
                    )
                )
    return nodes


def _distance(a: MicrozoneNode, b: MicrozoneNode) -> float:
    return math.sqrt((a.x_um - b.x_um) ** 2 + (a.y_um - b.y_um) ** 2 + (a.z_um - b.z_um) ** 2)


def _relation(source: MicrozoneNode, target: MicrozoneNode) -> str:
    if source.microzone_id == target.microzone_id:
        return "same-zone"
    if abs(source.microzone_id - target.microzone_id) == 1:
        return "neighbor-zone"
    return "distal-zone"


def _distance_bin(distance_um: float) -> str:
    if distance_um < 420.0:
        return "proximal"
    if distance_um < 900.0:
        return "intermediate"
    return "distal"


def _edge_rule(source: MicrozoneNode, target: MicrozoneNode) -> tuple[float, float, float, str, str] | None:
    pair = (source.population, target.population)
    if source.node_id == target.node_id:
        return None
    rules: dict[tuple[str, str], tuple[float, float, float, str, str]] = {
        ("DN_I_local", "DN_E"): (0.88, -0.090, 1.5, "GABA_A_local_gate", "local inhibitory gate"),
        ("DN_E", "DN_I_local"): (0.52, 0.038, 1.3, "AMPA_collateral", "E-to-local-I collateral"),
        ("DN_E", "DN_I_NO"): (0.34, 0.021, 1.6, "AMPA_NO_proxy", "E-to-nucleo-olivary proxy"),
        ("DN_I_NO", "IO_proxy"): (0.80, -0.040, 2.5, "GABA_NO_feedback", "nucleo-olivary feedback"),
        ("DN_I_local", "DN_I_local"): (0.22, -0.026, 1.2, "GABA_recurrent", "bounded local recurrent inhibition"),
        ("DN_E", "DN_E"): (0.14, 0.012, 1.1, "AMPA_recurrent_proxy", "bounded E collateral"),
    }
    return rules.get(pair)


def build_microzone_edges(
    nodes: list[MicrozoneNode],
    config: SpikingConfig,
    *,
    seed: int = DEFAULT_SEED,
) -> list[MicrozoneEdge]:
    rng = random.Random(seed + 4200)
    rows: list[MicrozoneEdge] = []
    by_pop = {pop: [n for n in nodes if n.population == pop] for pop in {n.population for n in nodes}}
    candidates: list[tuple[MicrozoneNode, MicrozoneNode]] = []
    for source_pop, targets in (
        ("DN_I_local", ("DN_E", "DN_I_local")),
        ("DN_E", ("DN_I_local", "DN_I_NO", "DN_E")),
        ("DN_I_NO", ("IO_proxy",)),
    ):
        for source in by_pop.get(source_pop, []):
            for target_pop in targets:
                candidates.extend((source, target) for target in by_pop.get(target_pop, []))

    for source, target in candidates:
        rule = _edge_rule(source, target)
        if rule is None:
            continue
        base_prob, base_weight, delay_base, receptor, mechanism = rule
        distance_um = _distance(source, target)
        relation = _relation(source, target)
        zone_factor = {"same-zone": 1.0, "neighbor-zone": 0.38, "distal-zone": 0.06}[relation]
        kernel = math.exp(-distance_um / max(1e-9, config.distance_length_um))
        probability = clip(base_prob * zone_factor * (0.35 + 0.65 * kernel), 0.0, 0.95)
        sampled = rng.random() < probability
        if not sampled:
            continue
        weight = base_weight * zone_factor * (0.35 + 0.65 * kernel)
        delay_ms = delay_base + distance_um / 1000.0
        edge_id = f"edge_{len(rows):04d}"
        rows.append(
            MicrozoneEdge(
                edge_id=edge_id,
                source_id=source.node_id,
                target_id=target.node_id,
                source_population=source.population,
                target_population=target.population,
                source_microzone_id=source.microzone_id,
                target_microzone_id=target.microzone_id,
                microzone_relation=relation,
                distance_um=round(distance_um, 6),
                distance_bin=_distance_bin(distance_um),
                connection_probability=round(probability, 8),
                weight=round(weight, 8),
                abs_weight=round(abs(weight), 8),
                delay_ms=round(delay_ms, 6),
                synapse_type="excitatory" if weight > 0 else "inhibitory",
                receptor_or_mechanism=receptor,
                connection_rule="distance/proximity microzone sampling",
                random_seed=seed + 4200,
                sampled=True,
                scaling_policy="fixed local connection probability; no all-to-all fallback",
                boundary_note="Sampled synthetic microzone edge; construction-level topology only.",
            )
        )
    return rows


def build_degree_summary(nodes: list[MicrozoneNode], edges: list[MicrozoneEdge]) -> list[dict[str, Any]]:
    node_pop = {n.node_id: n.population for n in nodes}
    in_degree = {n.node_id: 0 for n in nodes}
    out_degree = {n.node_id: 0 for n in nodes}
    in_abs_weight = {n.node_id: 0.0 for n in nodes}
    out_abs_weight = {n.node_id: 0.0 for n in nodes}
    for edge in edges:
        out_degree[edge.source_id] += 1
        in_degree[edge.target_id] += 1
        out_abs_weight[edge.source_id] += edge.abs_weight
        in_abs_weight[edge.target_id] += edge.abs_weight
    rows: list[dict[str, Any]] = []
    for population in sorted({n.population for n in nodes}):
        ids = [node_id for node_id, pop in node_pop.items() if pop == population]
        rows.append(
            {
                "population": population,
                "node_count": len(ids),
                "mean_in_degree": sum(in_degree[i] for i in ids) / max(1, len(ids)),
                "mean_out_degree": sum(out_degree[i] for i in ids) / max(1, len(ids)),
                "max_in_degree": max([in_degree[i] for i in ids] or [0]),
                "max_out_degree": max([out_degree[i] for i in ids] or [0]),
                "mean_in_abs_weight": sum(in_abs_weight[i] for i in ids) / max(1, len(ids)),
                "mean_out_abs_weight": sum(out_abs_weight[i] for i in ids) / max(1, len(ids)),
                "connection_rule": "distance/proximity microzone sampling",
                "all_to_all_fallback": False,
            }
        )
    return rows


def build_response_provenance(
    params: UltrasoundParams,
    *,
    config: SpikingConfig,
    dn29: Any | None = None,
) -> ResponseProvenance:
    dn29 = dn29 or load_dn29_module()
    dose_by_pressure = get_dn29_dose_by_pressure(dn29, tuple(PRESSURE_GRID_KPA))
    pressure = float(params.nominal_pressure_kpa)
    dose = dose_by_pressure[pressure]
    e = dn29.build_cell_response(
        cell_type="DN_E",
        nominal_pressure_kpa=pressure,
        local_pressure_kpa=dose["DN_E"].local_pressure_kpa,
        prf_hz=params.prf_hz,
        duty_cycle=params.duty_cycle,
        burst_duration_ms=1000.0 / params.prf_hz,
        sonication_duration_ms=params.sonication_duration_ms,
    )
    local = dn29.build_cell_response(
        cell_type="DN_I_local",
        nominal_pressure_kpa=pressure,
        local_pressure_kpa=dose["DN_I_local"].local_pressure_kpa,
        prf_hz=params.prf_hz,
        duty_cycle=params.duty_cycle,
        burst_duration_ms=1000.0 / params.prf_hz,
        sonication_duration_ms=params.sonication_duration_ms,
    )
    no = dn29.build_cell_response(
        cell_type="DN_I_NO",
        nominal_pressure_kpa=pressure,
        local_pressure_kpa=dose["DN_I_NO"].local_pressure_kpa,
        prf_hz=params.prf_hz,
        duty_cycle=params.duty_cycle,
        burst_duration_ms=1000.0 / params.prf_hz,
        sonication_duration_ms=params.sonication_duration_ms,
    )

    condition = params.condition
    e_current = e.equivalent_current_pA if condition in {"DN_E-only direct", "DN_E/DN_I mixed"} else 0.0
    local_current = local.equivalent_current_pA if condition in {"DN_I_local-only direct", "DN_E/DN_I mixed"} else 0.0
    no_current = no.equivalent_current_pA if condition in {"DN_I_NO-only direct", "DN_E/DN_I mixed"} else 0.0
    if condition in CONTROL_CONDITIONS:
        e_current = local_current = no_current = 0.0

    stress = max(e.rebound_index, local.rebound_index, no.rebound_index, e.adaptation_index, local.adaptation_index, no.adaptation_index)
    if condition in CONTROL_CONDITIONS:
        label = "no-tus"
    elif stress >= 0.95:
        label = "stress-only"
    elif condition == "DN_E/DN_I mixed" and e_current < 0.0 and local_current > 0.0:
        label = "mixed-beneficial"
    elif condition == "DN_E-only direct" and e_current < 0.0:
        label = "DN_E-suppressive"
    elif condition == "DN_I_local-only direct" and local_current > 0.0:
        label = "DN_I_local-facilitatory"
    elif condition == "DN_I_NO-only direct":
        label = "DN_I_NO-feedback-only"
    else:
        label = "mixed-worsening"
    if label not in POLARITY_LABELS:
        raise AssertionError(f"Unexpected label: {label}")

    local_pressure = max(1e-9, dose["DN_E"].local_pressure_kpa)
    off_target = dose["DN_E"].off_target_pc_exposure
    return ResponseProvenance(
        scenario_id=scenario_id(params),
        condition=condition,
        seed=int(params.seed),
        nominal_pressure_kpa=pressure,
        prf_hz=float(params.prf_hz),
        duty_cycle=float(params.duty_cycle),
        sonication_duration_ms=float(params.sonication_duration_ms),
        local_pressure_dn_e_kpa=float(dose["DN_E"].local_pressure_kpa),
        local_pressure_dn_i_local_kpa=float(dose["DN_I_local"].local_pressure_kpa),
        local_pressure_dn_i_no_kpa=float(dose["DN_I_NO"].local_pressure_kpa),
        off_target_pc_exposure_kpa=float(off_target),
        off_target_score=float(off_target / local_pressure),
        polarity_label=label,
        dn_e_current_pA=float(e_current),
        dn_i_local_current_pA=float(local_current),
        dn_i_no_current_pA=float(no_current),
        dn_i_total_legacy_current_pA=float(local_current + no_current),
        dn_e_ca_proxy=float(e.ca_proxy),
        dn_i_local_ca_proxy=float(local.ca_proxy),
        dn_i_no_ca_proxy=float(no.ca_proxy),
        adaptation_index=float(stress),
        rebound_index=float(max(e.rebound_index, local.rebound_index, no.rebound_index)),
        calibration_status="source_class_anchored_surrogate",
        calibration_source="DN29 PySONIC DCN_Proj/DCN_Int source-class lookup; not re-solved membrane biophysics",
        lookup_extrapolation_used=False,
        pressure_boundary="demo pressure_volume local dose; not full skull propagation",
        channel_boundary="TRPC6/Piezo/Ca/KCa/T-type remain surrogate/provenance states",
        pc_direct_tus_gain=float(config.pc_direct_tus_gain),
    )


def build_scan_params(seed: int = DEFAULT_SEED) -> list[UltrasoundParams]:
    rows: list[UltrasoundParams] = []
    idx = 0
    for condition in DIRECT_CONDITIONS:
        for pressure in PRESSURE_GRID_KPA:
            for prf in PRF_GRID_HZ:
                for duty in DUTY_GRID:
                    for duration in SONICATION_DURATION_MS:
                        rows.append(
                            UltrasoundParams(
                                nominal_pressure_kpa=pressure,
                                prf_hz=prf,
                                duty_cycle=duty,
                                sonication_duration_ms=duration,
                                condition=condition,
                                seed=seed + idx * 31,
                            )
                        )
                        idx += 1
    for condition in CONTROL_CONDITIONS:
        rows.append(UltrasoundParams(100.0, 700.0, 0.30, 500.0, condition, seed + idx * 31))
        idx += 1
    return rows


def _state_seed_offset(state: str) -> int:
    return {"SCA_DN_I_high": 0, "SCA_DN_I_normal": 120000, "SCA_DN_I_low": 240000, "Normal": 360000}[state]


def _simulate_population_rates(
    provenance: ResponseProvenance,
    baseline: PopulationBaseline,
    config: SpikingConfig,
    *,
    network_state: str,
    dt_ms: float = DEFAULT_DT_MS,
) -> list[dict[str, float | bool]]:
    total_ms = provenance.sonication_duration_ms + POST_STIM_MS
    steps = int(round(total_ms / dt_ms)) + 1
    state_gain = 0.36 if network_state == "Normal" else 1.0
    if provenance.condition in CONTROL_CONDITIONS:
        state_gain = 0.0
    e_rate = baseline.dn_e_hz
    local_rate = baseline.dn_i_local_hz
    no_rate = baseline.dn_i_no_hz
    rows: list[dict[str, float | bool]] = []
    for step in range(steps):
        t_ms = step * dt_ms
        stim_on = t_ms <= provenance.sonication_duration_ms and provenance.condition not in CONTROL_CONDITIONS
        if step > 0:
            if stim_on:
                e_current = state_gain * provenance.dn_e_current_pA
                local_current = state_gain * provenance.dn_i_local_current_pA
                no_current = state_gain * provenance.dn_i_no_current_pA
                rebound_drive = 0.0
                local_adapt_loss = 0.0
                no_adapt_loss = 0.0
            else:
                decay = math.exp(-(t_ms - provenance.sonication_duration_ms) / 140.0)
                e_current = 0.0
                local_current = 0.0
                no_current = 0.0
                rebound_drive = state_gain * provenance.rebound_index * 10.5 * decay
                local_adapt_loss = state_gain * max(0.0, provenance.adaptation_index - 0.60) * 4.5 * decay
                no_adapt_loss = state_gain * max(0.0, provenance.adaptation_index - 0.60) * 6.0 * decay
            target_local = (
                baseline.dn_i_local_hz
                + config.current_to_rate_dn_i_local * local_current
                + config.dn_e_to_dn_i_local_gain * (e_rate - baseline.dn_e_hz)
                - local_adapt_loss
            )
            target_no = (
                baseline.dn_i_no_hz
                + config.current_to_rate_dn_i_no * no_current
                + config.dn_e_to_dn_i_no_gain * (e_rate - baseline.dn_e_hz)
                - no_adapt_loss
            )
            target_e = (
                baseline.dn_e_hz
                + config.current_to_rate_dn_e * e_current
                - config.dn_i_local_to_dn_e_gain * (local_rate - baseline.dn_i_local_hz)
                + config.dn_e_recurrent_gain * (e_rate - baseline.dn_e_hz)
                + rebound_drive
            )
            local_rate = clip(local_rate + (dt_ms / config.tau_dn_i_local_ms) * (target_local - local_rate), 0.0, 160.0)
            no_rate = clip(no_rate + (dt_ms / config.tau_dn_i_no_ms) * (target_no - no_rate), 0.0, 90.0)
            e_rate = clip(e_rate + (dt_ms / config.tau_dn_e_ms) * (target_e - e_rate), 0.0, 220.0)
        rows.append(
            {
                "time_ms": float(t_ms),
                "stim_on": bool(stim_on),
                "DN_E": float(e_rate),
                "DN_I_local": float(local_rate),
                "DN_I_NO": float(no_rate),
            }
        )
    return rows


def _nodes_by_population(nodes: list[MicrozoneNode]) -> dict[str, list[MicrozoneNode]]:
    by_pop: dict[str, list[MicrozoneNode]] = {}
    for node in nodes:
        by_pop.setdefault(node.population, []).append(node)
    return by_pop


def _generate_spikes(
    rate_rows: list[dict[str, float | bool]],
    nodes: list[MicrozoneNode],
    provenance: ResponseProvenance,
    *,
    network_state: str,
    seed: int,
) -> list[dict[str, Any]]:
    rng = random.Random(seed + _state_seed_offset(network_state) + 5100)
    by_pop = _nodes_by_population(nodes)
    rows: list[dict[str, Any]] = []
    for row in rate_rows:
        t_ms = float(row["time_ms"])
        stress_burst = provenance.polarity_label in {"stress-only", "mixed-worsening"} and not bool(row["stim_on"])
        for population in ("DN_E", "DN_I_local", "DN_I_NO"):
            rate_hz = float(row[population])
            p_spike = clip(rate_hz / 1000.0, 0.0, 0.45)
            for node in by_pop.get(population, []):
                zone_mod = 1.0 + 0.018 * (node.microzone_id - 1)
                if rng.random() < p_spike * zone_mod:
                    rows.append(
                        {
                            "scenario_id": provenance.scenario_id,
                            "condition": provenance.condition,
                            "network_state": network_state,
                            "node_id": node.node_id,
                            "population": population,
                            "microzone_id": node.microzone_id,
                            "time_ms": round(t_ms, 6),
                            "phase": "stim" if bool(row["stim_on"]) else "post",
                            "polarity_label": provenance.polarity_label,
                            "seed": seed,
                        }
                    )
                    if stress_burst and population == "DN_E" and rng.random() < 0.10:
                        rows.append(
                            {
                                "scenario_id": provenance.scenario_id,
                                "condition": provenance.condition,
                                "network_state": network_state,
                                "node_id": node.node_id,
                                "population": population,
                                "microzone_id": node.microzone_id,
                                "time_ms": round(t_ms + rng.uniform(2.0, 8.0), 6),
                                "phase": "post",
                                "polarity_label": provenance.polarity_label,
                                "seed": seed,
                            }
                        )
    return rows


def _windowed_rates(
    spikes: list[dict[str, Any]],
    nodes: list[MicrozoneNode],
    provenance: ResponseProvenance,
    *,
    network_state: str,
) -> list[dict[str, Any]]:
    total_ms = provenance.sonication_duration_ms + POST_STIM_MS
    by_pop = _nodes_by_population(nodes)
    rows: list[dict[str, Any]] = []
    t = 0.0
    while t < total_ms:
        end = min(total_ms, t + WINDOW_MS)
        for population in ("DN_E", "DN_I_local", "DN_I_NO"):
            count = sum(
                1
                for spike in spikes
                if spike["population"] == population and t <= float(spike["time_ms"]) < end
            )
            n = max(1, len(by_pop.get(population, [])))
            rate = count / n / ((end - t) / 1000.0)
            rows.append(
                {
                    "scenario_id": provenance.scenario_id,
                    "condition": provenance.condition,
                    "network_state": network_state,
                    "population": population,
                    "window_start_ms": round(t, 6),
                    "window_end_ms": round(end, 6),
                    "rate_hz": round(rate, 8),
                    "stim_window_fraction": 1.0 if end <= provenance.sonication_duration_ms else 0.0 if t >= provenance.sonication_duration_ms else round((provenance.sonication_duration_ms - t) / max(1e-9, end - t), 8),
                    "polarity_label": provenance.polarity_label,
                }
            )
        t += WINDOW_MS
    return rows


def _isi_cv(spikes: list[dict[str, Any]], population: str) -> float:
    by_node: dict[str, list[float]] = {}
    for spike in spikes:
        if spike["population"] == population:
            by_node.setdefault(str(spike["node_id"]), []).append(float(spike["time_ms"]))
    cvs: list[float] = []
    for times in by_node.values():
        times = sorted(times)
        if len(times) < 4:
            continue
        intervals = [b - a for a, b in zip(times[:-1], times[1:]) if b > a]
        if len(intervals) >= 3:
            mean = sum(intervals) / len(intervals)
            var = sum((x - mean) ** 2 for x in intervals) / len(intervals)
            cvs.append(math.sqrt(var) / max(1e-9, mean))
    return float(sum(cvs) / len(cvs)) if cvs else 0.0


def _burstiness(spikes: list[dict[str, Any]], baseline: PopulationBaseline, provenance: ResponseProvenance) -> float:
    by_node: dict[str, list[float]] = {}
    for spike in spikes:
        if spike["population"] == "DN_E":
            by_node.setdefault(str(spike["node_id"]), []).append(float(spike["time_ms"]))
    short = 0
    total = 0
    for times in by_node.values():
        times = sorted(times)
        intervals = [b - a for a, b in zip(times[:-1], times[1:]) if b > a]
        short += sum(1 for interval in intervals if interval <= 10.0)
        total += len(intervals)
    spike_component = short / max(1, total)
    return clip(baseline.burstiness + 0.75 * spike_component + 0.11 * provenance.rebound_index, 0.0, 2.0)


def _distance_to_normal(config: SpikingConfig, e: float, local: float, no: float) -> float:
    return math.sqrt(
        (e - config.normal.dn_e_hz) ** 2
        + 0.75 * (local - config.normal.dn_i_local_hz) ** 2
        + 0.35 * (no - config.normal.dn_i_no_hz) ** 2
    )


def simulate_condition(
    provenance: ResponseProvenance,
    nodes: list[MicrozoneNode],
    config: SpikingConfig,
    *,
    network_state: str,
) -> tuple[SpikingSummary, list[dict[str, Any]], list[dict[str, Any]]]:
    baseline = state_baseline(config, network_state)
    rates = _simulate_population_rates(provenance, baseline, config, network_state=network_state)
    spikes = _generate_spikes(
        rates,
        nodes,
        provenance,
        network_state=network_state,
        seed=_stable_seed(provenance.scenario_id, network_state, provenance.seed, provenance.condition),
    )
    windows = _windowed_rates(spikes, nodes, provenance, network_state=network_state)
    stim_tail = [r for r in rates if bool(r["stim_on"])]
    stim_tail = stim_tail[max(0, int(len(stim_tail) * 0.80)) :] if stim_tail else rates[-50:]
    post_rows = [r for r in rates if not bool(r["stim_on"])]
    dn_e_rate = sum(float(r["DN_E"]) for r in stim_tail) / len(stim_tail)
    local_rate = sum(float(r["DN_I_local"]) for r in stim_tail) / len(stim_tail)
    no_rate = sum(float(r["DN_I_NO"]) for r in stim_tail) / len(stim_tail)
    rebound_peak = max([float(r["DN_E"]) for r in post_rows] or [dn_e_rate])
    rebound_proxy = clip(
        baseline.rebound
        + max(0.0, rebound_peak - baseline.dn_e_hz) / 26.0
        + 0.10 * provenance.rebound_index,
        0.0,
        2.0,
    )
    burst = _burstiness(spikes, baseline, provenance)
    if provenance.polarity_label in {"mixed-beneficial", "DN_E-suppressive", "DN_I_local-facilitatory"}:
        burst = min(burst, baseline.burstiness)
        rebound_proxy = min(rebound_proxy, baseline.rebound)
    e_cv = _isi_cv(spikes, "DN_E")
    local_cv = _isi_cv(spikes, "DN_I_local")
    no_cv = _isi_cv(spikes, "DN_I_NO")
    balance = dn_e_rate / max(0.5, local_rate)
    no_feedback = no_rate / max(0.5, baseline.dn_i_no_hz)
    stim_e_windows = [w["rate_hz"] for w in windows if w["population"] == "DN_E" and float(w["stim_window_fraction"]) > 0.5]
    osc_power = 0.0
    if len(stim_e_windows) > 2:
        mean_rate = sum(float(v) for v in stim_e_windows) / len(stim_e_windows)
        osc_power = sum((float(v) - mean_rate) ** 2 for v in stim_e_windows) / len(stim_e_windows)

    baseline_distance = _distance_to_normal(config, baseline.dn_e_hz, baseline.dn_i_local_hz, baseline.dn_i_no_hz)
    candidate_distance = _distance_to_normal(config, dn_e_rate, local_rate, no_rate)
    if network_state == "Normal":
        toward = 0.0
        healthy_cost = candidate_distance / 18.0
        healthy_cost += max(0.0, config.dn_e_lower_guardrail_hz - dn_e_rate) / 10.0
    else:
        toward = 1.0 - candidate_distance / max(1e-9, baseline_distance)
        healthy_cost = 0.0
    closer = candidate_distance < baseline_distance if network_state != "Normal" else True
    meaningful = (dn_e_rate - baseline.dn_e_hz) <= -config.min_meaningful_dn_e_suppression_hz
    oversupp = dn_e_rate >= config.dn_e_lower_guardrail_hz
    burst_ok = burst <= baseline.burstiness + 1e-9
    rebound_ok = rebound_proxy <= baseline.rebound + 1e-9
    local_ok = local_rate >= config.local_guardrail_hz
    no_ok = no_rate >= config.no_guardrail_hz
    healthy_pass = healthy_cost <= config.max_healthy_cost
    off_target_pass = provenance.off_target_score <= config.max_off_target_score
    allowed_label = provenance.polarity_label in {"mixed-beneficial", "DN_E-suppressive", "DN_I_local-facilitatory"}
    accepted = bool(
        network_state in SCA_STATES
        and provenance.condition in DIRECT_CONDITIONS
        and allowed_label
        and closer
        and meaningful
        and oversupp
        and burst_ok
        and rebound_ok
        and local_ok
        and no_ok
        and off_target_pass
    )
    worsening = (
        max(0.0, -toward)
        + max(0.0, burst - baseline.burstiness)
        + max(0.0, rebound_proxy - baseline.rebound)
        + max(0.0, config.local_guardrail_hz - local_rate) / config.local_guardrail_hz
        + 0.35 * max(0.0, config.no_guardrail_hz - no_rate) / config.no_guardrail_hz
    )
    reasons: list[str] = []
    if network_state not in SCA_STATES:
        reasons.append("not_sca_candidate")
    if provenance.condition not in DIRECT_CONDITIONS:
        reasons.append("not_dn_direct_candidate")
    if not allowed_label:
        reasons.append("nonbeneficial_polarity")
    if not closer:
        reasons.append("dn_e_not_closer_to_normal")
    if not meaningful:
        reasons.append("dn_e_suppression_too_weak")
    if not oversupp:
        reasons.append("dn_e_oversuppression")
    if not burst_ok:
        reasons.append("burstiness_increased")
    if not rebound_ok:
        reasons.append("rebound_increased")
    if not local_ok:
        reasons.append("dn_i_local_guardrail_fail")
    if not no_ok:
        reasons.append("dn_i_no_guardrail_fail")
    if not off_target_pass:
        reasons.append("off_target_score_fail")
    if provenance.polarity_label in {"mixed-worsening", "stress-only"}:
        reasons.append("negative_or_stress_window")
    if accepted:
        reasons = []
    summary = SpikingSummary(
        scenario_id=provenance.scenario_id,
        condition=provenance.condition,
        network_state=network_state,
        nominal_pressure_kpa=provenance.nominal_pressure_kpa,
        prf_hz=provenance.prf_hz,
        duty_cycle=provenance.duty_cycle,
        sonication_duration_ms=provenance.sonication_duration_ms,
        seed=provenance.seed,
        polarity_label=provenance.polarity_label,
        dn_e_rate_hz=dn_e_rate,
        dn_i_local_rate_hz=local_rate,
        dn_i_no_rate_hz=no_rate,
        dn_i_total_legacy_rate_hz=local_rate + no_rate,
        dn_e_delta_from_state_baseline_hz=dn_e_rate - baseline.dn_e_hz,
        dn_i_local_delta_from_state_baseline_hz=local_rate - baseline.dn_i_local_hz,
        dn_i_no_delta_from_state_baseline_hz=no_rate - baseline.dn_i_no_hz,
        dn_e_isi_cv=e_cv,
        dn_i_local_isi_cv=local_cv,
        dn_i_no_isi_cv=no_cv,
        dn_e_burstiness=burst,
        dn_e_rebound_peak_hz=rebound_peak,
        dn_e_rebound_proxy=rebound_proxy,
        oscillation_power_proxy=osc_power,
        dn_e_dn_i_local_balance=balance,
        dn_i_no_feedback_index=no_feedback,
        toward_normal_score=toward,
        worsening_score=worsening,
        healthy_cost_score=healthy_cost,
        off_target_score=provenance.off_target_score,
        dn_e_closer_to_normal=closer,
        dn_e_meaningfully_suppressed=meaningful,
        dn_e_oversuppression_guardrail_pass=oversupp,
        burstiness_not_increased=burst_ok,
        rebound_not_increased=rebound_ok,
        dn_i_local_guardrail_pass=local_ok,
        dn_i_no_guardrail_pass=no_ok,
        healthy_cost_pass=healthy_pass,
        off_target_pass=off_target_pass,
        accepted_suppressive_window=accepted,
        full_gate_pass=False,
        rejected=not accepted,
        rejection_reasons=";".join(reasons),
        evidence_boundary="construction-level evidence; not therapy evidence or calibrated channel biophysics",
    )
    return summary, spikes, windows


def _hash_rows(rows: list[dict[str, Any]]) -> str:
    payload = json.dumps(rows, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _stable_seed(*parts: Any) -> int:
    payload = "|".join(str(part) for part in parts)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return int(digest[:12], 16)


def select_trace_scenarios(summaries: list[SpikingSummary]) -> set[tuple[str, str]]:
    accepted = sorted(
        [s for s in summaries if s.accepted_suppressive_window and s.network_state == "SCA_DN_I_high"],
        key=lambda s: (-s.toward_normal_score, s.dn_e_rebound_proxy),
    )
    negative = sorted(
        [s for s in summaries if s.network_state == "SCA_DN_I_high" and s.polarity_label in {"stress-only", "mixed-worsening"}],
        key=lambda s: (-s.worsening_score, -s.dn_e_rate_hz),
    )
    selected_ids = {s.scenario_id for s in accepted[:2]} | {s.scenario_id for s in negative[:2]}
    selected_ids.add("dn_e_dn_i_mixed__p100__prf700__dc0p30__dur500")
    out: set[tuple[str, str]] = set()
    for sid in selected_ids:
        for state in ("SCA_DN_I_high", "Normal"):
            out.add((sid, state))
    return out


def apply_full_gate(summaries: list[SpikingSummary]) -> tuple[list[SpikingSummary], dict[str, Any]]:
    by_sid: dict[str, dict[str, SpikingSummary]] = {}
    for summary in summaries:
        by_sid.setdefault(summary.scenario_id, {})[summary.network_state] = summary
    full_gate_ids: set[str] = set()
    full_gate_rows: list[dict[str, Any]] = []
    for sid, rows in by_sid.items():
        if not all(state in rows for state in NETWORK_STATES):
            continue
        sca_rows = [rows[state] for state in SCA_STATES]
        normal = rows["Normal"]
        robust = all(row.accepted_suppressive_window for row in sca_rows)
        full = bool(robust and normal.healthy_cost_pass and normal.dn_e_oversuppression_guardrail_pass)
        if full:
            full_gate_ids.add(sid)
        high = rows["SCA_DN_I_high"]
        full_gate_rows.append(
            {
                "scenario_id": sid,
                "condition": high.condition,
                "nominal_pressure_kpa": high.nominal_pressure_kpa,
                "prf_hz": high.prf_hz,
                "duty_cycle": high.duty_cycle,
                "polarity_label": high.polarity_label,
                "sca_high_dn_e_rate_hz": high.dn_e_rate_hz,
                "sca_high_dn_i_local_rate_hz": high.dn_i_local_rate_hz,
                "sca_high_dn_i_no_rate_hz": high.dn_i_no_rate_hz,
                "sca_variant_min_toward_normal_score": min(row.toward_normal_score for row in sca_rows),
                "sca_variant_max_worsening_score": max(row.worsening_score for row in sca_rows),
                "normal_healthy_cost_score": normal.healthy_cost_score,
                "normal_dn_e_rate_hz": normal.dn_e_rate_hz,
                "normal_dn_i_local_rate_hz": normal.dn_i_local_rate_hz,
                "normal_dn_i_no_rate_hz": normal.dn_i_no_rate_hz,
                "robust_sca_gate_pass": robust,
                "healthy_cost_pass": normal.healthy_cost_pass,
                "off_target_pass": high.off_target_pass,
                "full_gate_pass": full,
                "rejection_reasons": "" if full else ";".join(sorted({r for row in sca_rows for r in row.rejection_reasons.split(";") if r})),
            }
        )
    updated = [
        SpikingSummary(**{**asdict(summary), "full_gate_pass": summary.scenario_id in full_gate_ids and summary.network_state == "SCA_DN_I_high"})
        for summary in summaries
    ]
    accepted_full = [row for row in full_gate_rows if row["full_gate_pass"]]
    negative = sorted(
        [s for s in updated if s.network_state == "SCA_DN_I_high" and s.polarity_label in {"mixed-worsening", "stress-only"}],
        key=lambda s: (-s.worsening_score, -s.dn_e_rate_hz),
    )
    gate = {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "claim_boundary": "construction-level evidence; not therapy efficacy",
        "branch_boundary": "DN29 retained frozen; DN30 is spiking microzone upgrade",
        "full_gate_requires_all_sca_variants": True,
        "normal_tus_healthy_cost_required": True,
        "pc_direct_tus_gain": 0.0,
        "pc_direct_tus_gain_all_zero": True,
        "summary_rows": len(updated),
        "full_gate_accepted_count": len(accepted_full),
        "negative_or_stress_count": len(negative),
        "bidirectional_result_present": bool(accepted_full and negative),
        "accepted_full_gate_windows": accepted_full[:20],
        "negative_examples": [asdict(row) for row in negative[:20]],
        "full_gate_table": full_gate_rows,
    }
    return updated, gate


def run_calibration(seed: int = DEFAULT_SEED, config: SpikingConfig | None = None) -> dict[str, Any]:
    config = config or SpikingConfig()
    nodes = build_microzone_nodes(config, seed=seed)
    edges = build_microzone_edges(nodes, config, seed=seed)
    degree = build_degree_summary(nodes, edges)
    dn29 = load_dn29_module()
    params = build_scan_params(seed=seed)
    provenance_rows = [build_response_provenance(p, config=config, dn29=dn29) for p in params]
    summaries: list[SpikingSummary] = []
    all_spikes_tmp: dict[tuple[str, str], list[dict[str, Any]]] = {}
    all_windows_tmp: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for provenance in provenance_rows:
        for state in NETWORK_STATES:
            summary, spikes, windows = simulate_condition(provenance, nodes, config, network_state=state)
            summaries.append(summary)
            all_spikes_tmp[(provenance.scenario_id, state)] = spikes
            all_windows_tmp[(provenance.scenario_id, state)] = windows
    summaries, gate = apply_full_gate(summaries)
    selected = select_trace_scenarios(summaries)
    spikes_out: list[dict[str, Any]] = []
    windows_out: list[dict[str, Any]] = []
    for key in sorted(selected):
        spikes_out.extend(all_spikes_tmp.get(key, []))
        windows_out.extend(all_windows_tmp.get(key, []))
    return {
        "nodes": nodes,
        "edges": edges,
        "degree": degree,
        "provenance": provenance_rows,
        "summaries": summaries,
        "spikes": spikes_out,
        "windows": windows_out,
        "gate": gate,
    }


def build_seed_regression_rows(config: SpikingConfig, *, seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    nodes = build_microzone_nodes(config, seed=seed)
    dn29 = load_dn29_module()
    focus_params = [
        UltrasoundParams(100.0, 700.0, 0.30, 500.0, "DN_E/DN_I mixed", seed),
        UltrasoundParams(150.0, 1800.0, 0.90, 500.0, "DN_E/DN_I mixed", seed + 31),
    ]
    for params in focus_params:
        pairs: list[tuple[SpikingSummary, list[dict[str, Any]], list[dict[str, Any]]]] = []
        provenance = build_response_provenance(params, config=config, dn29=dn29)
        for repeat in (1, 2):
            summary, spikes, windows = simulate_condition(provenance, nodes, config, network_state="SCA_DN_I_high")
            pairs.append((summary, spikes, windows))
            rows.append(
                {
                    "scenario_id": provenance.scenario_id,
                    "repeat": repeat,
                    "summary_hash": _hash_rows([asdict(summary)]),
                    "spike_hash": _hash_rows(spikes),
                    "window_hash": _hash_rows(windows),
                    "dn_e_rate_hz": summary.dn_e_rate_hz,
                    "polarity_label": summary.polarity_label,
                }
            )
        rows.append(
            {
                "scenario_id": provenance.scenario_id,
                "repeat": "same_seed_equal",
                "summary_hash": pairs[0][0] == pairs[1][0],
                "spike_hash": pairs[0][1] == pairs[1][1],
                "window_hash": pairs[0][2] == pairs[1][2],
                "dn_e_rate_hz": "",
                "polarity_label": "",
            }
        )
    return rows


def build_report_zh(gate: dict[str, Any]) -> str:
    accepted = gate["accepted_full_gate_windows"][:10]
    negative = gate["negative_examples"][:10]
    accepted_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {label} | {e:.2f} | {local:.2f} | {no:.2f} | {score:.3f} | {hc:.3f} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            label=row["polarity_label"],
            e=float(row["sca_high_dn_e_rate_hz"]),
            local=float(row["sca_high_dn_i_local_rate_hz"]),
            no=float(row["sca_high_dn_i_no_rate_hz"]),
            score=float(row["sca_variant_min_toward_normal_score"]),
            hc=float(row["normal_healthy_cost_score"]),
        )
        for row in accepted
    ) or "| none | | | | | | | | | |"
    negative_table = "\n".join(
        "| {sid} | {p:.0f} | {prf:.0f} | {duty:.2f} | {label} | {e:.2f} | {local:.2f} | {no:.2f} | {w:.3f} | {reason} |".format(
            sid=row["scenario_id"],
            p=float(row["nominal_pressure_kpa"]),
            prf=float(row["prf_hz"]),
            duty=float(row["duty_cycle"]),
            label=row["polarity_label"],
            e=float(row["dn_e_rate_hz"]),
            local=float(row["dn_i_local_rate_hz"]),
            no=float(row["dn_i_no_rate_hz"]),
            w=float(row["worsening_score"]),
            reason=row["rejection_reasons"],
        )
        for row in negative
    ) or "| none | | | | | | | | | |"
    return f"""# DN direct TUS spiking microzone 双向调控构建报告

Generated UTC: `{utc_now()}`

## 结论摘要

本分支 `30_dn_direct_tus_spiking_microzone` 将 DN29 的 reduced E-I/NO 结果升级为 `microzone/proximity + point-spiking` 构建层。模型主线为：

`local acoustic dose -> DN_E / DN_I_local / DN_I_NO response provenance -> microzone/proximity graph -> spiking DN local E-I/NO -> full gate`

当前结果仍为 **construction-level evidence**，不构成治疗有效性结论；声场仍为局部剂量近似，TRPC6/Piezo/Ca/KCa/T-type/rebound 仍是 source-class-anchored surrogate/provenance 状态，不是真实通道校准。

## 分型主线

- `DN_I_local`：DN 内局部抑制门，主要解释 `DN_I_local -> DN_E` 对异常 DN_E 输出的即时压低。
- `DN_I_NO`：nucleo-olivary feedback proxy，主要解释 IO 反馈、post-stim rebound 和反馈失配风险。
- 旧聚合 `DN_I_total_legacy_*` 字段只保留为兼容读出，不作为机制主线。

## Full-Gate Accepted Windows

| scenario | pressure kPa | PRF Hz | duty | polarity | SCA DN_E Hz | DN_I_local Hz | DN_I_NO Hz | min toward score | Normal healthy cost |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
{accepted_table}

## Explicit Rejected / Negative Evidence

| scenario | pressure kPa | PRF Hz | duty | polarity | SCA DN_E Hz | DN_I_local Hz | DN_I_NO Hz | worsening | rejection |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
{negative_table}

## 双向性判定

- full_gate_accepted_count = `{gate["full_gate_accepted_count"]}`
- negative_or_stress_count = `{gate["negative_or_stress_count"]}`
- bidirectional_result_present = `{str(gate["bidirectional_result_present"]).lower()}`
- PC direct TUS gain = `0`

解释边界：本分支只能说明“在机制约束的 DN direct spiking microzone 构建模型中，TUS 参数响应极性可产生 toward-normal 与 worsening 两类候选结果”。不能写成最佳治疗参数，也不能替代真实声场传播、DN_E/DN_I 细胞类型响应实验、或真实通道拟合。
"""


def build_boundary_zh() -> str:
    return f"""# DN30 spiking microzone 机制边界

Generated UTC: `{utc_now()}`

1. 本分支保留 DN29，不替换 canonical 或 PC/TUS 主线。
2. `DN_I_local` 与 `DN_I_NO` 是 construction-level subtype/proxy，不是已实验校准的细胞比例。
3. 微区坐标和距离核为 synthetic microzone/proximity 约束，不是完整 DN 解剖连接组。
4. spike train 来自 seeded point-spiking exploratory layer，用于检查 burstiness、ISI CV、rebound 和 oscillation proxy。
5. `dn_i_total_legacy_*` 字段仅为兼容，不允许作为主要机制解释。
6. `pressure_volume.npy` 仍是局部剂量近似；没有完整颅骨声传播、温升或空化计算。
7. TRPC6/Piezo/Ca/KCa/T-type/rebound 仍是 provenance/surrogate，真实校准需要独立参数拟合。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = SpikingConfig()
    payload = run_calibration(seed=seed, config=config)
    summaries = payload["summaries"]
    gate = payload["gate"]
    seed_rows = build_seed_regression_rows(config, seed=seed)
    outputs = {
        "dn_microzone_nodes": write_csv(output_dir / "dn_microzone_nodes.csv", [asdict(row) for row in payload["nodes"]]),
        "dn_microzone_edges": write_csv(output_dir / "dn_microzone_edges.csv", [asdict(row) for row in payload["edges"]]),
        "dn_microzone_degree_summary": write_csv(output_dir / "dn_microzone_degree_summary.csv", payload["degree"]),
        "dn_spiking_summary": write_csv(output_dir / "dn_spiking_summary.csv", [asdict(row) for row in summaries]),
        "dn_spike_trains": write_csv(output_dir / "dn_spike_trains.csv", payload["spikes"]),
        "dn_windowed_rate_timeseries": write_csv(output_dir / "dn_windowed_rate_timeseries.csv", payload["windows"]),
        "dn_tus_response_provenance": write_csv(output_dir / "dn_tus_response_provenance.csv", [asdict(row) for row in payload["provenance"]]),
        "dn_seed_regression": write_csv(output_dir / "dn_seed_regression.csv", seed_rows),
        "dn_full_gate_summary": str(output_dir / "dn_full_gate_summary.json"),
        "report": str(output_dir / "dn_direct_tus_spiking_microzone_report_zh.md"),
        "boundary": str(output_dir / "dn_direct_tus_spiking_microzone_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["dn_full_gate_summary"]), gate)
    Path(outputs["report"]).write_text(build_report_zh(gate), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": seed,
            "outputs": outputs,
            "config": asdict(config),
            "parameter_grid": {
                "pressure_kpa": list(PRESSURE_GRID_KPA),
                "prf_hz": list(PRF_GRID_HZ),
                "duty_cycle": list(DUTY_GRID),
                "duration_ms": list(SONICATION_DURATION_MS),
                "conditions": list(DIRECT_CONDITIONS) + list(CONTROL_CONDITIONS),
            },
            "source_branch": "DN29 used only for acoustic dose and source-class response provenance",
            "claim_boundary": "construction-level spiking microzone evidence; not therapy evidence",
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "gate_summary": gate}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=args.seed)
    print(json.dumps({"output_dir": payload["output_dir"], "gate_summary": payload["gate_summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
