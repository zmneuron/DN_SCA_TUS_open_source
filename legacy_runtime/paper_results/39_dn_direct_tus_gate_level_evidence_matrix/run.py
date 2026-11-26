#!/usr/bin/env python3
"""DN-direct TUS gate-level evidence matrix.

DN30-DN38 created useful construction layers, but the current scientific
question is stricter: which evidence gates must pass before the DN-direct TUS
bidirectional result can be called a real biophysical mechanism?

This branch makes that distinction explicit.  Each row links one mechanism gate
to literature anchors, local artifacts, allowed claims, prohibited claims, and
the next evidence required.  It is a review/audit artifact, not a new parameter
scan.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "39_dn_direct_tus_gate_level_evidence_matrix"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 390001


SOURCE_FILES = {
    "dn30_spiking_gate": PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_spiking_microzone" / "dn_full_gate_summary.json",
    "dn30_real_channel_gate": PROJECT_ROOT / "paper_results" / "30_dn_direct_tus_real_channel_calibration" / "dn_real_channel_gate_summary.json",
    "dn31_mechanism_gate": PROJECT_ROOT / "paper_results" / "31_dn_direct_tus_mechanism_gated_microzone" / "dn31_mechanism_gate_summary.json",
    "dn32_readiness": PROJECT_ROOT / "paper_results" / "32_dn_direct_tus_true_biophysics_roadmap" / "dn32_calibration_readiness_summary.json",
    "dn33_contract": PROJECT_ROOT / "paper_results" / "33_dn_direct_tus_acoustic_mechanotransduction_contract" / "dn33_contract_summary.json",
    "dn34_demo_acoustic": PROJECT_ROOT / "paper_results" / "34_dn_direct_tus_demo_acoustic_adapter" / "dn34_demo_acoustic_adapter_summary.json",
    "dn35_safety": PROJECT_ROOT / "paper_results" / "35_dn_direct_tus_safety_contract" / "dn35_safety_summary.json",
    "dn36_cell_type": PROJECT_ROOT / "paper_results" / "36_dn_direct_tus_cell_type_response_contract" / "dn36_response_fit_summary.json",
    "dn37_fit_engine": PROJECT_ROOT / "paper_results" / "37_dn_direct_tus_response_surface_fit_engine" / "dn37_fit_engine_summary.json",
    "dn38_subtype_loop": PROJECT_ROOT / "paper_results" / "38_dn_direct_tus_subtype_loop_constraints" / "dn38_constraint_summary.json",
}


REFERENCE_URLS = {
    "Yu_2021_NatCommun": "https://www.nature.com/articles/s41467-021-22743-7",
    "Yoo_2022_NatCommun": "https://www.nature.com/articles/s41467-022-28040-1",
    "Matsushita_2024_PNAS_TRPC6": "https://www.pnas.org/doi/10.1073/pnas.2404877121",
    "Zhu_2023_PNAS_Piezo1": "https://www.pnas.org/doi/10.1073/pnas.2300291120",
    "Plaksin_2016_eNeuro_NICE": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4917736/",
    "Darrow_2019_BrainStim": "https://pubmed.ncbi.nlm.nih.gov/31377096/",
    "Chen_2020_BrainStim_PTZ": "https://pubmed.ncbi.nlm.nih.gov/31575487/",
    "Zadeh_2024_BrainStim_PRF": "https://www.brainstimjrnl.com/article/S1935-861X(24)00063-9/fulltext",
    "Kosnoff_2026_NatCommun": "https://www.nature.com/articles/s41467-026-69853-8",
    "Braun_2024_AuditoryConfound": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11349300/",
    "BabelBrain_GitHub": "https://github.com/ProteusMRIgHIFU/BabelBrain",
    "BabelBrain_PubMed": "https://pubmed.ncbi.nlm.nih.gov/37155375/",
    "OpenLIFU": "https://github.com/OpenwaterHealth/openwater-neuromod-software",
    "KWave": "https://www.k-wave.org/",
    "KWave_heating_example": "https://www.k-wave.org/documentation/example_diff_focused_ultrasound_heating.php",
    "DN_DBS_technical_note": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8422468/",
}


DN31_GATES = (
    "DN30_bidirectional_proxy_candidate",
    "TRPC6_Piezo_DN_pressure_to_current",
    "T_type_Ca_KCa_equation_level",
    "DN_E_DN_I_cell_type_TUS_response",
    "skull_cerebellum_DN_acoustic_propagation",
    "DN_I_local_DN_I_NO_cell_ratio",
    "PC_DN_IO_full_loop",
    "thermal_cavitation_safety_boundary",
    "Normal_TUS_true_physiology_validation",
    "full_mechanism_calibrated_DN_direct_TUS_window",
)


@dataclass(frozen=True)
class EvidenceGateRecord:
    gate: str
    mechanism_layer: str
    evidence_level: str
    full_calibration_gate_pass: bool
    literature_anchors: str
    local_artifact_evidence: str
    local_artifact_status: str
    biological_object: str
    model_object: str
    usable_claim: str
    not_allowed_claim: str
    required_next_evidence: str
    next_implementation_hook: str
    stop_rule: str
    priority: int


@dataclass(frozen=True)
class LiteratureAnchor:
    key: str
    year: int
    source: str
    url: str
    gate: str
    evidence_role: str
    claim_boundary: str


@dataclass(frozen=True)
class NextStepRecord:
    order: int
    step_id: str
    target_gate: str
    action: str
    expected_artifacts: str
    required_literature_anchor: str
    acceptance_criterion: str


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


def read_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"available": False, "path": str(path)}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"available": False, "path": str(path), "error": str(exc)}
    payload["_available"] = True
    payload["_path"] = str(path)
    return payload


def load_source_summaries() -> dict[str, dict[str, Any]]:
    return {key: read_json_if_exists(path) for key, path in SOURCE_FILES.items()}


def _artifact(key: str) -> str:
    return str(SOURCE_FILES[key])


def build_literature_anchors() -> list[LiteratureAnchor]:
    return [
        LiteratureAnchor(
            "Yu_2021_NatCommun",
            2021,
            "Nature Communications",
            REFERENCE_URLS["Yu_2021_NatCommun"],
            "DN_E_DN_I_cell_type_TUS_response",
            "PRF-dependent excitatory/inhibitory response selectivity.",
            "Supports cell-type response calibration; does not prove DN subtype response.",
        ),
        LiteratureAnchor(
            "Yoo_2022_NatCommun",
            2022,
            "Nature Communications",
            REFERENCE_URLS["Yoo_2022_NatCommun"],
            "DN_E_DN_I_cell_type_TUS_response",
            "Mechanosensitive calcium influx and ion-channel amplification.",
            "Supports Ca readout as a bridge; does not fit DN Ca/KCa/T-type parameters.",
        ),
        LiteratureAnchor(
            "Matsushita_2024_PNAS_TRPC6",
            2024,
            "PNAS",
            REFERENCE_URLS["Matsushita_2024_PNAS_TRPC6"],
            "TRPC6_Piezo_DN_pressure_to_current",
            "TRPC6 as mechanosensitive component for ultrasound neuromodulation.",
            "Does not provide DN_E/DN_I pressure-to-current parameters.",
        ),
        LiteratureAnchor(
            "Zhu_2023_PNAS_Piezo1",
            2023,
            "PNAS",
            REFERENCE_URLS["Zhu_2023_PNAS_Piezo1"],
            "TRPC6_Piezo_DN_pressure_to_current",
            "Piezo1 as candidate mechanosensitive contributor.",
            "Does not establish DN subtype density, kinetics, or pressure/shear mapping.",
        ),
        LiteratureAnchor(
            "Plaksin_2016_eNeuro_NICE",
            2016,
            "eNeuro",
            REFERENCE_URLS["Plaksin_2016_eNeuro_NICE"],
            "T_type_Ca_KCa_equation_level",
            "Membrane mechanics/cell-parameter selectivity theory.",
            "Theory cannot replace DN-specific channel and cell response calibration.",
        ),
        LiteratureAnchor(
            "Darrow_2019_BrainStim",
            2019,
            "Brain Stimulation",
            REFERENCE_URLS["Darrow_2019_BrainStim"],
            "Normal_TUS_true_physiology_validation",
            "Reversible neural suppression under ultrasound conditions.",
            "Suppression evidence is not a DN/SCA treatment window.",
        ),
        LiteratureAnchor(
            "Chen_2020_BrainStim_PTZ",
            2020,
            "Brain Stimulation",
            REFERENCE_URLS["Chen_2020_BrainStim_PTZ"],
            "Normal_TUS_true_physiology_validation",
            "Abnormal activity suppression analogy in PTZ-like context.",
            "Cannot be directly transferred to dentate nucleus or SCA.",
        ),
        LiteratureAnchor(
            "Zadeh_2024_BrainStim_PRF",
            2024,
            "Brain Stimulation",
            REFERENCE_URLS["Zadeh_2024_BrainStim_PRF"],
            "DN_E_DN_I_cell_type_TUS_response",
            "Human M1 PRF choices can influence persistent inhibitory outcomes.",
            "Does not define DN direct suppressive parameters.",
        ),
        LiteratureAnchor(
            "Kosnoff_2026_NatCommun",
            2026,
            "Nature Communications",
            REFERENCE_URLS["Kosnoff_2026_NatCommun"],
            "Normal_TUS_true_physiology_validation",
            "Human tFUS can be spatially specific and subthreshold/modulatory.",
            "Does not justify interpreting all online effects as direct suprathreshold activation.",
        ),
        LiteratureAnchor(
            "Braun_2024_AuditoryConfound",
            2024,
            "eLife",
            REFERENCE_URLS["Braun_2024_AuditoryConfound"],
            "auditory_somatosensory_confound_control",
            "Auditory noise can explain online TUS effects in some paradigms.",
            "Requires sham/auditory controls before attributing effects to direct DN modulation.",
        ),
        LiteratureAnchor(
            "BabelBrain",
            2023,
            "Open-source tFUS simulation",
            REFERENCE_URLS["BabelBrain_GitHub"],
            "skull_cerebellum_DN_acoustic_propagation",
            "Skull-aware acoustic and thermal modeling route.",
            "A tool reference is not a calibrated DN acoustic map.",
        ),
        LiteratureAnchor(
            "OpenLIFU",
            2026,
            "Open-source focused ultrasound platform",
            REFERENCE_URLS["OpenLIFU"],
            "skull_cerebellum_DN_acoustic_propagation",
            "Open planning/delivery software route for reproducible dose metadata.",
            "Requires actual subject/atlas configuration and validation.",
        ),
        LiteratureAnchor(
            "k-Wave",
            2025,
            "Open acoustic simulation toolbox",
            REFERENCE_URLS["KWave"],
            "thermal_cavitation_safety_boundary",
            "Acoustic propagation and heating simulation route.",
            "Does not pass safety without configured tissue, exposure, and thresholds.",
        ),
        LiteratureAnchor(
            "DN_DBS_technical_note",
            2021,
            "Surgical Neurology International",
            REFERENCE_URLS["DN_DBS_technical_note"],
            "PC_DN_IO_full_loop",
            "Dentate/deep cerebellar nucleus is a plausible intervention node.",
            "DBS target rationale cannot be converted into TUS efficacy.",
        ),
    ]


def build_gate_records(sources: dict[str, dict[str, Any]]) -> list[EvidenceGateRecord]:
    dn31 = sources["dn31_mechanism_gate"]
    dn34 = sources["dn34_demo_acoustic"]
    dn35 = sources["dn35_safety"]
    dn36 = sources["dn36_cell_type"]
    dn37 = sources["dn37_fit_engine"]
    dn38 = sources["dn38_subtype_loop"]
    dn30_real = sources["dn30_real_channel_gate"]

    dn30_accepted = dn31.get("dn30_full_gate_accepted_count", 0)
    dn30_negative = dn31.get("dn30_negative_or_stress_count", 0)
    dn34_pressure = dn34.get("dn_mean_pressure_kpa", "missing")
    dn34_off = dn34.get("pc_offtarget_ratio", "missing")
    blocked_cells = ";".join(dn36.get("blocked_cell_types", [])) if isinstance(dn36.get("blocked_cell_types"), list) else "missing"
    safety_block = ";".join(dn35.get("blocking_reasons", [])) if isinstance(dn35.get("blocking_reasons"), list) else "missing"
    dn38_block = json.dumps(dn38.get("rejection_by_table", {}), ensure_ascii=False, sort_keys=True)

    return [
        EvidenceGateRecord(
            gate="DN30_bidirectional_proxy_candidate",
            mechanism_layer="network construction",
            evidence_level="partial",
            full_calibration_gate_pass=False,
            literature_anchors="Darrow_2019_BrainStim; Chen_2020_BrainStim_PTZ; Zadeh_2024_BrainStim_PRF",
            local_artifact_evidence=f"DN31 reports proxy accepted={dn30_accepted}, negative_or_stress={dn30_negative}.",
            local_artifact_status=_artifact("dn31_mechanism_gate"),
            biological_object="DN_E, DN_I_local, DN_I_NO exploratory network response",
            model_object="DN30 spiking microzone + DN31 mechanism gate",
            usable_claim="DN direct reduced spiking microzone can generate toward-normal and worsening candidate windows.",
            not_allowed_claim="These windows are not real biophysical DN direct TUS windows and not treatment evidence.",
            required_next_evidence="Run the same scan only after acoustic, transduction, cell-type, safety, and healthy-control gates pass.",
            next_implementation_hook="Use DN30 only as downstream test harness after upstream gates are populated.",
            stop_rule="Do not tune proxy accepted windows to infer pressure-to-current or therapy parameters.",
            priority=3,
        ),
        EvidenceGateRecord(
            gate="TRPC6_Piezo_DN_pressure_to_current",
            mechanism_layer="mechanosensitive channel transduction",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="Matsushita_2024_PNAS_TRPC6; Zhu_2023_PNAS_Piezo1; Yoo_2022_NatCommun",
            local_artifact_evidence="DN33 default currents are zero; DN30 real-channel audit blocks TRPC6/Piezo DN current.",
            local_artifact_status=f"{_artifact('dn33_contract')} ; {_artifact('dn30_real_channel_gate')}",
            biological_object="TRPC6/Piezo1 or other mechanosensitive currents in DN_E/DN_I populations",
            model_object="no-current-by-default MechanosensitiveChannelSpec",
            usable_claim="TRPC6 and Piezo1 are literature-supported mechanism targets that must be fitted.",
            not_allowed_claim="TRPC6/Piezo are not calibrated in DN and cannot generate nonzero DN direct current now.",
            required_next_evidence="DN_E/DN_I_local/DN_I_NO channel density, reversal, Ca fraction, pressure-Popen, activation/inactivation kinetics.",
            next_implementation_hook="Populate DN33 channel spec, then expose pressure_to_current() only if all required fields pass.",
            stop_rule="If any required channel parameter is missing, current output must remain exactly zero.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="T_type_Ca_KCa_equation_level",
            mechanism_layer="downstream channel dynamics",
            evidence_level="pass",
            full_calibration_gate_pass=True,
            literature_anchors="Plaksin_2016_eNeuro_NICE; Yoo_2022_NatCommun",
            local_artifact_evidence=(
                "DN30 real-channel audit reports equation-level modules: "
                f"{';'.join(dn30_real.get('equation_level_calibrated_modules', []))}."
            ),
            local_artifact_status=_artifact("dn30_real_channel_gate"),
            biological_object="T-type Ca rebound and Ca-dependent KCa/AHP adaptation",
            model_object="PySONIC DCN_Proj/DCN_Int T-type Ca + NESTML Ca/KCa equations",
            usable_claim="The downstream rebound/adaptation equations are auditable at equation and unit level.",
            not_allowed_claim="Equation-level T-type/KCa does not calibrate the upstream TUS mechanotransduction current.",
            required_next_evidence="Couple the equations to calibrated TRPC6/Piezo or other DN mechanosensitive current and real Ca scale.",
            next_implementation_hook="Use existing DN30 real-channel equations after transduction and DN Ca response surfaces pass.",
            stop_rule="Do not report Ca_real as absolute concentration without calibration.",
            priority=2,
        ),
        EvidenceGateRecord(
            gate="DN_E_DN_I_cell_type_TUS_response",
            mechanism_layer="cell-type response surface",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="Yu_2021_NatCommun; Yoo_2022_NatCommun; Zadeh_2024_BrainStim_PRF; Braun_2024_AuditoryConfound",
            local_artifact_evidence=f"DN36 blocks {blocked_cells}; DN37 input_rows={dn37.get('input_rows', 'missing')}.",
            local_artifact_status=f"{_artifact('dn36_cell_type')} ; {_artifact('dn37_fit_engine')}",
            biological_object="DN_E, DN_I_local, DN_I_NO pressure x PRF x duty response",
            model_object="DN36 response schema + DN37 response-surface fit engine",
            usable_claim="The schema and fitter are ready for DN-specific calcium/ephys data.",
            not_allowed_claim="DN30 proxy polarity is not a real DN cell-type TUS response surface.",
            required_next_evidence="Pressure x PRF x duty calcium/ephys table with baseline, sham, auditory control, rebound, burstiness, and heldout split.",
            next_implementation_hook="Provide dn_cell_type_response_data.csv conforming to DN36, then run DN37 heldout prediction.",
            stop_rule="Do not fit to final DN_E network rate alone; fit cell-type response before network outcome.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="skull_cerebellum_DN_acoustic_propagation",
            mechanism_layer="acoustic dose",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="BabelBrain; OpenLIFU; k-Wave",
            local_artifact_evidence=f"DN34 demo DN mean pressure={dn34_pressure} kPa, PC off-target ratio={dn34_off}; calibrated gate still false.",
            local_artifact_status=_artifact("dn34_demo_acoustic"),
            biological_object="subject/atlas skull-cerebellum-DN acoustic field",
            model_object="DN34 demo adapter around tus_field_demo/pressure_volume.npy",
            usable_claim="A local dose interface exists and can audit DN/PC exposure fields.",
            not_allowed_claim="The demo pressure map is not skull-aware and not a calibrated DN acoustic dose.",
            required_next_evidence="MRI/CT/ZTE or atlas skull-aware acoustic simulation with DN, PC, brainstem/off-target masks and voxel spacing.",
            next_implementation_hook="Replace DN34 synthetic masks with BabelBrain/k-Wave/OpenLIFU dose map import.",
            stop_rule="Reject nominal-pressure-only inputs after this gate becomes active.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="DN_I_local_DN_I_NO_cell_ratio",
            mechanism_layer="cell-type proportion and subtype identity",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="DN_DBS_technical_note; Yu_2021_NatCommun",
            local_artifact_evidence=f"DN38 constraint audit blocked: {dn38_block}.",
            local_artifact_status=_artifact("dn38_subtype_loop"),
            biological_object="local inhibitory DN neurons vs nucleo-olivary inhibitory feedback proxy",
            model_object="DN_I_local and DN_I_NO functional proxy split",
            usable_claim="The split is useful to separate local inhibition from feedback/rebound risk.",
            not_allowed_claim="DN_I_local and DN_I_NO are not validated anatomical subtype fractions.",
            required_next_evidence="Histology/transcriptomics/tracing or curated literature for subtype fractions, connectivity, and species context.",
            next_implementation_hook="Populate dn_subtype_ratio_constraints rows required by DN38.",
            stop_rule="Do not optimize subtype ratios using toward-normal score as the only target.",
            priority=2,
        ),
        EvidenceGateRecord(
            gate="PC_DN_IO_full_loop",
            mechanism_layer="closed-loop circuit",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="DN_DBS_technical_note; Plaksin_2016_eNeuro_NICE; Braun_2024_AuditoryConfound",
            local_artifact_evidence=f"DN38 loop constraints blocked: {dn38_block}.",
            local_artifact_status=_artifact("dn38_subtype_loop"),
            biological_object="PC-DN-IO loop, rebound timing, and off-target comparator",
            model_object="DN30 local microzone + IO_proxy; PC direct TUS gain fixed to zero",
            usable_claim="PC is retained only as upstream/off-target comparator; DN local model can carry proxy rebound risk.",
            not_allowed_claim="The model does not yet predict a calibrated PC-DN-IO closed-loop rebound mechanism.",
            required_next_evidence="PC-DN, DN-IO, IO-DN weights/delays/receptors plus loop negative controls and off-target controls.",
            next_implementation_hook="Populate pc_dn_io_loop_constraints rows required by DN38, then add loop simulation tests.",
            stop_rule="PC direct TUS gain must remain zero in DN-direct accepted windows.",
            priority=2,
        ),
        EvidenceGateRecord(
            gate="thermal_cavitation_safety_boundary",
            mechanism_layer="ultrasound safety physics",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="k-Wave; KWave_heating_example; BabelBrain",
            local_artifact_evidence=f"DN35 safety gate false; blocking reasons={safety_block}.",
            local_artifact_status=_artifact("dn35_safety"),
            biological_object="local temperature rise, mechanical index, thermal index, cavitation risk",
            model_object="DN35 safety contract with preliminary ideal-water intensity only",
            usable_claim="Safety metrics and blocking reasons are explicitly audited.",
            not_allowed_claim="No candidate window currently passes thermal/mechanical/cavitation safety.",
            required_next_evidence="Carrier frequency, rarefactional pressure, derated intensity, tissue/skull absorption, temperature rise, MI/TI, cavitation model.",
            next_implementation_hook="Extend DN35 with acoustic solver outputs and formal threshold table.",
            stop_rule="Reject any high duty/high PRF window when safety fields are missing.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="Normal_TUS_true_physiology_validation",
            mechanism_layer="healthy-control validation",
            evidence_level="partial",
            full_calibration_gate_pass=False,
            literature_anchors="Darrow_2019_BrainStim; Kosnoff_2026_NatCommun; Braun_2024_AuditoryConfound",
            local_artifact_evidence="DN30 contains a simulated Normal+TUS healthy-cost gate, but no real healthy DN physiology data.",
            local_artifact_status=_artifact("dn30_spiking_gate"),
            biological_object="healthy DN firing, burstiness, rebound, and off-target sensory response",
            model_object="DN30 Normal+TUS healthy-cost guard",
            usable_claim="The model rejects candidates that disrupt its own Normal+TUS control.",
            not_allowed_claim="The Normal+TUS gate is not real healthy physiology validation.",
            required_next_evidence="Healthy DN electrophysiology/calcium/behavioral safety references under matched TUS or high-fidelity model validation.",
            next_implementation_hook="Add normal_tus_validation_targets.csv and compare simulated windows against frozen external targets.",
            stop_rule="Do not accept a window that suppresses SCA DN_E but damages Normal+TUS guardrails.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="auditory_somatosensory_confound_control",
            mechanism_layer="confound control",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="Braun_2024_AuditoryConfound; Kosnoff_2026_NatCommun",
            local_artifact_evidence="DN36 explicitly requires auditory_control_matched, but no real rows are present.",
            local_artifact_status=_artifact("dn36_cell_type"),
            biological_object="non-DN auditory/somatosensory pathways and startle/arousal confounds",
            model_object="auditory_control_matched field in DN36 schema",
            usable_claim="Auditory/somatosensory controls are part of the data contract.",
            not_allowed_claim="Without controls, online changes cannot be attributed uniquely to direct DN modulation.",
            required_next_evidence="Matched sham, sound-control, masking, off-target stimulation, or sensory readout controls for each response dataset.",
            next_implementation_hook="Require auditory_control_matched=true before DN37 fit gate can pass.",
            stop_rule="Reject any real response fit that lacks sham and auditory/somatosensory controls.",
            priority=1,
        ),
        EvidenceGateRecord(
            gate="full_mechanism_calibrated_DN_direct_TUS_window",
            mechanism_layer="final integrated acceptance",
            evidence_level="fail",
            full_calibration_gate_pass=False,
            literature_anchors="all above",
            local_artifact_evidence=(
                f"DN31 mechanism_calibrated_accepted_count={dn31.get('mechanism_calibrated_accepted_count', 'missing')}; "
                f"real channel full count={dn30_real.get('full_real_channel_dn_direct_tus_window_count', 'missing')}."
            ),
            local_artifact_status=f"{_artifact('dn31_mechanism_gate')} ; {_artifact('dn30_real_channel_gate')}",
            biological_object="integrated DN direct TUS biophysical mechanism",
            model_object="future acoustic -> channel -> response surface -> microzone network pipeline",
            usable_claim="All blocking gates have been converted into explicit artifacts, tests, and next evidence requirements.",
            not_allowed_claim="No DN direct TUS parameter can currently be called a real mechanism-calibrated bidirectional window.",
            required_next_evidence="All priority-1 gates pass, then rerun DN30-style network with nonzero calibrated current and frozen validation splits.",
            next_implementation_hook="DN40 should implement the first real-input package interface: acoustic map + safety fields + cell response data import.",
            stop_rule="Final acceptance count must remain zero until every upstream gate passes.",
            priority=1,
        ),
    ]


def build_next_steps() -> list[NextStepRecord]:
    return [
        NextStepRecord(
            1,
            "DN40_real_input_package_contract",
            "skull_cerebellum_DN_acoustic_propagation",
            "Define a single input package schema for acoustic map, masks, safety metrics, and response tables.",
            "dn40_real_input_package_schema.json; dn40_input_audit.csv",
            "BabelBrain; k-Wave; OpenLIFU",
            "Package rejected unless voxel spacing, DN mask, PC/off-target masks, frequency, pressure, MI/TI, and temperature fields are present.",
        ),
        NextStepRecord(
            2,
            "DN41_channel_parameter_fit_interface",
            "TRPC6_Piezo_DN_pressure_to_current",
            "Create DN_E/DN_I_local/DN_I_NO mechanosensitive channel parameter tables and a zero-current gate test.",
            "dn41_channel_parameter_schema.csv; dn41_pressure_to_current_audit.csv",
            "Matsushita_2024_PNAS_TRPC6; Zhu_2023_PNAS_Piezo1; Yoo_2022_NatCommun",
            "Nonzero current permitted only with density, Erev, ion selectivity, pressure-Popen, kinetics, and uncertainty.",
        ),
        NextStepRecord(
            3,
            "DN42_cell_type_response_data_ingest",
            "DN_E_DN_I_cell_type_TUS_response",
            "Ingest DN36-compatible real or high-fidelity calcium/ephys data and run DN37 heldout fit.",
            "dn_cell_type_response_data.csv; dn37_heldout_predictions.csv",
            "Yu_2021_NatCommun; Zadeh_2024_BrainStim_PRF; Braun_2024_AuditoryConfound",
            "All three DN cell types pass sham, auditory control, heldout polarity, Ca, rebound, and burstiness gates.",
        ),
        NextStepRecord(
            4,
            "DN43_subtype_loop_evidence_ingest",
            "DN_I_local_DN_I_NO_cell_ratio",
            "Populate DN38 subtype and PC-DN-IO loop evidence tables with provenance and negative controls.",
            "dn_subtype_ratio_constraints.csv; pc_dn_io_loop_constraints.csv",
            "DN_DBS_technical_note; curated DN/DCN anatomy literature",
            "Subtype ratio and loop gates pass without optimizing solely on final DN_E rate.",
        ),
        NextStepRecord(
            5,
            "DN44_integrated_true_mechanism_rerun",
            "full_mechanism_calibrated_DN_direct_TUS_window",
            "Rerun the microzone network using calibrated acoustic dose and channel/response current rather than proxy polarity.",
            "dn44_integrated_summary.csv; dn44_full_gate_summary.json; figures",
            "all prior gates",
            "At least one beneficial and one worsening window relative to the same SCA baseline, with all full gates passing.",
        ),
    ]


def build_summary(
    gates: list[EvidenceGateRecord],
    literature: list[LiteratureAnchor],
    steps: list[NextStepRecord],
    *,
    seed: int,
) -> dict[str, Any]:
    counts = {level: sum(1 for row in gates if row.evidence_level == level) for level in ("pass", "partial", "unclear", "fail")}
    priority1_fail = [row.gate for row in gates if row.priority == 1 and row.evidence_level == "fail"]
    all_dn31_covered = set(DN31_GATES) <= {row.gate for row in gates}
    full_ready = all(row.full_calibration_gate_pass for row in gates if row.gate in DN31_GATES)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "gate-level evidence matrix only; no mechanism-calibrated DN direct TUS accepted window",
        "dn31_required_gates_covered": all_dn31_covered,
        "gate_count": len(gates),
        "literature_anchor_count": len(literature),
        "next_step_count": len(steps),
        "evidence_level_counts": counts,
        "priority1_failed_gates": priority1_fail,
        "full_mechanism_calibration_ready": full_ready,
        "mechanism_calibrated_accepted_count": 0,
        "most_important_next_step": "DN40_real_input_package_contract",
        "interpretation": (
            "DN direct TUS remains construction-level bidirectional evidence. The highest-value next move is to "
            "replace proxy dose/current/response inputs with a gated real-input package before any further "
            "parameter optimization."
        ),
    }


def build_report_zh(summary: dict[str, Any], gates: list[EvidenceGateRecord], steps: list[NextStepRecord]) -> str:
    gate_rows = "\n".join(
        "| {gate} | {level} | {priority} | {usable} | {blocked} | {next} |".format(
            gate=row.gate,
            level=row.evidence_level,
            priority=row.priority,
            usable=row.usable_claim,
            blocked=row.not_allowed_claim,
            next=row.required_next_evidence,
        )
        for row in gates
    )
    step_rows = "\n".join(
        f"| {row.order} | {row.step_id} | {row.target_gate} | {row.action} | {row.acceptance_criterion} |"
        for row in steps
    )
    return f"""# DN direct TUS 真实生物物理机制 gate-level evidence matrix（DN39）

