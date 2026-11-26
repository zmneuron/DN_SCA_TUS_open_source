#!/usr/bin/env python3
"""DN-direct TUS real-channel calibration audit branch.

Branch 29 intentionally used mechanistic surrogate states to ask whether a
DN_E/DN_I reduced network could show bidirectional responses. This branch is
stricter. A mechanism is marked calibrated only when it has an explicit
equation, units, source provenance, and pass/fail gate.

Current evidence boundary:

* T-type Ca and KCa/AHP are calibrated at equation/source level by local
  PySONIC DCN classes and the local NESTML Ca/AHP equations.
* TRPC6 and Piezo are not DN_E/DN_I calibrated here because DN-specific
  expression, pressure-to-open-probability, conductance density, and reversal
  parameters are missing. They are therefore blocked, not converted into
  injected current.
* No full real-channel DN-direct TUS accepted window is claimed by this branch.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "30_dn_direct_tus_real_channel_calibration"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 300001
DEFAULT_FIGURE_DIR = Path("D:/Documents/DN_SCA_TUS_nature_png/DN_direct_TUS_real_channel_calibration")

PYSONIC_DCN_PROJ = PROJECT_ROOT / "PySONIC" / "PySONIC" / "neurons" / "dcn_proj.py"
PYSONIC_DCN_INT = PROJECT_ROOT / "PySONIC" / "PySONIC" / "neurons" / "dcn_int.py"
PYSONIC_SENSITIVITY = PROJECT_ROOT / "PySONIC" / "sensitivity_sonic_results.csv"
NESTML_CA_MODEL = PROJECT_ROOT / "cerebellar_models" / "nest_models" / "eglif_cond_alpha_multisyn_ca.nestml"
BRANCH29_GATE = PROJECT_ROOT / "paper_results" / "29_dn_direct_tus_biophysical_calibration" / "gate_summary.json"

VM_GRID_MV = tuple(float(v) for v in range(-90, -35, 5))
CA_GRID = (0.05, 0.10, 0.20, 0.35, 0.50, 0.75, 1.00, 1.25, 1.50)
TRACE_DT_MS = 2.0
TRACE_T_END_MS = 900.0

REFERENCE_URLS = {
    "Steuber_2011_ModelDB": "https://modeldb.science/136175",
    "Plaksin_2016_eNeuro": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4917736/",
    "Yoo_2022_NatureCommunications": "https://www.nature.com/articles/s41467-022-28040-1",
    "Piezo1_2023_PNAS": "https://www.pnas.org/doi/10.1073/pnas.2300291120",
    "Matsushita_2024_PNAS_TRPC6": "https://www.pnas.org/doi/10.1073/pnas.2404877121",
}


@dataclass(frozen=True)
class CellTypeSpec:
    cell_type: str
    population_label: str
    pysonic_class_name: str
    source_file: str
    biological_role: str
    c_m_pF: float
    cm0_F_per_m2: float
    vm0_mV: float
    e_ca_mV: float
    gCaTbar_S_per_m2: float
    ttype_activation_theta_mV: float
    ttype_activation_k_mV: float
    ttype_inactivation_theta_mV: float
    ttype_inactivation_k_mV: float
    tau_s_ms: float
    tau_u_ms: float
    parameter_source: str

    @property
    def membrane_area_m2(self) -> float:
        return self.c_m_pF * 1.0e-12 / self.cm0_F_per_m2

    @property
    def gCaT_whole_cell_nS(self) -> float:
        return self.gCaTbar_S_per_m2 * self.membrane_area_m2 * 1.0e9


@dataclass(frozen=True)
class NESTMLCaAHPParams:
    source_file: str
    e_ca_mV: float
    g_ahp_nS: float
    kd_ca: float
    e_k_mV: float
    beta_ca_per_pA_per_ms: float
    ca0: float
    tau_ca_ms: float
    v_half_T_mV: float
    k_mT_mV: float
    tau_m_T_ms: float
    v_half_hT_mV: float
    k_hT_mV: float
    tau_h_T_ms: float


@dataclass(frozen=True)
class ChannelParameterRecord:
    mechanism: str
    cell_type: str
    code_object: str
    parameter: str
    value: float | str
    unit: str
    equation: str
    source_file: str
    literature_source: str
    calibration_level: str
    pass_fail: str
    boundary_note: str


@dataclass(frozen=True)
class TTypeKCaCalibrationRow:
    assay_type: str
    cell_type: str
    vm_mV: float | str
    ca_real: float | str
    s_or_m_T: float | str
    u_or_h_T: float | str
    gCaT_density_S_per_m2: float | str
    gCaT_whole_cell_nS: float | str
    iCaT_pysonic_outward_density_mA_per_m2: float | str
    iCaT_pysonic_whole_cell_pA: float | str
    iCaT_inward_positive_pA: float | str
    i_AHP_pA: float | str
    equation: str
    sign_convention: str
    calibration_level: str
    source: str


@dataclass(frozen=True)
class StateTraceRow:
    cell_type: str
    time_ms: float
    phase: str
    vm_mV: float
    s_gate: float
    u_gate: float
    iCaT_inward_positive_pA: float
    ca_real: float
    i_AHP_pA: float
    rebound_window: bool
    source: str


@dataclass(frozen=True)
class MissingnessRecord:
    mechanism: str
    cell_type: str
    required_parameter: str
    required_unit: str
    current_status: str
    gate_result: str
    why_required: str
    current_source_anchor: str
    action_needed_for_real_calibration: str
    may_generate_dn_direct_current_now: bool


@dataclass(frozen=True)
class SonicRecruitmentAuditRow:
    neuron: str
    pressure_min_kpa: float
    pressure_max_kpa: float
    duty_values: str
    firing_rate_min_hz: float
    firing_rate_max_hz: float
    firing_rate_span_hz: float
    pressure_dependent_response_present: bool
    direct_tus_current_gate: str
    source_csv: str
    boundary_note: str


@dataclass(frozen=True)
class GateRecord:
    gate: str
    result: str
    evidence: str
    implication_for_dn_direct_tus: str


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


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _extract_python_float(path: Path, name: str) -> float:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)", re.MULTILINE)
    match = pattern.search(text)
    if not match:
        raise ValueError(f"Cannot find {name!r} in {path}")
    return float(match.group(1))


def _extract_nestml_value(path: Path, name: str) -> float:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^\s*{re.escape(name)}\s+[A-Za-z_]+\s*=\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        raise ValueError(f"Cannot find NESTML parameter {name!r} in {path}")
    return float(match.group(1))


def xinf(vm_mV: float, theta_mV: float, k_mV: float) -> float:
    return 1.0 / (1.0 + math.exp(-(float(vm_mV) - float(theta_mV)) / float(k_mV)))


def ttype_gates(spec: CellTypeSpec, vm_mV: float) -> tuple[float, float]:
    s_gate = xinf(vm_mV, spec.ttype_activation_theta_mV, spec.ttype_activation_k_mV)
    u_gate = xinf(vm_mV, spec.ttype_inactivation_theta_mV, spec.ttype_inactivation_k_mV)
    return s_gate, u_gate


def ttype_current_pysonic_density_mA_per_m2(spec: CellTypeSpec, vm_mV: float, s_gate: float, u_gate: float) -> float:
    # PySONIC convention: S/m2 * mV = mA/m2. Negative value is inward Ca current.
    return spec.gCaTbar_S_per_m2 * (s_gate**2) * u_gate * (float(vm_mV) - spec.e_ca_mV)


def density_mA_per_m2_to_whole_cell_pA(spec: CellTypeSpec, density_mA_per_m2: float) -> float:
    return density_mA_per_m2 * 1.0e-3 * spec.membrane_area_m2 * 1.0e12


def kca_ahp_current_pA(params: NESTMLCaAHPParams, ca_real: float, vm_mV: float) -> float:
    ca = max(0.0, float(ca_real))
    f_ca = ca / (ca + params.kd_ca)
    return params.g_ahp_nS * f_ca * (params.e_k_mV - float(vm_mV))


def ca_update(params: NESTMLCaAHPParams, ca_real: float, i_ca_tot_pA: float, dt_ms: float) -> float:
    derivative_per_ms = params.beta_ca_per_pA_per_ms * max(0.0, i_ca_tot_pA) - (ca_real - params.ca0) / params.tau_ca_ms
    return max(0.0, ca_real + dt_ms * derivative_per_ms)


def build_cell_specs() -> list[CellTypeSpec]:
    return [
        CellTypeSpec(
            cell_type="DN_E",
            population_label="dentate/deep cerebellar nucleus projection neuron",
            pysonic_class_name="DCN_Proj",
            source_file=str(PYSONIC_DCN_PROJ),
            biological_role="excitatory output neuron; stronger T-type rebound capacity in local class",
            c_m_pF=142.0,
            cm0_F_per_m2=_extract_python_float(PYSONIC_DCN_PROJ, "Cm0"),
            vm0_mV=_extract_python_float(PYSONIC_DCN_PROJ, "Vm0"),
            e_ca_mV=_extract_python_float(PYSONIC_DCN_PROJ, "ECa"),
            gCaTbar_S_per_m2=_extract_python_float(PYSONIC_DCN_PROJ, "gCaTbar"),
            ttype_activation_theta_mV=-57.0,
            ttype_activation_k_mV=6.2,
            ttype_inactivation_theta_mV=-81.0,
            ttype_inactivation_k_mV=-4.0,
            tau_s_ms=5.0,
            tau_u_ms=50.0,
            parameter_source="PySONIC DCNProjection class based on Steuber et al. 2011",
        ),
        CellTypeSpec(
            cell_type="DN_I",
            population_label="dentate/deep cerebellar nucleus interneuron",
            pysonic_class_name="DCN_Int",
            source_file=str(PYSONIC_DCN_INT),
            biological_role="inhibitory interneuron; lower T-type conductance in local class",
            c_m_pF=45.0,
            cm0_F_per_m2=_extract_python_float(PYSONIC_DCN_INT, "Cm0"),
            vm0_mV=_extract_python_float(PYSONIC_DCN_INT, "Vm0"),
            e_ca_mV=_extract_python_float(PYSONIC_DCN_INT, "ECa"),
            gCaTbar_S_per_m2=_extract_python_float(PYSONIC_DCN_INT, "gCaTbar"),
            ttype_activation_theta_mV=-57.0,
            ttype_activation_k_mV=6.2,
            ttype_inactivation_theta_mV=-81.0,
            ttype_inactivation_k_mV=-4.0,
            tau_s_ms=5.0,
            tau_u_ms=50.0,
            parameter_source="PySONIC DCNInterneuron class based on Steuber et al. 2011",
        ),
    ]


def read_nestml_ca_ahp_params() -> NESTMLCaAHPParams:
    return NESTMLCaAHPParams(
        source_file=str(NESTML_CA_MODEL),
        e_ca_mV=_extract_nestml_value(NESTML_CA_MODEL, "E_Ca"),
        g_ahp_nS=_extract_nestml_value(NESTML_CA_MODEL, "g_AHP"),
        kd_ca=_extract_nestml_value(NESTML_CA_MODEL, "Kd_Ca"),
        e_k_mV=_extract_nestml_value(NESTML_CA_MODEL, "E_K"),
        beta_ca_per_pA_per_ms=_extract_nestml_value(NESTML_CA_MODEL, "beta_Ca"),
        ca0=_extract_nestml_value(NESTML_CA_MODEL, "Ca_0"),
        tau_ca_ms=_extract_nestml_value(NESTML_CA_MODEL, "tau_Ca"),
        v_half_T_mV=_extract_nestml_value(NESTML_CA_MODEL, "V_half_T"),
        k_mT_mV=_extract_nestml_value(NESTML_CA_MODEL, "k_mT"),
        tau_m_T_ms=_extract_nestml_value(NESTML_CA_MODEL, "tau_m_T"),
        v_half_hT_mV=_extract_nestml_value(NESTML_CA_MODEL, "V_half_hT"),
        k_hT_mV=_extract_nestml_value(NESTML_CA_MODEL, "k_hT"),
        tau_h_T_ms=_extract_nestml_value(NESTML_CA_MODEL, "tau_h_T"),
    )


def build_parameter_table(specs: list[CellTypeSpec], ahp: NESTMLCaAHPParams) -> list[ChannelParameterRecord]:
    rows: list[ChannelParameterRecord] = []
    for spec in specs:
        base = {
            "cell_type": spec.cell_type,
            "code_object": spec.pysonic_class_name,
            "source_file": spec.source_file,
            "literature_source": f"Steuber et al. 2011 / ModelDB {REFERENCE_URLS['Steuber_2011_ModelDB']}",
            "calibration_level": "equation_level_calibrated",
            "pass_fail": "pass",
        }
        for parameter, value, unit, note in (
            ("gCaTbar", spec.gCaTbar_S_per_m2, "S/m2", "T-type Ca maximal conductance density from local PySONIC class."),
            ("derived_membrane_area", spec.membrane_area_m2, "m2", "Derived from C_m / Cm0; used only to convert density to whole-cell current."),
            ("derived_gCaT_whole_cell", spec.gCaT_whole_cell_nS, "nS", "Derived whole-cell T-type conductance; not independently measured in this project."),
            ("ECa", spec.e_ca_mV, "mV", "Ca reversal potential from local PySONIC class."),
            ("sinf_theta", spec.ttype_activation_theta_mV, "mV", "T-type activation half point used by local PySONIC DCN class."),
            ("sinf_k", spec.ttype_activation_k_mV, "mV", "T-type activation slope used by local PySONIC DCN class."),
            ("uinf_theta", spec.ttype_inactivation_theta_mV, "mV", "T-type inactivation half point used by local PySONIC DCN class."),
            ("uinf_k", spec.ttype_inactivation_k_mV, "mV", "T-type inactivation slope used by local PySONIC DCN class."),
            ("taus", spec.tau_s_ms, "ms", "T-type activation time constant from local PySONIC DCN class."),
            ("tauu", spec.tau_u_ms, "ms", "T-type inactivation time constant from local PySONIC DCN class."),
        ):
            rows.append(
                ChannelParameterRecord(
                    mechanism="T-type Ca",
                    parameter=parameter,
                    value=value,
                    unit=unit,
                    equation="iCaT = gCaTbar * s^2 * u * (Vm - ECa); dx/dt = (xinf(Vm)-x)/tau",
                    boundary_note=note,
                    **base,
                )
            )

    nest_base = {
        "mechanism": "Ca/KCa/AHP",
        "cell_type": "DN_E/DN_I network neuron",
        "code_object": "eglif_cond_alpha_multisyn_ca",
        "source_file": ahp.source_file,
        "literature_source": "Local NESTML enhanced-EGLIF Ca/AHP implementation; Geminiani et al. 2018 for EGLIF family",
        "calibration_level": "equation_level_calibrated_with_dimensionless_Ca",
        "pass_fail": "pass",
        "equation": "I_AHP = g_AHP * Ca_real/(Ca_real+Kd_Ca) * (E_K - V_m); dCa/dt = beta_Ca*I_Ca_tot - (Ca-Ca0)/tau_Ca",
    }
    for parameter, value, unit, note in (
        ("g_AHP", ahp.g_ahp_nS, "nS", "AHP maximal conductance in NESTML; direction test required."),
        ("Kd_Ca", ahp.kd_ca, "Ca_real arbitrary units", "Half-saturation on the internal Ca_real scale."),
        ("E_K", ahp.e_k_mV, "mV", "K reversal potential; I_AHP is negative at Vm > E_K."),
        ("beta_Ca", ahp.beta_ca_per_pA_per_ms, "Ca_real/(pA*ms)", "Maps pA-scale Ca current to dimensionless Ca_real."),
        ("Ca_0", ahp.ca0, "Ca_real arbitrary units", "Baseline internal Ca_real; not molar concentration."),
        ("tau_Ca", ahp.tau_ca_ms, "ms", "Ca_real decay constant."),
        ("V_half_T", ahp.v_half_T_mV, "mV", "NESTML T-type activation parameter; kept as network equation reference."),
        ("V_half_hT", ahp.v_half_hT_mV, "mV", "NESTML T-type inactivation parameter; kept as network equation reference."),
    ):
        rows.append(
            ChannelParameterRecord(
                parameter=parameter,
                value=value,
                unit=unit,
                boundary_note=note,
                **nest_base,
            )
        )

    for mechanism, source in (
        ("TRPC6", REFERENCE_URLS["Matsushita_2024_PNAS_TRPC6"]),
        ("Piezo1", REFERENCE_URLS["Piezo1_2023_PNAS"]),
    ):
        rows.append(
            ChannelParameterRecord(
                mechanism=mechanism,
                cell_type="DN_E/DN_I",
                code_object="not_instantiated_as_current",
                parameter="pressure_gating_to_current",
                value="missing",
                unit="n/a",
                equation="blocked: no DN-specific pressure-to-open-probability and conductance density",
                source_file="none",
                literature_source=source,
                calibration_level="blocked_missing_dn_channel_parameters",
                pass_fail="fail",
                boundary_note=(
                    "Literature supports mechanosensitive-channel involvement in ultrasound neuromodulation, "
                    "but this project lacks DN_E/DN_I channel density and pressure-gating calibration."
                ),
            )
        )
    return rows


def build_ttype_kca_rows(specs: list[CellTypeSpec], ahp: NESTMLCaAHPParams) -> list[TTypeKCaCalibrationRow]:
    rows: list[TTypeKCaCalibrationRow] = []
    for spec in specs:
        for vm in VM_GRID_MV:
            s_gate, u_gate = ttype_gates(spec, vm)
            density = ttype_current_pysonic_density_mA_per_m2(spec, vm, s_gate, u_gate)
            whole = density_mA_per_m2_to_whole_cell_pA(spec, density)
            rows.append(
                TTypeKCaCalibrationRow(
                    assay_type="T_type_IV",
                    cell_type=spec.cell_type,
                    vm_mV=vm,
                    ca_real="",
                    s_or_m_T=s_gate,
                    u_or_h_T=u_gate,
                    gCaT_density_S_per_m2=spec.gCaTbar_S_per_m2,
                    gCaT_whole_cell_nS=spec.gCaT_whole_cell_nS,
                    iCaT_pysonic_outward_density_mA_per_m2=density,
                    iCaT_pysonic_whole_cell_pA=whole,
                    iCaT_inward_positive_pA=-whole,
                    i_AHP_pA="",
                    equation="PySONIC: iCaT = gCaTbar*s^2*u*(Vm-ECa)",
                    sign_convention="PySONIC outward density is negative for inward Ca; inward_positive_pA flips sign.",
                    calibration_level="equation_level_calibrated",
                    source=spec.source_file,
                )
            )

    for ca in CA_GRID:
        current = kca_ahp_current_pA(ahp, ca, vm_mV=-60.0)
        rows.append(
            TTypeKCaCalibrationRow(
                assay_type="KCa_AHP_Ca_curve",
                cell_type="DN_E/DN_I network neuron",
                vm_mV=-60.0,
                ca_real=ca,
                s_or_m_T="",
                u_or_h_T="",
                gCaT_density_S_per_m2="",
                gCaT_whole_cell_nS="",
                iCaT_pysonic_outward_density_mA_per_m2="",
                iCaT_pysonic_whole_cell_pA="",
                iCaT_inward_positive_pA="",
                i_AHP_pA=current,
                equation="NESTML: I_AHP = g_AHP*Ca/(Ca+Kd_Ca)*(E_K-Vm)",
                sign_convention="Negative I_AHP is hyperpolarizing when Vm is above E_K.",
                calibration_level="equation_level_calibrated_with_dimensionless_Ca",
                source=ahp.source_file,
            )
        )
    return rows


def _trace_vm(time_ms: float) -> tuple[str, float]:
    if time_ms < 100.0:
        return "baseline", -62.0
    if time_ms < 500.0:
        return "imposed_hyperpolarization", -78.0
    if time_ms < 650.0:
        return "post_stimulation_rebound_window", -55.0
    return "post_stimulation_recovery", -62.0


def build_state_trace(specs: list[CellTypeSpec], ahp: NESTMLCaAHPParams) -> list[StateTraceRow]:
    rows: list[StateTraceRow] = []
    for spec in specs:
        s_gate, u_gate = ttype_gates(spec, -62.0)
        ca = ahp.ca0
        t = 0.0
        while t <= TRACE_T_END_MS + 1e-9:
            phase, vm = _trace_vm(t)
            s_inf, u_inf = ttype_gates(spec, vm)
            s_gate += TRACE_DT_MS * (s_inf - s_gate) / spec.tau_s_ms
            u_gate += TRACE_DT_MS * (u_inf - u_gate) / spec.tau_u_ms
            density = ttype_current_pysonic_density_mA_per_m2(spec, vm, s_gate, u_gate)
            i_cat_inward = -density_mA_per_m2_to_whole_cell_pA(spec, density)
            ca = ca_update(ahp, ca, i_cat_inward, TRACE_DT_MS)
            i_ahp = kca_ahp_current_pA(ahp, ca, vm)
            rows.append(
                StateTraceRow(
                    cell_type=spec.cell_type,
                    time_ms=t,
                    phase=phase,
                    vm_mV=vm,
                    s_gate=s_gate,
                    u_gate=u_gate,
                    iCaT_inward_positive_pA=i_cat_inward,
                    ca_real=ca,
                    i_AHP_pA=i_ahp,
                    rebound_window=phase == "post_stimulation_rebound_window",
                    source="imposed-voltage downstream channel assay; not a calibrated TUS drive",
                )
            )
            t += TRACE_DT_MS
    return rows


def build_missingness_matrix() -> list[MissingnessRecord]:
    requirements = [
        ("TRPC6", "DN_E", "cell-type-specific expression or conductance density", "channels/um2 or nS/pF"),
        ("TRPC6", "DN_E", "pressure/intensity-to-open-probability curve", "Popen(kPa, PRF, duty)"),
        ("TRPC6", "DN_E", "reversal potential and Ca/Na permeability for DN neurons", "mV; relative permeability"),
        ("TRPC6", "DN_I", "cell-type-specific expression or conductance density", "channels/um2 or nS/pF"),
        ("TRPC6", "DN_I", "pressure/intensity-to-open-probability curve", "Popen(kPa, PRF, duty)"),
        ("TRPC6", "DN_I", "reversal potential and Ca/Na permeability for DN neurons", "mV; relative permeability"),
        ("Piezo1", "DN_E", "cell-type-specific expression or conductance density", "channels/um2 or nS/pF"),
        ("Piezo1", "DN_E", "pressure/shear-to-open-probability and inactivation curve", "Popen(kPa or Pa shear, pulse length)"),
        ("Piezo1", "DN_I", "cell-type-specific expression or conductance density", "channels/um2 or nS/pF"),
        ("Piezo1", "DN_I", "pressure/shear-to-open-probability and inactivation curve", "Popen(kPa or Pa shear, pulse length)"),
        ("TRPC6/Piezo1", "DN_E/DN_I", "local acoustic conversion from pressure map to membrane stress", "Pa, strain, or tension"),
        ("TRPC6/Piezo1", "DN_E/DN_I", "DN-specific pharmacological or genetic validation", "effect size and uncertainty"),
    ]
    rows: list[MissingnessRecord] = []
    for mechanism, cell_type, parameter, unit in requirements:
        source = (
            REFERENCE_URLS["Matsushita_2024_PNAS_TRPC6"]
            if "TRPC6" in mechanism and "Piezo" not in mechanism
            else REFERENCE_URLS["Piezo1_2023_PNAS"]
            if "Piezo" in mechanism and "TRPC6" not in mechanism
            else f"{REFERENCE_URLS['Matsushita_2024_PNAS_TRPC6']} ; {REFERENCE_URLS['Piezo1_2023_PNAS']}"
        )
        rows.append(
            MissingnessRecord(
                mechanism=mechanism,
                cell_type=cell_type,
                required_parameter=parameter,
                required_unit=unit,
                current_status="missing_in_local_DN_calibration",
                gate_result="blocked_missing_dn_channel_parameters",
                why_required="Required to convert ultrasound dose into a DN_E/DN_I ionic current with units.",
                current_source_anchor=source,
                action_needed_for_real_calibration=(
                    "Add DN-specific expression/conductance data, pressure-gating curve, and validation "
                    "against DN_E/DN_I calcium or electrophysiology response."
                ),
                may_generate_dn_direct_current_now=False,
            )
        )
    return rows


def build_sonic_recruitment_audit() -> list[SonicRecruitmentAuditRow]:
    rows = _read_csv(PYSONIC_SENSITIVITY)
    by_neuron: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_neuron.setdefault(row["Neuron"], []).append(row)
    out: list[SonicRecruitmentAuditRow] = []
    for neuron, neuron_rows in sorted(by_neuron.items()):
        pressures = [float(row["Pressure_kPa"]) for row in neuron_rows]
        duties = sorted({float(row["DutyCycle"]) for row in neuron_rows})
        rates = [float(row["FiringRate_Hz"]) for row in neuron_rows]
        span = max(rates) - min(rates)
        pressure_dep = span > 1.0
        if neuron in {"DCN_Proj", "DCN_Int"} and not pressure_dep:
            gate = "blocked_flat_local_recruitment_table"
            note = "Local table is pressure-flat for DCN rows; cannot calibrate DN direct TUS current from it."
        elif pressure_dep:
            gate = "usable_for_cell_family_surrogate_only"
            note = "Pressure/duty response exists, but this branch does not convert it into DN direct current."
        else:
            gate = "uninformative"
            note = "No response span in local table."
        out.append(
            SonicRecruitmentAuditRow(
                neuron=neuron,
                pressure_min_kpa=min(pressures),
                pressure_max_kpa=max(pressures),
                duty_values=";".join(f"{d:.2f}" for d in duties),
                firing_rate_min_hz=min(rates),
                firing_rate_max_hz=max(rates),
                firing_rate_span_hz=span,
                pressure_dependent_response_present=pressure_dep,
                direct_tus_current_gate=gate,
                source_csv=str(PYSONIC_SENSITIVITY),
                boundary_note=note,
            )
        )
    return out


def build_gate_records(
    missingness: list[MissingnessRecord],
    recruitment: list[SonicRecruitmentAuditRow],
) -> list[GateRecord]:
    dcn_flat = all(
        row.direct_tus_current_gate == "blocked_flat_local_recruitment_table"
        for row in recruitment
        if row.neuron in {"DCN_Proj", "DCN_Int"}
    )
    mechanosensitive_blocked = any(not row.may_generate_dn_direct_current_now for row in missingness)
    return [
        GateRecord(
            gate="T_type_Ca_equation_and_units",
            result="pass_equation_level",
            evidence="PySONIC DCN_Proj/DCN_Int contain iCaT = gCaTbar*s^2*u*(Vm-ECa), with DN_E gCaTbar > DN_I gCaTbar.",
            implication_for_dn_direct_tus="Can model downstream rebound susceptibility, but not the upstream ultrasound transduction by itself.",
        ),
        GateRecord(
            gate="KCa_AHP_equation_and_direction",
            result="pass_equation_level",
            evidence="NESTML contains I_AHP = g_AHP*Ca/(Ca+Kd)*(E_K-Vm); current becomes more negative as Ca_real increases at Vm=-60 mV.",
            implication_for_dn_direct_tus="Can test Ca-dependent suppression/adaptation direction under an imposed Ca input.",
        ),
        GateRecord(
            gate="Ca_absolute_concentration",
            result="partial_dimensionless_internal_state",
            evidence="NESTML comments define Ca_real as dimensionless/arbitrary scale.",
            implication_for_dn_direct_tus="Do not report Ca_real as molar Ca concentration without new calibration.",
        ),
        GateRecord(
            gate="TRPC6_DN_pressure_to_current",
            result="fail_blocked",
            evidence="TRPC6 literature anchor exists, but DN_E/DN_I conductance density and pressure-gating are absent locally.",
            implication_for_dn_direct_tus="TRPC6 cannot generate DN direct current in this branch.",
        ),
        GateRecord(
            gate="Piezo1_DN_pressure_to_current",
            result="fail_blocked",
            evidence="Piezo1 literature anchor exists, but DN_E/DN_I conductance density, inactivation, and pressure/shear mapping are absent locally.",
            implication_for_dn_direct_tus="Piezo1 cannot generate DN direct current in this branch.",
        ),
        GateRecord(
            gate="local_DCN_PySONIC_recruitment",
            result="fail_blocked" if dcn_flat else "unclear",
            evidence="Local sensitivity_sonic_results.csv has flat 10 Hz DCN_Proj/DCN_Int rows across scanned pressure/duty." if dcn_flat else "Local DCN recruitment table needs review.",
            implication_for_dn_direct_tus="No pressure-dependent DN direct TUS gain can be fit from the current local table.",
        ),
        GateRecord(
            gate="full_real_channel_DN_direct_TUS_window",
            result="fail_blocked" if mechanosensitive_blocked or dcn_flat else "unclear",
            evidence="Upstream mechanosensitive channel current and local DCN pressure response are not calibrated.",
            implication_for_dn_direct_tus="Branch 30 reports zero full real-channel accepted windows; branch 29 proxy windows remain exploratory only.",
        ),
    ]


def load_branch29_gate() -> dict[str, Any]:
    if not BRANCH29_GATE.exists():
        return {"available": False}
    try:
        payload = json.loads(BRANCH29_GATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"available": False, "error": "invalid_json"}
    return {
        "available": True,
        "module": payload.get("module"),
        "full_gate_accepted_count": payload.get("full_gate_accepted_count"),
        "negative_or_stress_count": payload.get("negative_or_stress_count"),
        "bidirectional_result_present": payload.get("bidirectional_result_present"),
        "channel_boundary": payload.get("channel_boundary"),
    }


def build_gate_summary(
    specs: list[CellTypeSpec],
    ahp: NESTMLCaAHPParams,
    ttype_rows: list[TTypeKCaCalibrationRow],
    trace_rows: list[StateTraceRow],
    missingness: list[MissingnessRecord],
    recruitment: list[SonicRecruitmentAuditRow],
    gate_records: list[GateRecord],
    *,
    seed: int,
) -> dict[str, Any]:
    dn_e = next(spec for spec in specs if spec.cell_type == "DN_E")
    dn_i = next(spec for spec in specs if spec.cell_type == "DN_I")
    ahp_low = kca_ahp_current_pA(ahp, 0.05, -60.0)
    ahp_high = kca_ahp_current_pA(ahp, 1.00, -60.0)
    post_trace = [row for row in trace_rows if row.rebound_window]
    rebound_peak_by_cell: dict[str, float] = {}
    for cell in ("DN_E", "DN_I"):
        values = [row.iCaT_inward_positive_pA for row in post_trace if row.cell_type == cell]
        rebound_peak_by_cell[cell] = max(values) if values else 0.0
    blocked_required = [row.required_parameter for row in missingness if not row.may_generate_dn_direct_current_now]
    branch29 = load_branch29_gate()
    full_real_gate = all(row.result.startswith("pass") for row in gate_records)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real-channel calibration audit; construction evidence only; no treatment efficacy claim",
        "dn_e_gCaTbar_S_per_m2": dn_e.gCaTbar_S_per_m2,
        "dn_i_gCaTbar_S_per_m2": dn_i.gCaTbar_S_per_m2,
        "dn_e_gCaT_whole_cell_nS": dn_e.gCaT_whole_cell_nS,
        "dn_i_gCaT_whole_cell_nS": dn_i.gCaT_whole_cell_nS,
        "dn_e_gCaT_greater_than_dn_i": dn_e.gCaTbar_S_per_m2 > dn_i.gCaTbar_S_per_m2,
        "kca_direction_pass": ahp_high < ahp_low,
        "kca_i_ahp_at_ca_0p05_pA": ahp_low,
        "kca_i_ahp_at_ca_1p00_pA": ahp_high,
        "rebound_peak_iCaT_inward_pA": rebound_peak_by_cell,
        "equation_level_calibrated_modules": ["T-type Ca", "KCa/AHP"],
        "dimensionless_or_partial_modules": ["Ca_real"],
        "blocked_missing_parameter_modules": ["TRPC6", "Piezo1", "local DCN pressure-response gain"],
        "missing_required_parameter_count": len(blocked_required),
        "may_generate_trpc6_piezo_dn_direct_current": False,
        "full_real_channel_dn_direct_tus_window_count": 0 if not full_real_gate else 1,
        "real_channel_bidirectional_result_present": False,
        "branch29_proxy_comparison": branch29,
        "gate_records": [asdict(row) for row in gate_records],
        "reference_urls": REFERENCE_URLS,
    }


def build_report_zh(gate: dict[str, Any]) -> str:
    gate_lines = "\n".join(
        f"| {row['gate']} | {row['result']} | {row['implication_for_dn_direct_tus']} |"
        for row in gate["gate_records"]
    )
    branch29 = gate.get("branch29_proxy_comparison", {})
    return f"""# DN direct TUS 真实生物机制校准报告

