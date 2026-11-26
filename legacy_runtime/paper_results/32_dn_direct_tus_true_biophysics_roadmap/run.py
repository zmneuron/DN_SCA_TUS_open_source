#!/usr/bin/env python3
"""DN-direct TUS true-biophysics roadmap.

DN31 made the key conservative decision: DN30 bidirectional responses are only
exploratory proxy candidates until real mechanotransduction, acoustic dose, DN
cell-type response, subtype ratio, loop, and safety gates are calibrated.

DN32 turns those blocked gates into an executable calibration manifest. Each
required parameter is assigned a unit, source status, measurement route,
implementation hook, literature anchor, and acceptance criterion. This is still
not a real biophysical accepted window; it is the roadmap that makes future
real calibration auditable.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "32_dn_direct_tus_true_biophysics_roadmap"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 320001

DN31_SUMMARY = PROJECT_ROOT / "paper_results" / "31_dn_direct_tus_mechanism_gated_microzone" / "dn31_mechanism_gate_summary.json"


REFERENCE_URLS = {
    "Yu_2021_NatCommun_PRF_cell_type": "https://www.nature.com/articles/s41467-021-22743-7",
    "Yoo_2022_NatCommun_Ca_amplification": "https://www.nature.com/articles/s41467-022-28040-1",
    "Matsushita_2024_PNAS_TRPC6": "https://www.pnas.org/doi/10.1073/pnas.2404877121",
    "Zhu_2023_PNAS_Piezo1": "https://www.pnas.org/doi/10.1073/pnas.2300291120",
    "Plaksin_2016_eNeuro_NICE": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4917736/",
    "Yoo_2021_Frontiers_TUS_advantage": "https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2021.749162/full",
    "Darrow_2019_BrainStim_suppression": "https://pubmed.ncbi.nlm.nih.gov/31377096/",
    "Chen_2020_BrainStim_PTZ_suppression": "https://pubmed.ncbi.nlm.nih.gov/31575487/",
    "KWave_toolbox": "http://www.k-wave.org/",
    "OpenLIFU": "https://github.com/OpenwaterHealth/OpenLIFU",
    "BabelBrain": "https://github.com/ProteusMRIgHIFU/BabelBrain",
    "DN_DBS_technical_note": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8422468/",
}


@dataclass(frozen=True)
class RequiredParameter:
    gate: str
    mechanism_layer: str
    biological_object: str
    parameter_name: str
    unit: str
    required_for_equation: str
    current_status: str
    evidence_anchor: str
    measurement_or_source_route: str
    implementation_hook: str
    acceptance_criterion: str
    priority: int


@dataclass(frozen=True)
class EvidenceRecord:
    key: str
    year: int
    source: str
    url: str
    evidence_type: str
    supports_gate: str
    usable_claim: str
    not_allowed_claim: str
    relevance_to_dn_direct_tus: str


@dataclass(frozen=True)
class ImplementationStep:
    order: int
    step_id: str
    target_gate: str
    concrete_action: str
    expected_artifacts: str
    test_required: str
    stop_rule: str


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


def load_dn31_summary() -> dict[str, Any]:
    if not DN31_SUMMARY.exists():
        return {"available": False}
    return json.loads(DN31_SUMMARY.read_text(encoding="utf-8"))


def build_required_parameters() -> list[RequiredParameter]:
    rows: list[RequiredParameter] = []

    def add(
        gate: str,
        layer: str,
        obj: str,
        name: str,
        unit: str,
        equation: str,
        status: str,
        anchor: str,
        route: str,
        hook: str,
        criterion: str,
        priority: int,
    ) -> None:
        rows.append(
            RequiredParameter(
                gate=gate,
                mechanism_layer=layer,
                biological_object=obj,
                parameter_name=name,
                unit=unit,
                required_for_equation=equation,
                current_status=status,
                evidence_anchor=anchor,
                measurement_or_source_route=route,
                implementation_hook=hook,
                acceptance_criterion=criterion,
                priority=priority,
            )
        )

    for channel, anchor in (
        ("TRPC6", "Matsushita_2024_PNAS_TRPC6"),
        ("Piezo1", "Zhu_2023_PNAS_Piezo1"),
    ):
        for cell in ("DN_E", "DN_I_local", "DN_I_NO"):
            add(
                "TRPC6_Piezo_DN_pressure_to_current",
                "mechanosensitive_channel",
                f"{cell}.{channel}",
                "channel_density",
                "S/m2 or channels/um2",
                "I_ms = g_ms_density * area * Popen(pressure,time) * (Vm - Erev)",
                "missing_dn_specific",
                anchor,
                "DN nucleus transcriptomics/proteomics + immunostaining, or patch-clamp fitted conductance density.",
                "future dn_mechanotransduction.py: MechanosensitiveChannelSpec",
                "cell-type-specific density exists with source, unit, and uncertainty.",
                1,
            )
            add(
                "TRPC6_Piezo_DN_pressure_to_current",
                "mechanosensitive_channel",
                f"{cell}.{channel}",
                "pressure_to_open_probability",
                "Popen vs kPa or membrane tension",
                "Popen = f(local_pressure_kpa, PRF, duty, burst_duration, adaptation_state)",
                "missing_dn_specific",
                anchor,
                "Calibrate from DN calcium/ephys under pressure x PRF x duty grid; fit activation/inactivation curve.",
                "future dn_mechanotransduction.py: pressure_to_popen()",
                "held-out TUS parameters predict DN_E/DN_I calcium or current response direction.",
                1,
            )
            add(
                "TRPC6_Piezo_DN_pressure_to_current",
                "mechanosensitive_channel",
                f"{cell}.{channel}",
                "reversal_potential_and_ion_selectivity",
                "mV; relative permeability",
                "I_ms sign and Ca influx component",
                "missing_dn_specific",
                anchor,
                "Use channel literature only if species/cell context compatible; otherwise fit from voltage clamp.",
                "future dn_mechanotransduction.py: e_rev_mV and p_ca_fraction",
                "model reports depolarizing vs hyperpolarizing sign and Ca influx separately.",
                2,
            )

    for cell in ("DN_E", "DN_I_local", "DN_I_NO"):
        add(
            "DN_E_DN_I_cell_type_TUS_response",
            "cell_type_response",
            cell,
            "delta_rate_response_surface",
            "Hz",
            "delta_rate = F(local_pressure, PRF, duty, duration, baseline_state)",
            "missing_dn_specific",
            "Yu_2021_NatCommun_PRF_cell_type",
            "Cell-type resolved DN recordings or calcium imaging under pressure x PRF x duty.",
            "future dn_cell_type_response_fit.csv and ResponseSurfaceModel",
            "same-seed/held-out parameter prediction of response polarity exceeds predefined accuracy.",
            1,
        )
        add(
            "DN_E_DN_I_cell_type_TUS_response",
            "cell_type_response",
            cell,
            "calcium_response_surface",
            "DeltaF/F or calibrated Ca concentration",
            "Ca input to KCa/AHP and T-type rebound modules",
            "missing_dn_specific",
            "Yoo_2022_NatCommun_Ca_amplification",
            "DN cell-type calcium imaging with sham/auditory controls.",
            "future dn_ca_response_fit.csv",
            "Ca response predicts adaptation/rebound direction without using final DN_E rate as fitting target.",
            1,
        )

    add(
        "skull_cerebellum_DN_acoustic_propagation",
        "acoustic_dose",
        "subject_or_atlas_skull_cerebellum_DN",
        "local_pressure_map",
        "kPa voxel map",
        "local pressure drives Popen and safety metrics",
        "proxy_only",
        "KWave_toolbox",
        "k-Wave/OpenLIFU/BabelBrain simulation with skull, cerebellum, DN mask, PC/off-target masks.",
        "future acoustic_dose_map.npz and dn_acoustic_dose.csv",
        "DN target coverage and off-target exposure reported with no silent fallback to nominal pressure.",
        1,
    )
    add(
        "thermal_cavitation_safety_boundary",
        "safety_physics",
        "acoustic_field_and_tissue",
        "temperature_rise_and_MI_TI",
        "degC; MI; TI; W/cm2",
        "reject windows that are unsafe or dominated by non-neuromodulatory effects",
        "missing",
        "Yoo_2021_Frontiers_TUS_advantage",
        "Compute intensity, absorption heating, mechanical index and cavitation risk for each parameter.",
        "future dn_safety_metrics.csv",
        "every accepted candidate passes thermal/mechanical boundary with documented assumptions.",
        1,
    )
    add(
        "DN_I_local_DN_I_NO_cell_ratio",
        "cell_type_proportion",
        "DN inhibitory subtypes",
        "subtype_fraction_and_connectivity",
        "fraction; probability; conductance",
        "separate local inhibition from nucleo-olivary feedback",
        "functional_proxy",
        "DN_DBS_technical_note",
        "DN/DCN histology, tract tracing, transcriptomics, or curated literature constraints.",
        "future dn_subtype_ratio_constraints.csv",
        "DN_I_local and DN_I_NO counts/weights have independent evidence or remain explicitly proxy.",
        2,
    )
    add(
        "PC_DN_IO_full_loop",
        "closed_loop_network",
        "PC-DN-IO circuit",
        "loop_connectivity_and_delay",
        "probability; nS; ms",
        "post-stim rebound and nucleo-olivary feedback prediction",
        "incomplete_loop",
        "Plaksin_2016_eNeuro_NICE",
        "Build PC background, DN_E/I, IO feedback with delays and negative controls; PC direct TUS gain remains zero.",
        "future dn_pc_io_loop_edges.csv and loop simulation module",
        "loop changes rebound timing without overwriting DN direct mechanism.",
        2,
    )
    add(
        "Normal_TUS_true_physiology_validation",
        "healthy_control",
        "healthy DN",
        "normal_tus_reference_response",
        "Hz; burstiness; rebound; behavior/safety readout",
        "healthy-cost gate cannot be model-only",
        "model_only",
        "Darrow_2019_BrainStim_suppression",
        "Healthy DN recordings or literature-compatible reference ranges under matched TUS.",
        "future normal_tus_validation_targets.csv",
        "accepted SCA candidate does not produce out-of-range Normal+TUS firing, burstiness or rebound.",
        1,
    )
    return rows


def build_evidence_matrix() -> list[EvidenceRecord]:
    return [
        EvidenceRecord(
            "Yu_2021_NatCommun_PRF_cell_type",
            2021,
            "Nature Communications",
            REFERENCE_URLS["Yu_2021_NatCommun_PRF_cell_type"],
            "cell-type and PRF-dependent TUS response",
            "DN_E_DN_I_cell_type_TUS_response",
            "PRF can bias responses across excitatory-like and inhibitory-like neuronal classes.",
            "Does not prove DN_E/DN_I_local response surfaces in dentate nucleus.",
            "Supports need for DN cell-type-specific PRF/duty calibration.",
        ),
        EvidenceRecord(
            "Yoo_2022_NatCommun_Ca_amplification",
            2022,
            "Nature Communications",
            REFERENCE_URLS["Yoo_2022_NatCommun_Ca_amplification"],
            "mechanosensitive Ca influx and channel amplification",
            "DN_E_DN_I_cell_type_TUS_response",
            "TUS can engage Ca-related amplification mechanisms.",
            "Does not provide DN-specific Ca/KCa/T-type fitted parameters.",
            "Justifies measuring DN calcium response as bridge between TUS and KCa/T-type states.",
        ),
        EvidenceRecord(
            "Matsushita_2024_PNAS_TRPC6",
            2024,
            "PNAS",
            REFERENCE_URLS["Matsushita_2024_PNAS_TRPC6"],
            "TRPC6 mechanosensitive-channel evidence",
            "TRPC6_Piezo_DN_pressure_to_current",
            "TRPC6 is a plausible mammalian ultrasound neuromodulation transduction component.",
            "Does not give DN_E/DN_I conductance density or pressure-Popen curve in this model.",
            "Anchors TRPC6 as a required mechanotransduction calibration target.",
        ),
        EvidenceRecord(
            "Zhu_2023_PNAS_Piezo1",
            2023,
            "PNAS",
            REFERENCE_URLS["Zhu_2023_PNAS_Piezo1"],
            "Piezo1 ultrasound neuromodulation evidence",
            "TRPC6_Piezo_DN_pressure_to_current",
            "Piezo1 is a plausible pressure-sensitive contributor to ultrasound neuromodulation.",
            "Does not establish DN subtype-specific Piezo1 current parameters.",
            "Anchors Piezo1 as a separate optional mechanotransduction branch.",
        ),
        EvidenceRecord(
            "Plaksin_2016_eNeuro_NICE",
            2016,
            "eNeuro",
            REFERENCE_URLS["Plaksin_2016_eNeuro_NICE"],
            "membrane mechanical/sonophore theory",
            "PC_DN_IO_full_loop",
            "Membrane mechanics can produce cell-parameter-dependent ultrasound effects.",
            "Cannot replace DN channel or network calibration with theory alone.",
            "Supports keeping cell geometry/membrane parameters explicit.",
        ),
        EvidenceRecord(
            "Darrow_2019_BrainStim_suppression",
            2019,
            "Brain Stimulation",
            REFERENCE_URLS["Darrow_2019_BrainStim_suppression"],
            "reversible suppression evidence",
            "Normal_TUS_true_physiology_validation",
            "TUS can suppress neural activity under some conditions.",
            "Does not define a DN/SCA therapeutic suppression window.",
            "Supports including suppressive windows, but only with rebound/healthy controls.",
        ),
        EvidenceRecord(
            "Chen_2020_BrainStim_PTZ_suppression",
            2020,
            "Brain Stimulation",
            REFERENCE_URLS["Chen_2020_BrainStim_PTZ_suppression"],
            "abnormal activity suppression analogy",
            "Normal_TUS_true_physiology_validation",
            "TUS can reduce pathological hyperactivity in an epilepsy-like context.",
            "Cannot be directly transferred to dentate nucleus/SCA.",
            "Supports abnormal-firing suppression as a model objective, not as efficacy proof.",
        ),
        EvidenceRecord(
            "KWave_toolbox",
            2024,
            "k-Wave / acoustic simulation toolbox",
            REFERENCE_URLS["KWave_toolbox"],
            "acoustic propagation method",
            "skull_cerebellum_DN_acoustic_propagation",
            "Skull/tissue-aware acoustic dose can be computed instead of using nominal pressure.",
            "A toolbox alone does not validate DN targeting without subject/atlas inputs.",
            "Defines a route to replace local dose proxy with simulated pressure maps.",
        ),
        EvidenceRecord(
            "OpenLIFU",
            2024,
            "Open-source LIFU software",
            REFERENCE_URLS["OpenLIFU"],
            "open targeting/simulation framework",
            "skull_cerebellum_DN_acoustic_propagation",
            "Open toolchain may support reproducible LIFU planning and dose metadata.",
            "Must be configured and validated for DN/cerebellar anatomy.",
            "Candidate infrastructure for DN dose planning.",
        ),
        EvidenceRecord(
            "BabelBrain",
            2024,
            "Open-source acoustic simulation",
            REFERENCE_URLS["BabelBrain"],
            "transcranial focused ultrasound simulation",
            "skull_cerebellum_DN_acoustic_propagation",
            "Provides another route for skull-aware acoustic estimation.",
            "Does not automatically solve channel calibration.",
            "Candidate cross-check for acoustic-dose sensitivity.",
        ),
    ]


def build_implementation_steps() -> list[ImplementationStep]:
    return [
        ImplementationStep(
            1,
            "DN32A_acoustic_dose_solver_interface",
            "skull_cerebellum_DN_acoustic_propagation",
            "Create an acoustic-dose input contract accepting k-Wave/OpenLIFU/BabelBrain maps plus DN/PC masks.",
            "dn_acoustic_dose_contract.json; dn_acoustic_dose_required_fields.csv",
            "Reject missing voxel spacing, focus overlap, or off-target exposure.",
            "Do not use nominal pressure as local DN pressure after this gate is active.",
        ),
        ImplementationStep(
            2,
            "DN32B_mechanosensitive_channel_spec",
            "TRPC6_Piezo_DN_pressure_to_current",
            "Define a no-current-by-default MechanosensitiveChannelSpec with required TRPC6/Piezo fields.",
            "dn_mechanosensitive_channel_required_parameters.csv",
            "Spec cannot generate current unless density, Erev, Popen and kinetics are populated.",
            "Never infer pressure-to-current from DN30 proxy windows.",
        ),
        ImplementationStep(
            3,
            "DN32C_cell_type_response_fit_contract",
            "DN_E_DN_I_cell_type_TUS_response",
            "Define response-surface fitting inputs for DN_E, DN_I_local and DN_I_NO.",
            "dn_cell_type_response_fit_contract.csv",
            "Held-out parameter polarity and Ca response tests required.",
            "Do not calibrate to final DN_E rate alone.",
        ),
        ImplementationStep(
            4,
            "DN32D_loop_and_ratio_constraints",
            "DN_I_local_DN_I_NO_cell_ratio",
            "Add subtype ratio and PC-DN-IO loop constraint tables with provenance fields.",
            "dn_subtype_ratio_constraints.csv; dn_pc_io_loop_constraints.csv",
            "Functional proxy labels must remain proxy until constraints are populated.",
            "Do not optimize ratios solely for toward-normal score.",
        ),
        ImplementationStep(
            5,
            "DN32E_safety_and_normal_validation",
            "thermal_cavitation_safety_boundary",
            "Add safety and Normal+TUS biological validation contract.",
            "dn_safety_required_metrics.csv; normal_tus_validation_targets.csv",
            "Candidate window must pass safety, rebound and Normal+TUS physiology before accepted.",
            "Do not report treatment efficacy from construction gates.",
        ),
    ]


def build_summary(
    required: list[RequiredParameter],
    evidence: list[EvidenceRecord],
    steps: list[ImplementationStep],
    *,
    seed: int,
) -> dict[str, Any]:
    dn31 = load_dn31_summary()
    by_gate: dict[str, dict[str, Any]] = {}
    for row in required:
        item = by_gate.setdefault(row.gate, {"required_parameter_count": 0, "priority_min": row.priority, "missing_count": 0})
        item["required_parameter_count"] += 1
        item["priority_min"] = min(item["priority_min"], row.priority)
        if row.current_status not in {"equation_level_available", "available"}:
            item["missing_count"] += 1
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "roadmap for true biophysics; no calibrated DN direct TUS accepted window",
        "dn31_available": bool(dn31.get("module")),
        "dn31_mechanism_calibrated_accepted_count": dn31.get("mechanism_calibrated_accepted_count"),
        "required_parameter_count": len(required),
        "evidence_record_count": len(evidence),
        "implementation_step_count": len(steps),
        "gate_parameter_summary": by_gate,
        "highest_priority_gates": sorted({row.gate for row in required if row.priority == 1}),
        "next_executable_step": "DN32A_acoustic_dose_solver_interface and DN32B_mechanosensitive_channel_spec",
        "interpretation": (
            "The shortest route to true biophysics is not another parameter scan. It is to replace nominal/local "
            "pressure and surrogate polarity with a skull-aware acoustic dose map and no-current-by-default "
            "TRPC6/Piezo channel specs, then fit DN_E/DN_I response surfaces."
        ),
    }


def build_report_zh(summary: dict[str, Any], steps: list[ImplementationStep]) -> str:
    step_rows = "\n".join(
        f"| {row.order} | {row.step_id} | {row.target_gate} | {row.concrete_action} | {row.stop_rule} |"
        for row in steps
    )
    gate_rows = "\n".join(
        f"| {gate} | {info['required_parameter_count']} | {info['missing_count']} | {info['priority_min']} |"
        for gate, info in summary["gate_parameter_summary"].items()
    )
    return f"""# DN direct TUS 真实生物物理机制路线图 DN32

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论摘要