Generated UTC: `{summary['generated_at_utc']}`

## 1. 总结论

DN39 的结论是保守的：当前项目已经有 DN direct TUS 的 construction-level 双向候选结果，但还没有真实生物物理机制校准后的 accepted window。总门控结果为：

- gate count: `{summary['gate_count']}`
- literature anchors: `{summary['literature_anchor_count']}`
- evidence levels: `{summary['evidence_level_counts']}`
- DN31 required gates covered: `{summary['dn31_required_gates_covered']}`
- full mechanism calibration ready: `{summary['full_mechanism_calibration_ready']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前允许写成：**DN direct TUS 已形成可审查的双向候选建模框架；真实机制层仍被声场、TRPC6/Piezo pressure-to-current、DN 细胞类型响应、安全边界和真实 Normal+TUS 验证阻断。**

不允许写成：**已经实现真实生物物理双向调控、已经确定治疗参数、或 TRPC6/Piezo 已在 DN 中校准。**

## 2. Gate-level evidence matrix

| gate | evidence level | priority | usable claim | not-allowed claim | next evidence |
| --- | --- | ---: | --- | --- | --- |
{gate_rows}

## 3. 下一轮最优实施顺序

| order | step | target gate | action | acceptance criterion |
| ---: | --- | --- | --- | --- |
{step_rows}

## 4. 整体审查

1. 当前最主要问题不是网络层是否能产生双向曲线，而是上游输入仍不是“真实声场 -> 真实通道电流 -> DN 细胞类型响应”链路。
2. `T-type Ca/KCa` 已能作为下游 rebound/adaptation 方程层使用，但不能替代 TRPC6/Piezo 或其他机械敏感通道的 pressure-to-current 校准。
3. `DN_I_local/DN_I_NO` 的分型有助于机制解释，但在 subtype ratio 和 PC-DN-IO loop 证据通过前仍是功能 proxy。
4. 高 duty/high PRF 的 negative/stress 结果可以作为风险窗口保留，但不能当作安全边界；安全必须由温升、MI/TI、空化风险和组织吸收来判定。
5. 下一步应优先做 DN40 real-input package contract，而不是继续扩大 proxy 参数扫描。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN39 机制证据边界

Generated UTC: `{summary['generated_at_utc']}`

- DN39 是证据门控矩阵，不是新调控结果。
- 允许结论：construction-level DN direct 双向候选存在；真实机制校准尚未完成。
- 禁止结论：真实生物物理双向调控已经实现；TRPC6/Piezo 已完成 DN 校准；demo pressure map 是 skull-aware；平均 DN_E rate 下降就是有效调控。
- 下一步优先级：先补 acoustic/safety/cell-type/channel real-input package，再重新运行网络。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    sources = load_source_summaries()
    gates = build_gate_records(sources)
    literature = build_literature_anchors()
    steps = build_next_steps()
    summary = build_summary(gates, literature, steps, seed=seed)

    outputs = {
        "gate_level_evidence_matrix": write_csv(output_dir / "dn39_gate_level_evidence_matrix.csv", [asdict(row) for row in gates]),
        "literature_anchor_matrix": write_csv(output_dir / "dn39_literature_anchor_matrix.csv", [asdict(row) for row in literature]),
        "next_step_plan": write_csv(output_dir / "dn39_next_step_plan.csv", [asdict(row) for row in steps]),
        "summary": str(output_dir / "dn39_gate_level_summary.json"),
        "report": str(output_dir / "dn39_gate_level_evidence_matrix_report_zh.md"),
        "boundary": str(output_dir / "dn39_mechanism_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, gates, steps), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_files": {key: str(path) for key, path in SOURCE_FILES.items()},
            "source_availability": {key: bool(value.get("_available")) for key, value in sources.items()},
            "reference_urls": REFERENCE_URLS,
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