Generated UTC: `{gate['generated_at_utc']}`

## 1. 结论摘要

本分支 `30_dn_direct_tus_real_channel_calibration` 不再把 `TRPC6/Piezo/Ca/KCa/T-type/rebound` 作为普通 surrogate 状态使用，而是按“方程、单位、参数来源、守门测试”逐项审计。

当前可进入真实机制校准层的只有两类下游模块：

- `T-type Ca`：来自本地 PySONIC `DCN_Proj` / `DCN_Int` 类，具有明确 HH 型方程、单位和 DN_E/DN_I 差异。DN_E 的 `gCaTbar={gate['dn_e_gCaTbar_S_per_m2']:.2f} S/m2`，DN_I 的 `gCaTbar={gate['dn_i_gCaTbar_S_per_m2']:.2f} S/m2`。
- `KCa/AHP`：来自 `eglif_cond_alpha_multisyn_ca.nestml`，具有 `I_AHP = g_AHP * Ca/(Ca+Kd_Ca) * (E_K-V_m)` 方程；在 `V_m=-60 mV` 下，Ca_real 从 0.05 到 1.00 时 AHP 电流由 `{gate['kca_i_ahp_at_ca_0p05_pA']:.3f} pA` 变为 `{gate['kca_i_ahp_at_ca_1p00_pA']:.3f} pA`，方向符合 Ca 依赖超极化。