DN32 的目的不是产生新的 accepted 参数，而是把 DN31 中所有 blocked gate 转化为可执行、可审计的真实生物物理校准任务。当前状态：

- DN31 mechanism-calibrated accepted count: `{summary['dn31_mechanism_calibrated_accepted_count']}`
- required biophysical parameters: `{summary['required_parameter_count']}`
- literature evidence anchors: `{summary['evidence_record_count']}`
- implementation steps: `{summary['implementation_step_count']}`

核心判断：下一步不能继续依赖 DN30 proxy polarity 扫参；必须先建立 `skull/cerebellum/DN acoustic dose -> TRPC6/Piezo pressure-to-current -> DN_E/DN_I response surface -> DN local/PC-DN-IO network` 的硬接口。

## 2. Gate 参数缺口摘要

| gate | required parameters | missing/blocked | priority |
| --- | ---: | ---: | ---: |
{gate_rows}

## 3. 下一步实施顺序

| order | step | target gate | concrete action | stop rule |
| ---: | --- | --- | --- | --- |
{step_rows}

## 4. 当前允许的科研表述

允许写：DN30/DN31 已经证明“构建模型中存在 DN direct 双向候选，但真实机制校准尚未通过”；DN32 给出了将其升级为真实生物物理机制的参数清单和实施路线。

不允许写：DN direct TUS 已经具备真实 TRPC6/Piezo 通道校准、完整声场传播校准或治疗有效参数。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    required = build_required_parameters()
    evidence = build_evidence_matrix()
    steps = build_implementation_steps()
    summary = build_summary(required, evidence, steps, seed=seed)

    outputs = {
        "required_parameter_manifest": write_csv(output_dir / "dn32_required_parameter_manifest.csv", [asdict(row) for row in required]),
        "literature_evidence_matrix": write_csv(output_dir / "dn32_literature_evidence_matrix.csv", [asdict(row) for row in evidence]),
        "implementation_plan": write_csv(output_dir / "dn32_implementation_plan.csv", [asdict(row) for row in steps]),
        "calibration_readiness_summary": str(output_dir / "dn32_calibration_readiness_summary.json"),
        "report": str(output_dir / "dn32_true_biophysics_roadmap_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["calibration_readiness_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, steps), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "reference_urls": REFERENCE_URLS,
            "source_dn31_summary": str(DN31_SUMMARY),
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
