#!/usr/bin/env python3
"""DN53 real-data acquisition protocol for DN direct TUS calibration.

DN53 converts the DN52 real-data requirement checklist into an acquisition and
validation protocol. It does not generate example evidence, does not run the
network, and does not create accepted stimulation windows.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "53_dn_direct_tus_real_data_acquisition_protocol"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 530001

DN52_REQUIREMENTS = (
    PROJECT_ROOT
    / "paper_results"
    / "52_dn_direct_tus_validated_input_pack_examples"
    / "real_data_requirements.csv"
)

REQUIRED_BLOCKS = (
    "acoustic_dose",
    "safety",
    "mechanosensitive_channel",
    "cell_type_response",
    "subtype_ratio",
    "pc_dn_io_loop",
    "confound_healthy_cost",
)


@dataclass(frozen=True)
class AcquisitionProtocolRow:
    block: str
    acquisition_route: str
    wet_experiment_route: str
    validated_high_fidelity_route: str
    minimum_sample_count: int
    minimum_subject_or_preparation_count: int
    pressure_grid_kpa: str
    prf_grid_hz: str
    duty_grid: str
    sonication_duration_ms: str
    primary_measurements: str
    units_required: str
    negative_controls: str
    heldout_split_plan: str
    rejection_criteria: str
    downstream_gate_consumer: str
    literature_anchor: str
    evidence_boundary: str
    protocol_is_evidence: bool


@dataclass(frozen=True)
class MinimumDatasetManifestRow:
    block: str
    target_template: str
    minimum_real_rows: int
    required_cell_types_or_masks: str
    required_parameter_coverage: str
    required_control_coverage: str
    required_units: str
    accepted_provenance: str
    downstream_gate_consumer: str
    rejection_if_absent: str


@dataclass(frozen=True)
class BlockProtocolRow:
    block: str
    acquisition_route: str
    sample_definition: str
    minimum_n: int
    paired_design_required: bool
    allowed_provenance: str
    forbidden_substitutes: str
    downstream_gate_consumer: str
    status_before_data: str


@dataclass(frozen=True)
class NegativeControlPlanRow:
    block: str
    control_name: str
    purpose: str
    minimum_requirement: str
    fail_if: str
    downstream_gate_consumer: str


@dataclass(frozen=True)
class ValidationSplitPlanRow:
    block: str
    train_fraction: float
    heldout_fraction: float
    split_unit: str
    locked_before_model_fit: bool
    leakage_rejection_rule: str
    downstream_gate_consumer: str


@dataclass(frozen=True)
class LiteratureSupportRow:
    anchor_id: str
    year: int
    source: str
    doi_or_url: str
    protocol_module: str
    supports_protocol_requirement: str
    does_not_replace: str
    evidence_level: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.8g}"
    return value


def write_csv(path: Path, rows: Iterable[dict[str, Any]], *, fieldnames: list[str] | None = None) -> str:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = []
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


def read_csv(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _req_by_block() -> dict[str, dict[str, Any]]:
    rows = read_csv(DN52_REQUIREMENTS)
    return {row.get("block", ""): row for row in rows}


def build_literature_support() -> list[LiteratureSupportRow]:
    return [
        LiteratureSupportRow(
            "Yu_2021_NatCommun",
            2021,
            "Nature Communications",
            "https://www.nature.com/articles/s41467-021-22743-7",
            "cell_type_response",
            "Requires PRF-resolved, cell-type-separated response surfaces because E and I neurons can differ by PRF.",
            "DN_E/DN_I_local/DN_I_NO real response data",
            "mechanism anchor",
        ),
        LiteratureSupportRow(
            "Yoo_2022_NatCommun",
            2022,
            "Nature Communications",
            "https://www.nature.com/articles/s41467-022-28040-1",
            "mechanosensitive_channel;cell_type_response",
            "Requires Ca readouts and channel-amplification measurements during and after ultrasound.",
            "DN-specific channel density, pressure-current fit, or treatment efficacy",
            "mechanism anchor",
        ),
        LiteratureSupportRow(
            "Matsushita_2024_PNAS_TRPC6",
            2024,
            "PNAS",
            "https://www.pnas.org/doi/10.1073/pnas.2404877121",
            "mechanosensitive_channel",
            "Supports TRPC6 as a candidate mechanosensitive channel that must be measured or fitted.",
            "DN-specific TRPC6 calibration",
            "mechanism anchor",
        ),
        LiteratureSupportRow(
            "Piezo1_mechanotransduction_anchor",
            2023,
            "mechanosensitive-channel literature",
            "https://www.frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2023.1232308/full",
            "mechanosensitive_channel",
            "Supports including Piezo-family mechanotransduction as a candidate block.",
            "DN-specific Piezo1/Piezo2 pressure-current parameters",
            "candidate mechanism anchor",
        ),
        LiteratureSupportRow(
            "Zadeh_2024_BrainStimulation",
            2024,
            "Brain Stimulation",
            "https://www.brainstimjrnl.com/article/S1935-861X(24)00063-9/fulltext",
            "cell_type_response",
            "Supports PRF-dependent human TUS response testing and sustained inhibitory readouts.",
            "DN-specific inhibitory window",
            "parameter-response anchor",
        ),
        LiteratureSupportRow(
            "BabelBrain_2023_TUFFC",
            2023,
            "IEEE TUFFC / BabelBrain",
            "https://pubmed.ncbi.nlm.nih.gov/37155375/",
            "acoustic_dose",
            "Supports skull-aware acoustic dose modeling from MRI/CT/ZTE inputs.",
            "completed project-specific DN pressure map",
            "toolchain anchor",
        ),
        LiteratureSupportRow(
            "ITRUSST_reporting_2024",
            2024,
            "Brain Stimulation",
            "https://pubmed.ncbi.nlm.nih.gov/38670224/",
            "acoustic_dose;safety",
            "Supports standardized reporting of transducer, drive settings, acoustic output and protocol metadata.",
            "mechanism proof or safety approval for this project",
            "reporting standard anchor",
        ),
        LiteratureSupportRow(
            "ITRUSST_safety_2025",
            2025,
            "Brain Stimulation",
            "https://www.brainstimjrnl.com/article/S1935-861X(25)00353-5/fulltext",
            "safety",
            "Supports explicit thermal and mechanical safety metrics, thresholds, and uncertainty reporting.",
            "project-specific safety pass without data",
            "safety consensus anchor",
        ),
        LiteratureSupportRow(
            "Braun_2024_auditory_confound",
            2024,
            "auditory/somatosensory confound evidence",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC11349300/",
            "confound_healthy_cost",
            "Requires sham, auditory and somatosensory controls before attributing effects to direct DN stimulation.",
            "direct neural mechanism",
            "confound-control anchor",
        ),
        LiteratureSupportRow(
            "Kosnoff_2026_NatCommun",
            2026,
            "Nature Communications",
            "https://www.nature.com/articles/s41467-026-69853-8",
            "confound_healthy_cost;cell_type_response",
            "Supports a conservative distinction between subthreshold co-modulation and direct activation.",
            "DN direct suprathreshold efficacy",
            "human specificity caution",
        ),
        LiteratureSupportRow(
            "Darrow_2019_suppression",
            2019,
            "ultrasound suppression evidence",
            "https://pubmed.ncbi.nlm.nih.gov/31377096/",
            "cell_type_response",
            "Supports testing reversible suppression windows as a hypothesis.",
            "DN-specific suppression parameter prescription",
            "suppression analogy",
        ),
        LiteratureSupportRow(
            "PTZ_FUS_suppression_anchor",
            2019,
            "epileptiform suppression evidence",
            "https://pubmed.ncbi.nlm.nih.gov/31575487/",
            "cell_type_response;confound_healthy_cost",
            "Supports abnormal high-activity suppression as an analogy requiring negative controls.",
            "SCA/DN efficacy",
            "pathological-activity analogy",
        ),
        LiteratureSupportRow(
            "DN_DBS_target_anchor",
            2026,
            "DN intervention target literature",
            "https://pubmed.ncbi.nlm.nih.gov/41204790/",
            "subtype_ratio;pc_dn_io_loop",
            "Supports DN as a plausible network target for ataxia-oriented intervention studies.",
            "TUS mechanism or efficacy",
            "target-rationale anchor",
        ),
    ]


def build_acquisition_protocol_rows() -> list[AcquisitionProtocolRow]:
    req = _req_by_block()
    rows = [
        AcquisitionProtocolRow(
            block="acoustic_dose",
            acquisition_route="skull-aware simulation or experimentally measured field",
            wet_experiment_route="Hydrophone or MR-ARFI validation in phantom/ex vivo skull when feasible; register DN and PC/off-target masks.",
            validated_high_fidelity_route="BabelBrain, k-Wave, or OpenLIFU planning using MRI plus CT/ZTE skull model and exported pressure/thermal maps.",
            minimum_sample_count=5,
            minimum_subject_or_preparation_count=3,
            pressure_grid_kpa="25;50;75;100;150",
            prf_grid_hz="100;300;700;1000;1800",
            duty_grid="0.05;0.10;0.30;0.50;0.90",
            sonication_duration_ms="100;500;1000",
            primary_measurements="DN mean/p95 pressure, focus overlap, pressure gradient, PC/off-target exposure, skull model provenance.",
            units_required="kPa, Hz, fraction, ms, mm, voxel index, mask fraction",
            negative_controls="sham field, off-target PC mask, focus shifted outside DN, free-field versus skull-aware comparison",
            heldout_split_plan="hold out at least one subject/atlas and one PRF-duty-pressure stratum before fitting dose-response",
            rejection_criteria="missing skull or mask provenance; pressure outside lookup range; PC/off-target exposure explains main effect; no uncertainty report",
            downstream_gate_consumer=req.get("acoustic_dose", {}).get("downstream_gate", "DN45/DN46"),
            literature_anchor="BabelBrain_2023_TUFFC;ITRUSST_reporting_2024;OpenLIFU;k-Wave",
            evidence_boundary="Acoustic dose constrains local exposure only; it is not neural mechanism evidence.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="safety",
            acquisition_route="thermal/mechanical safety simulation or direct measurement",
            wet_experiment_route="Temperature monitoring or validated phantom/ex vivo measurement matched to pulse train; document MI/TI/cavitation checks.",
            validated_high_fidelity_route="k-Wave/BabelBrain thermal simulation with tissue absorption and exposure-duration sensitivity.",
            minimum_sample_count=5,
            minimum_subject_or_preparation_count=3,
            pressure_grid_kpa="25;50;75;100;150",
            prf_grid_hz="100;300;700;1000;1800",
            duty_grid="0.05;0.10;0.30;0.50;0.90",
            sonication_duration_ms="100;500;1000",
            primary_measurements="temperature rise, MI, MItc if available, TI, derated intensity, cavitation-risk label, exposure duration.",
            units_required="degC, MI, TI, W/cm2, ms, CEM43 if available",
            negative_controls="zero-output transducer, sham exposure, high-duty rejected sentinel, off-target thermal hotspot audit",
            heldout_split_plan="hold out highest duty and one subject/atlas from threshold fitting; test pass/fail without retuning",
            rejection_criteria="missing MI/TI/temperature; threshold source absent; unsafe thermal/mechanical metric; no uncertainty margin",
            downstream_gate_consumer=req.get("safety", {}).get("downstream_gate", "DN45/DN46"),
            literature_anchor="ITRUSST_safety_2025;ITRUSST_reporting_2024;BabelBrain_2023_TUFFC",
            evidence_boundary="Safety pass is required for rerun eligibility but does not prove efficacy or neural suppression.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="mechanosensitive_channel",
            acquisition_route="DN-specific experimental fit or validated high-fidelity channel model",
            wet_experiment_route="Patch clamp or calcium imaging in identified DN_E/DN_I_local/DN_I_NO preparations with TRPC6/Piezo perturbation where feasible.",
            validated_high_fidelity_route="DN cell-type model with explicit membrane area, channel density, Erev, Popen(P), tau(P), Ca permeability and uncertainty.",
            minimum_sample_count=30,
            minimum_subject_or_preparation_count=5,
            pressure_grid_kpa="25;50;75;100;150",
            prf_grid_hz="100;300;700;1000;1800",
            duty_grid="0.05;0.10;0.30;0.50;0.90",
            sonication_duration_ms="100;500;1000",
            primary_measurements="TRPC6/Piezo density or expression, pressure-current curve, Ca influx, activation/inactivation tau, fit uncertainty.",
            units_required="S/m2, um2, mV, pA, kPa, ms, fraction, DeltaF/F or concentration unit",
            negative_controls="channel blocker/knockdown or null model, zero pressure, out-of-range pressure rejection, cell-type label shuffle",
            heldout_split_plan="fit on a subset of pressures/duties and hold out at least one pressure level plus one cell-type replicate batch",
            rejection_criteria="surrogate-only state; missing DN cell-type identity; no pressure-current fit; no uncertainty; extrapolation outside valid range",
            downstream_gate_consumer=req.get("mechanosensitive_channel", {}).get("downstream_gate", "DN47"),
            literature_anchor="Yoo_2022_NatCommun;Matsushita_2024_PNAS_TRPC6;Piezo1_mechanotransduction_anchor",
            evidence_boundary="Candidate channel literature defines what to measure; it cannot replace DN-specific calibration.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="cell_type_response",
            acquisition_route="cell-type-separated DN response surface",
            wet_experiment_route="Identified DN_E/DN_I_local/DN_I_NO electrophysiology or calcium imaging during TUS, with stimulation and post-stimulation windows.",
            validated_high_fidelity_route="Validated DN cell-type model that reproduces baseline, f-I, Ca, adaptation, rebound, and TUS response against heldout data.",
            minimum_sample_count=45,
            minimum_subject_or_preparation_count=5,
            pressure_grid_kpa="25;50;75;100;150",
            prf_grid_hz="100;300;700;1000;1800",
            duty_grid="0.05;0.10;0.30;0.50;0.90",
            sonication_duration_ms="100;500;1000",
            primary_measurements="baseline/stim/post rate, burstiness, rebound, Ca response, DN_E/DN_I_local/DN_I_NO balance, sham and auditory controls.",
            units_required="Hz, spikes/s, ISI CV, unitless burst index, rebound index, DeltaF/F or concentration unit, kPa, Hz, fraction, ms",
            negative_controls="sham, auditory matched, somatosensory matched, off-target focus, Normal+TUS healthy-cost control, label-shuffle control",
            heldout_split_plan="pre-register train/heldout by preparation and by PRF-duty-pressure stratum; final gate uses heldout only",
            rejection_criteria="mean DN_E rate drop with rebound/burstiness increase; DN_I_local guardrail failure; DN_I_NO feedback risk; missing sham/auditory controls",
            downstream_gate_consumer=req.get("cell_type_response", {}).get("downstream_gate", "DN42/DN48"),
            literature_anchor="Yu_2021_NatCommun;Yoo_2022_NatCommun;Zadeh_2024_BrainStimulation;Darrow_2019_suppression;PTZ_FUS_suppression_anchor",
            evidence_boundary="A response surface can support model perturbation only after controls and heldout validation; it is not a treatment conclusion.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="subtype_ratio",
            acquisition_route="literature-curated, tracing, anatomical, or atlas evidence",
            wet_experiment_route="Cell counting, marker-based labeling, or tracing in dentate/deep cerebellar nuclei context with DN_I_local and DN_I_NO separated.",
            validated_high_fidelity_route="Validated atlas or published dataset mapping DN_E, DN_I_local and DN_I_NO fractions with uncertainty.",
            minimum_sample_count=3,
            minimum_subject_or_preparation_count=3,
            pressure_grid_kpa="not applicable",
            prf_grid_hz="not applicable",
            duty_grid="not applicable",
            sonication_duration_ms="not applicable",
            primary_measurements="population fraction, confidence interval, species, region, functional role, non-aggregation evidence.",
            units_required="fraction, count, confidence interval, region label",
            negative_controls="DN_I_local/DN_I_NO aggregation check, species mismatch flag, shuffled subtype identity",
            heldout_split_plan="hold out one source or atlas when fitting subtype-ratio sensitivity bounds",
            rejection_criteria="DN_I aggregated as a single mechanism; no species/region context; no confidence interval or sensitivity range",
            downstream_gate_consumer=req.get("subtype_ratio", {}).get("downstream_gate", "DN43"),
            literature_anchor="DN_DBS_target_anchor;CN_microcircuitry;Sox14;DN_review",
            evidence_boundary="Subtype ratio constrains the network prior; it does not prove ultrasound response.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="pc_dn_io_loop",
            acquisition_route="literature-curated or tracing-based PC-DN-IO loop constraints",
            wet_experiment_route="Tracing, optogenetic/electrophysiological connectivity, or literature-curated receptor/weight/delay constraints.",
            validated_high_fidelity_route="Validated cerebellar loop model with PC->DN_E, DN_I_NO->IO and IO->PC directionality preserved.",
            minimum_sample_count=3,
            minimum_subject_or_preparation_count=3,
            pressure_grid_kpa="not applicable",
            prf_grid_hz="not applicable",
            duty_grid="not applicable",
            sonication_duration_ms="not applicable",
            primary_measurements="source/target, receptor, weight, delay, microzone rule, negative-control edge, directionality.",
            units_required="probability, nS or pA, ms, receptor label, microzone id",
            negative_controls="shuffled edge, wrong-direction edge, PC direct TUS gain = 0 comparator, off-target PC exposure audit",
            heldout_split_plan="hold out at least one connection family or source when calibrating loop sensitivity",
            rejection_criteria="directionality unclear; PC comparator written as DN direct mechanism; DN_I_NO mixed into local inhibition gate",
            downstream_gate_consumer=req.get("pc_dn_io_loop", {}).get("downstream_gate", "DN43"),
            literature_anchor="DN_DBS_target_anchor;CN_microcircuitry;olivocerebellar_loop",
            evidence_boundary="Loop constraints prevent misattribution; they are not DN direct TUS efficacy evidence.",
            protocol_is_evidence=False,
        ),
        AcquisitionProtocolRow(
            block="confound_healthy_cost",
            acquisition_route="paired experimental or validated high-fidelity control dataset",
            wet_experiment_route="Run sham, auditory, somatosensory, off-target and Normal+TUS controls paired to each DN direct TUS parameter set.",
            validated_high_fidelity_route="Validated model or dataset with same parameter grid and paired seed/session design for SCA+TUS and Normal+TUS.",
            minimum_sample_count=30,
            minimum_subject_or_preparation_count=5,
            pressure_grid_kpa="25;50;75;100;150",
            prf_grid_hz="100;300;700;1000;1800",
            duty_grid="0.05;0.10;0.30;0.50;0.90",
            sonication_duration_ms="100;500;1000",
            primary_measurements="healthy-cost score, DN_E rate/burst/rebound change, auditory/somatosensory readouts, off-target exposure.",
            units_required="unitless score, Hz, burst index, rebound index, kPa, control labels",
            negative_controls="sham, auditory matched, somatosensory matched, off-target, Normal+TUS, parameter-permuted control",
            heldout_split_plan="lock heldout sessions before model fitting; final acceptance requires heldout healthy-cost pass",
            rejection_criteria="control mismatch; healthy-cost fail; off-target explains effect; tFUS-only effect confounded by auditory/somatosensory response",
            downstream_gate_consumer=req.get("confound_healthy_cost", {}).get("downstream_gate", "DN49"),
            literature_anchor="Braun_2024_auditory_confound;Kosnoff_2026_NatCommun;ITRUSST_reporting_2024",
            evidence_boundary="Controls support specificity and safety of interpretation; they do not establish treatment efficacy.",
            protocol_is_evidence=False,
        ),
    ]
    return rows


def build_minimum_dataset_manifest(rows: list[AcquisitionProtocolRow]) -> list[MinimumDatasetManifestRow]:
    target_templates = {
        "acoustic_dose": "templates/acoustic_dose_real_input_template.csv",
        "safety": "templates/safety_real_input_template.csv",
        "mechanosensitive_channel": "templates/channel_fit_parameters_template.csv",
        "cell_type_response": "templates/cell_type_response_template.csv",
        "subtype_ratio": "templates/subtype_ratio_evidence_template.csv",
        "pc_dn_io_loop": "templates/pc_dn_io_loop_evidence_template.csv",
        "confound_healthy_cost": "templates/confound_healthy_cost_controls_template.csv",
    }
    real_rows = {
        "acoustic_dose": 15,
        "safety": 15,
        "mechanosensitive_channel": 30,
        "cell_type_response": 45,
        "subtype_ratio": 3,
        "pc_dn_io_loop": 4,
        "confound_healthy_cost": 30,
    }
    required_objects = {
        "acoustic_dose": "DN mask, PC/off-target mask, skull/tissue model",
        "safety": "temperature, MI/MItc, TI, intensity, cavitation-risk metrics",
        "mechanosensitive_channel": "DN_E, DN_I_local, DN_I_NO x TRPC6/Piezo",
        "cell_type_response": "DN_E, DN_I_local, DN_I_NO under SCA, Normal, sham and TUS",
        "subtype_ratio": "DN_E, DN_I_local, DN_I_NO fractions with uncertainty",
        "pc_dn_io_loop": "PC->DN_E, DN_I_NO->IO, IO->PC and negative-control edge",
        "confound_healthy_cost": "Normal+TUS, sham, auditory, somatosensory and off-target controls",
    }
    accepted = {
        "acoustic_dose": "skull_aware_simulation;atlas_skull_aware_simulation;experimentally_measured_field",
        "safety": "thermal_simulation;experimentally_measured_temperature;validated_safety_model",
        "mechanosensitive_channel": "experimental_fit;validated_high_fidelity_model",
        "cell_type_response": "experimental_fit;validated_high_fidelity_model",
        "subtype_ratio": "literature_curated;experimental_tracing;anatomical_dataset;validated_atlas_model",
        "pc_dn_io_loop": "literature_curated;experimental_tracing;anatomical_dataset;validated_high_fidelity_model",
        "confound_healthy_cost": "experimental_fit;validated_high_fidelity_model",
    }
    manifest: list[MinimumDatasetManifestRow] = []
    for row in rows:
        manifest.append(
            MinimumDatasetManifestRow(
                block=row.block,
                target_template=target_templates[row.block],
                minimum_real_rows=real_rows[row.block],
                required_cell_types_or_masks=required_objects[row.block],
                required_parameter_coverage=f"pressure={row.pressure_grid_kpa}; PRF={row.prf_grid_hz}; duty={row.duty_grid}; duration={row.sonication_duration_ms}",
                required_control_coverage=row.negative_controls,
                required_units=row.units_required,
                accepted_provenance=accepted[row.block],
                downstream_gate_consumer=row.downstream_gate_consumer,
                rejection_if_absent=f"{row.block}_real_dataset_absent_or_incomplete",
            )
        )
    return manifest


def build_block_protocol_rows(rows: list[AcquisitionProtocolRow]) -> list[BlockProtocolRow]:
    sample_defs = {
        "acoustic_dose": "one subject/atlas x one complete acoustic parameter field",
        "safety": "one subject/atlas x one complete safety simulation/measurement",
        "mechanosensitive_channel": "one identified DN cell-type/channel replicate",
        "cell_type_response": "one identified cell-type preparation/session over one parameter stratum",
        "subtype_ratio": "one independent anatomical/literature/atlas source",
        "pc_dn_io_loop": "one independent connection-family source or tracing dataset",
        "confound_healthy_cost": "one paired control session matched to one TUS parameter stratum",
    }
    forbidden = (
        "DN30 proxy windows; DN52 software_path_example_pack; literature anchors without "
        "DN-specific values; averaged DN_E rate drop without burst/rebound/control gates"
    )
    return [
        BlockProtocolRow(
            block=row.block,
            acquisition_route=row.acquisition_route,
            sample_definition=sample_defs[row.block],
            minimum_n=row.minimum_sample_count,
            paired_design_required=row.block in {"cell_type_response", "confound_healthy_cost"},
            allowed_provenance="see minimum_viable_real_dataset_manifest.csv",
            forbidden_substitutes=forbidden,
            downstream_gate_consumer=row.downstream_gate_consumer,
            status_before_data="blocked; protocol is not evidence",
        )
        for row in rows
    ]


def build_negative_control_plan(rows: list[AcquisitionProtocolRow]) -> list[NegativeControlPlanRow]:
    out: list[NegativeControlPlanRow] = []
    for row in rows:
        controls = [item.strip() for item in row.negative_controls.split(",") if item.strip()]
        for control in controls:
            out.append(
                NegativeControlPlanRow(
                    block=row.block,
                    control_name=control,
                    purpose=f"Reject non-specific or proxy explanation for {row.block}.",
                    minimum_requirement="pre-registered and paired with the relevant real-data row where applicable",
                    fail_if=f"{control} missing or explains the apparent DN direct TUS effect",
                    downstream_gate_consumer=row.downstream_gate_consumer,
                )
            )
    return out


def build_validation_split_plan(rows: list[AcquisitionProtocolRow]) -> list[ValidationSplitPlanRow]:
    out: list[ValidationSplitPlanRow] = []
    for row in rows:
        split_unit = "subject_or_preparation"
        if row.block in {"acoustic_dose", "safety"}:
            split_unit = "subject_or_atlas"
        elif row.block in {"subtype_ratio", "pc_dn_io_loop"}:
            split_unit = "source_dataset"
        out.append(
            ValidationSplitPlanRow(
                block=row.block,
                train_fraction=0.7,
                heldout_fraction=0.3,
                split_unit=split_unit,
                locked_before_model_fit=True,
                leakage_rejection_rule="reject if heldout rows are used to tune model weights, response labels, or acceptance thresholds",
                downstream_gate_consumer=row.downstream_gate_consumer,
            )
        )
    return out


def build_summary(
    protocol_rows: list[AcquisitionProtocolRow],
    manifest_rows: list[MinimumDatasetManifestRow],
    negative_rows: list[NegativeControlPlanRow],
    split_rows: list[ValidationSplitPlanRow],
    literature_rows: list[LiteratureSupportRow],
    *,
    seed: int,
) -> dict[str, Any]:
    blocks = {row.block for row in protocol_rows}
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real-data acquisition protocol only; protocol is not evidence, no network rerun, no mechanism pass",
        "protocol_block_count": len(protocol_rows),
        "manifest_block_count": len(manifest_rows),
        "negative_control_count": len(negative_rows),
        "validation_split_count": len(split_rows),
        "literature_support_count": len(literature_rows),
        "required_blocks_covered": sorted(blocks),
        "all_required_blocks_covered": set(REQUIRED_BLOCKS) == blocks,
        "example_rows_generated": False,
        "protocol_counted_as_real_evidence": False,
        "ready_for_real_biophysical_network_rerun": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "next_required_action": [
            "Collect or simulate skull-aware acoustic and safety rows, then rerun DN45/DN46.",
            "Acquire DN_E/DN_I_local/DN_I_NO channel and cell-response calibration data, then rerun DN47 and DN42/DN48.",
            "Curate subtype and PC-DN-IO loop evidence, then rerun DN43.",
            "Acquire paired sham/auditory/somatosensory/off-target/Normal+TUS controls, then rerun DN49.",
            "Only after all upstream gates pass should DN44 allow a real-biophysical network rerun.",
        ],
    }


def build_protocol_doc(
    summary: dict[str, Any],
    protocol_rows: list[AcquisitionProtocolRow],
    manifest_rows: list[MinimumDatasetManifestRow],
    literature_rows: list[LiteratureSupportRow],
) -> str:
    block_rows = "\n".join(
        f"| {row.block} | {row.acquisition_route} | n>={row.minimum_sample_count} | {row.pressure_grid_kpa} | {row.prf_grid_hz} | {row.duty_grid} | {row.downstream_gate_consumer} |"
        for row in protocol_rows
    )
    manifest = "\n".join(
        f"| {row.block} | {row.target_template} | {row.minimum_real_rows} | {row.required_cell_types_or_masks} | {row.accepted_provenance} |"
        for row in manifest_rows
    )
    lit = "\n".join(
        f"| {row.anchor_id} | {row.source} | {row.protocol_module} | {row.supports_protocol_requirement} | {row.does_not_replace} |"
        for row in literature_rows
    )
    return f"""# DN53：DN direct TUS 真实数据采集与高保真校准协议

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN53 的作用是把 DN52 的真实数据需求转成可执行、可拒绝、可复现实验/高保真仿真协议。**protocol is not evidence**：本分支不运行网络、不生成示例数据、不产生 accepted window，也不宣称 DN direct TUS 已实现真实生物物理双向调控。