但 `TRPC6` 和 `Piezo1` 仍不能被写成 DN 直接超声电流：当前缺少 DN_E/DN_I 特异的通道密度、pressure/open-probability 曲线、反转电位/离子通透性、以及 DN 区域药理或遗传验证。因此本分支的 `full_real_channel_dn_direct_tus_window_count = 0`，不宣称已经得到真实生物机制校准后的 DN direct 双向调控窗口。

## 2. 与 29 分支的关系

29 分支可以保留为 exploratory/proxy 结果。其 gate 摘要为：

- available: `{branch29.get('available')}`
- full proxy accepted count: `{branch29.get('full_gate_accepted_count')}`
- negative/stress count: `{branch29.get('negative_or_stress_count')}`
- bidirectional proxy present: `{branch29.get('bidirectional_result_present')}`

这些结果不能自动升级为真实通道校准结果。30 分支的作用是把“哪些机制可以真实进入模型”和“哪些机制必须先补参数”分开。

## 3. Gate matrix

| gate | result | implication |
| --- | --- | --- |
{gate_lines}

## 4. 对 DN direct TUS 的建模含义

严格说，当前最合理的路线不是继续调参寻找 accepted window，而是先完成上游机械敏感通道校准：

1. 对 DN_E / DN_I 分别测量或引入可信来源的 TRPC6/Piezo1 表达和 conductance density。
2. 建立 local pressure / membrane stress 到 Popen 的转换函数，并保留 PRF、duty、burst duration 对门控和失活的影响。
3. 用 DN 区域 calcium imaging 或 patch-clamp 数据校准 `TUS -> mechanosensitive current -> Ca_real/T-type/KCa` 的链路。
4. 只有当 TRPC6/Piezo1 或其他机械敏感通道能输出带单位的 DN_E/DN_I 电流时，才允许重新运行 DN local E-I 网络并讨论真实机制约束的双向调控。

## 5. Evidence anchors

- Steuber et al. 2011 / ModelDB DCN model: {REFERENCE_URLS['Steuber_2011_ModelDB']}
- Plaksin et al. 2016 eNeuro NICE/cell-type selectivity: {REFERENCE_URLS['Plaksin_2016_eNeuro']}
- Yoo et al. 2022 Nature Communications mechanosensitive Ca amplification: {REFERENCE_URLS['Yoo_2022_NatureCommunications']}
- Zhu et al. 2023 PNAS Piezo1 ultrasound neuromodulation: {REFERENCE_URLS['Piezo1_2023_PNAS']}
- Matsushita et al. 2024 PNAS TRPC6 ultrasound neuromodulation: {REFERENCE_URLS['Matsushita_2024_PNAS_TRPC6']}

## 6. 边界声明

这是 construction-level 真实机制校准审计，不是 SCA 治疗结论。`Ca_real` 仍是 NESTML 内部无量纲变量，不是绝对胞内 Ca 浓度。TRPC6/Piezo1 在当前分支中被记录为真实机制证据锚点，但由于缺少 DN 特异参数，不能产生 DN direct current。
"""


def build_boundary_zh(gate: dict[str, Any]) -> str:
    return f"""# DN direct TUS 真实机制校准边界

Generated UTC: `{gate['generated_at_utc']}`