当前状态：

- all_required_blocks_covered: `{summary['all_required_blocks_covered']}`
- protocol_block_count: `{summary['protocol_block_count']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. 采集协议总表

| block | acquisition route | minimum n | pressure kPa | PRF Hz | duty | downstream gate |
| --- | --- | ---: | --- | --- | --- | --- |
{block_rows}

## 3. 最小真实数据集清单

| block | target template | minimum real rows | required objects | accepted provenance |
| --- | --- | ---: | --- | --- |
{manifest}

## 4. 关键拒绝原则

1. 任何 `software_path`、synthetic、surrogate 或 DN30 proxy window 均不能解除真实机制 gate。
2. DN_E 平均发放率下降但 rebound、burstiness、DN_I_local guardrail、DN_I_NO feedback 或 healthy-cost 任一失败时，必须拒绝。
3. 文献锚点只能说明“为什么要采集这一类数据”，不能替代 DN_E/DN_I_local/DN_I_NO 的真实参数。
4. acoustic/safety 通过只说明可给定局部剂量和安全边界，不能替代细胞响应或通道校准。
5. PC 只能作为 comparator/off-target/upstream control；不能把 PC comparator 写成 DN direct 机制。

## 5. 文献支撑与证据边界

| anchor | source | module | supports protocol requirement | does not replace |
| --- | --- | --- | --- | --- |
{lit}

## 6. 下一步

下一轮应进入 DN54：真实数据包合规性预检器。DN54 应读取本协议定义的最小数据集，逐项判定字段、单位、provenance、negative control、heldout split 是否合格；在真实数据未进入前，DN49/DN44 必须继续 blocked。
"""


def build_boundary_doc(summary: dict[str, Any]) -> str:
    return f"""# DN53 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN53 是真实数据采集协议，不是已采集证据；protocol is not evidence。
- DN53 不运行 DN direct TUS 网络，不更新 DN30/DN49/DN44 的 accepted count。
- 当前 `ready_for_real_biophysical_network_rerun = false`。
- 当前 `mechanism_calibrated_accepted_count = 0`。
- TRPC6/Piezo/Ca/KCa/T-type/rebound 只有在 DN_E/DN_I_local/DN_I_NO 的真实实验拟合或 validated high-fidelity model 数据进入并通过 gate 后，才可从 surrogate 升级为机制约束参数。
- 所有文献锚点仅支撑采集设计与拒绝边界，不替代项目特异参数。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    protocol_rows = build_acquisition_protocol_rows()
    manifest_rows = build_minimum_dataset_manifest(protocol_rows)
    block_rows = build_block_protocol_rows(protocol_rows)
    negative_rows = build_negative_control_plan(protocol_rows)
    split_rows = build_validation_split_plan(protocol_rows)
    literature_rows = build_literature_support()
    summary = build_summary(
        protocol_rows,
        manifest_rows,
        negative_rows,
        split_rows,
        literature_rows,
        seed=seed,
    )
    outputs = {
        "protocol": str(output_dir / "real_data_acquisition_protocol_zh.md"),
        "minimum_dataset_manifest": write_csv(output_dir / "minimum_viable_real_dataset_manifest.csv", [asdict(row) for row in manifest_rows]),
        "block_protocol": write_csv(output_dir / "dn53_acquisition_block_protocol.csv", [asdict(row) for row in block_rows]),
        "negative_control_plan": write_csv(output_dir / "dn53_negative_control_plan.csv", [asdict(row) for row in negative_rows]),
        "validation_split_plan": write_csv(output_dir / "dn53_validation_split_plan.csv", [asdict(row) for row in split_rows]),
        "literature_support": write_csv(output_dir / "dn53_literature_support_matrix.csv", [asdict(row) for row in literature_rows]),
        "summary": str(output_dir / "dn53_real_data_acquisition_protocol_summary.json"),
        "boundary": str(output_dir / "dn53_real_data_acquisition_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    Path(outputs["protocol"]).write_text(build_protocol_doc(summary, protocol_rows, manifest_rows, literature_rows), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_doc(summary), encoding="utf-8")
    write_json(Path(outputs["summary"]), summary)
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_files": {"dn52_requirements": str(DN52_REQUIREMENTS)},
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