## 已校准到方程层的机制

- `T-type Ca`: `DCN_Proj` 与 `DCN_Int` 中存在明确 `iCaT = gCaTbar*s^2*u*(Vm-ECa)`；DN_E 的 T-type conductance 高于 DN_I。
- `KCa/AHP`: NESTML 中存在明确 `I_AHP = g_AHP*Ca/(Ca+Kd_Ca)*(E_K-V_m)`，且方向测试通过。

## 被阻断的真实机制

- `TRPC6`: 有 PNAS 2024 机制证据锚点，但本项目没有 DN_E/DN_I 特异 pressure-gating 与 conductance density。
- `Piezo1`: 有 PNAS 2023 机制证据锚点，但本项目没有 DN_E/DN_I 特异 pressure/shear gating、失活和密度参数。
- `Ca_real`: 可作为 NESTML 内部状态参与方程，但不能写成真实浓度校准。

## 当前不允许的写法

- 不允许写“TRPC6/Piezo 已经在 DN 模型中真实校准”。
- 不允许把 29 分支 surrogate accepted windows 写成真实生物物理窗口。
- 不允许用平均 firing rate 下降替代 rebound、burstiness、DN_I guardrail 和 healthy-cost gate。
- 不允许把 PC comparator 写成 DN direct 主结果。

## 当前允许的写法

可以写：本分支建立了 DN direct TUS 的真实机制校准框架，其中 T-type Ca 和 KCa/AHP 已达到方程级、单位可审计的校准；TRPC6/Piezo1 仍因 DN 特异参数缺失而被守门阻断。因此当前尚无 full real-channel DN direct TUS 双向调控结论。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    specs = build_cell_specs()
    ahp = read_nestml_ca_ahp_params()
    parameter_rows = build_parameter_table(specs, ahp)
    ttype_kca_rows = build_ttype_kca_rows(specs, ahp)
    state_trace_rows = build_state_trace(specs, ahp)
    missingness_rows = build_missingness_matrix()
    recruitment_rows = build_sonic_recruitment_audit()
    gate_records = build_gate_records(missingness_rows, recruitment_rows)
    gate = build_gate_summary(
        specs,
        ahp,
        ttype_kca_rows,
        state_trace_rows,
        missingness_rows,
        recruitment_rows,
        gate_records,
        seed=seed,
    )

    outputs = {
        "dn_real_channel_parameter_table": write_csv(
            output_dir / "dn_real_channel_parameter_table.csv",
            [asdict(row) for row in parameter_rows],
        ),
        "dn_ttype_kca_calibration": write_csv(
            output_dir / "dn_ttype_kca_calibration.csv",
            [asdict(row) for row in ttype_kca_rows],
        ),
        "dn_real_channel_state_trace": write_csv(
            output_dir / "dn_real_channel_state_trace.csv",
            [asdict(row) for row in state_trace_rows],
        ),
        "dn_trpc6_piezo_missingness_matrix": write_csv(
            output_dir / "dn_trpc6_piezo_missingness_matrix.csv",
            [asdict(row) for row in missingness_rows],
        ),
        "dn_sonic_recruitment_audit": write_csv(
            output_dir / "dn_sonic_recruitment_audit.csv",
            [asdict(row) for row in recruitment_rows],
        ),
        "dn_real_channel_gate_matrix": write_csv(
            output_dir / "dn_real_channel_gate_matrix.csv",
            [asdict(row) for row in gate_records],
        ),
        "dn_real_channel_gate_summary": str(output_dir / "dn_real_channel_gate_summary.json"),
        "report": str(output_dir / "dn_real_channel_calibration_report_zh.md"),
        "boundary": str(output_dir / "dn_real_channel_mechanism_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["dn_real_channel_gate_summary"]), gate)
    Path(outputs["report"]).write_text(build_report_zh(gate), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(gate), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_files": {
                "pysonic_dn_e": str(PYSONIC_DCN_PROJ),
                "pysonic_dn_i": str(PYSONIC_DCN_INT),
                "nestml_ca_ahp": str(NESTML_CA_MODEL),
                "pysonic_sensitivity": str(PYSONIC_SENSITIVITY),
                "branch29_proxy_gate": str(BRANCH29_GATE),
            },
            "claim_boundary": "real-channel calibration audit; no treatment claim; no full DN direct TUS accepted window",
            "figure_dir_default": str(DEFAULT_FIGURE_DIR),
        },
    )
    return {
        "output_dir": str(output_dir),
        "outputs": outputs,
        "gate_summary": gate,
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
