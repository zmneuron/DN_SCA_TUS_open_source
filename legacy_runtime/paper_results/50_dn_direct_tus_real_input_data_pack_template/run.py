#!/usr/bin/env python3
"""DN50 real-input data-pack template.

DN49 showed that all real-biophysical preflight gates remain blocked.  DN50
does not run a network and does not create synthetic evidence.  It creates a
data-pack template and acquisition-priority document for the seven evidence
blocks that must be filled before a real-biophysical DN direct TUS rerun can be
considered.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "50_dn_direct_tus_real_input_data_pack_template"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 500001

DN49_SUMMARY = PROJECT_ROOT / "paper_results" / "49_dn_direct_tus_integrated_preflight_dashboard" / "dn49_integrated_preflight_summary.json"
DN49_GATE_TABLE = PROJECT_ROOT / "paper_results" / "49_dn_direct_tus_integrated_preflight_dashboard" / "dn49_integrated_preflight_gate_table.csv"

ALLOWED_REAL_PROVENANCE = (
    "experimental_fit",
    "validated_high_fidelity_model",
    "skull_aware_simulation",
    "atlas_skull_aware_simulation",
    "experimentally_measured_field",
    "thermal_simulation",
    "experimentally_measured_temperature",
    "validated_safety_model",
    "literature_curated",
    "experimental_tracing",
    "anatomical_dataset",
    "validated_atlas_model",
)


@dataclass(frozen=True)
class DataPackField:
    block: str
    template_file: str
    field_name: str
    unit: str
    required: bool
    biological_object: str
    code_consumer: str
    accepted_provenance: str
    example_valid_value: str
    synthetic_policy: str
    rejection_if_missing: str
    literature_anchor: str
    evidence_boundary: str


@dataclass(frozen=True)
class DataPackManifestRow:
    block: str
    template_file: str
    required_field_count: int
    required_for_gate: str
    current_dn49_gate_status: str
    priority: int
    real_data_source_options: str
    cannot_be_replaced_by: str
    next_action: str


@dataclass(frozen=True)
class LiteratureBoundaryRow:
    anchor_id: str
    year: int
    source: str
    mechanism_layer: str
    supports: str
    does_not_support: str
    use_in_model: str
    url_or_doi: str


@dataclass(frozen=True)
class EmptyTemplateStatusRow:
    template_file: str
    block: str
    row_count: int
    intentionally_empty: bool
    reason: str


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


def read_json(path: Path) -> dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _add(
    rows: list[DataPackField],
    *,
    block: str,
    template_file: str,
    field_name: str,
    unit: str,
    biological_object: str,
    code_consumer: str,
    provenance: str,
    example: str,
    synthetic_policy: str,
    rejection: str,
    anchor: str,
    boundary: str,
    required: bool = True,
) -> None:
    rows.append(
        DataPackField(
            block=block,
            template_file=template_file,
            field_name=field_name,
            unit=unit,
            required=required,
            biological_object=biological_object,
            code_consumer=code_consumer,
            accepted_provenance=provenance,
            example_valid_value=example,
            synthetic_policy=synthetic_policy,
            rejection_if_missing=rejection,
            literature_anchor=anchor,
            evidence_boundary=boundary,
        )
    )


def build_data_pack_fields() -> list[DataPackField]:
    rows: list[DataPackField] = []
    no_synth = "synthetic rows are allowed only for software tests and must not be counted as real evidence"

    acoustic_file = "templates/acoustic_dose_real_input_template.csv"
    for field, unit, example, role in (
        ("source_type", "category", "skull_aware_simulation", "real acoustic provenance"),
        ("acoustic_solver", "category", "BabelBrain", "solver/tool identity"),
        ("subject_or_atlas_id", "text", "subject_001_or_MNI152", "anatomical context"),
        ("voxel_spacing_mm", "mm", "0.5,0.5,0.5", "pressure-map geometry"),
        ("carrier_frequency_hz", "Hz", "500000", "carrier frequency"),
        ("pressure_map_path", "path", "pressure_map.npz", "local pressure field"),
        ("pressure_unit", "category", "kPa", "pressure unit"),
        ("dn_mask_path", "path", "dn_mask.nii.gz", "DN target mask"),
        ("pc_offtarget_mask_path", "path", "pc_mask.nii.gz", "off-target mask"),
        ("dn_mean_pressure_kpa", "kPa", "100", "DN dose mean"),
        ("dn_p95_pressure_kpa", "kPa", "130", "DN high-dose summary"),
        ("pc_offtarget_ratio", "fraction", "0.08", "PC/off-target exposure"),
        ("skull_model_present", "boolean", "true", "skull-aware propagation"),
        ("tissue_property_source", "citation/path", "atlas_tissue_table.csv", "medium parameter provenance"),
    ):
        _add(
            rows,
            block="acoustic_dose",
            template_file=acoustic_file,
            field_name=field,
            unit=unit,
            biological_object="skull-cerebellum-DN acoustic field",
            code_consumer="DN45 -> DN46 -> DN40 -> DN49",
            provenance="skull_aware_simulation;atlas_skull_aware_simulation;experimentally_measured_field",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="BabelBrain;k-Wave;OpenLIFU",
            boundary="Supports local acoustic dose only; does not prove DN neural response.",
        )

    safety_file = "templates/safety_real_input_template.csv"
    for field, unit, example, role in (
        ("source_type", "category", "thermal_simulation", "safety provenance"),
        ("temperature_rise_c", "degC", "0.2", "thermal safety"),
        ("max_temperature_rise_c", "degC", "1.0", "temperature threshold"),
        ("mechanical_index", "MI", "0.3", "mechanical safety"),
        ("max_mechanical_index", "MI", "1.9", "MI threshold"),
        ("thermal_index", "TI", "0.2", "thermal index"),
        ("max_thermal_index", "TI", "1.0", "TI threshold"),
        ("derated_intensity_w_cm2", "W/cm2", "0.5", "derated intensity"),
        ("cavitation_risk", "category/probability", "low", "cavitation boundary"),
        ("exposure_duration_ms", "ms", "500", "exposure duration"),
        ("safety_threshold_source", "citation/path", "local_safety_threshold.md", "threshold provenance"),
    ):
        _add(
            rows,
            block="safety",
            template_file=safety_file,
            field_name=field,
            unit=unit,
            biological_object="thermal and mechanical safety state",
            code_consumer="DN45 -> DN46 -> DN40 -> DN49",
            provenance="thermal_simulation;experimentally_measured_temperature;validated_safety_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="k-Wave heating;BabelBrain thermal modeling;local safety standard",
            boundary="Supports exposure safety audit only; does not establish neuromodulatory efficacy.",
        )

    channel_file = "templates/channel_fit_parameters_template.csv"
    for field, unit, example in (
        ("channel", "category", "TRPC6"),
        ("cell_type", "category", "DN_E"),
        ("provenance_type", "category", "experimental_fit"),
        ("channel_density_s_per_m2", "S/m2", "0.05"),
        ("channel_density_unit", "text", "S/m2"),
        ("membrane_area_um2", "um2", "1000"),
        ("membrane_area_unit", "text", "um2"),
        ("reversal_potential_mV", "mV", "0"),
        ("reversal_potential_unit", "text", "mV"),
        ("ca_permeability_fraction", "fraction", "0.25"),
        ("pressure_half_activation_kpa", "kPa", "80"),
        ("pressure_slope_kpa", "kPa", "20"),
        ("pressure_unit", "text", "kPa"),
        ("max_open_probability", "fraction", "0.8"),
        ("activation_tau_ms", "ms", "4"),
        ("inactivation_tau_ms", "ms", "80"),
        ("tau_unit", "text", "ms"),
        ("fit_uncertainty", "unitless or CI", "0.1"),
        ("valid_pressure_min_kpa", "kPa", "25"),
        ("valid_pressure_max_kpa", "kPa", "150"),
        ("current_output_unit", "text", "pA"),
        ("source_url_or_doi", "text", "doi_or_url"),
        ("species_or_model", "text", "mouse_DN_or_validated_model"),
    ):
        _add(
            rows,
            block="mechanosensitive_channel",
            template_file=channel_file,
            field_name=field,
            unit=unit,
            biological_object="TRPC6/Piezo pressure-to-current parameters",
            code_consumer="DN47 -> DN48 -> DN49",
            provenance="experimental_fit;validated_high_fidelity_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="Matsushita_2024_PNAS_TRPC6;Zhu_2023_PNAS_Piezo1;Yoo_2022_NatCommun",
            boundary="Literature anchors support candidate channels, not DN-specific parameter values.",
        )

    response_file = "templates/cell_type_response_template.csv"
    for field, unit, example in (
        ("cell_type", "category", "DN_E"),
        ("network_state", "category", "SCA"),
        ("local_pressure_kpa", "kPa", "100"),
        ("carrier_frequency_hz", "Hz", "500000"),
        ("prf_hz", "Hz", "700"),
        ("duty_cycle", "fraction", "0.3"),
        ("sonication_duration_ms", "ms", "500"),
        ("baseline_rate_hz", "Hz", "60"),
        ("stim_rate_hz", "Hz", "50"),
        ("post_rate_hz", "Hz", "51"),
        ("delta_rate_hz", "Hz", "-10"),
        ("ca_response", "DeltaF/F or concentration", "0.2"),
        ("rebound_index", "unitless", "0.05"),
        ("burstiness", "unitless", "0.3"),
        ("sham_matched", "boolean", "true"),
        ("auditory_control_matched", "boolean", "true"),
        ("split", "train/heldout", "heldout"),
        ("source_type", "category", "experimental_fit"),
        ("experiment_or_model_id", "text", "DN_E_TUS_response_001"),
    ):
        _add(
            rows,
            block="cell_type_response",
            template_file=response_file,
            field_name=field,
            unit=unit,
            biological_object="DN_E/DN_I_local/DN_I_NO TUS response",
            code_consumer="DN42 -> DN48 -> DN49",
            provenance="experimental_fit;validated_high_fidelity_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="Yu_2021_NatCommun;Yoo_2022_NatCommun;Zadeh_2024_BrainStimulation",
            boundary="Supports cell-type response surface only after controls and heldout split pass.",
        )

    subtype_file = "templates/subtype_ratio_evidence_template.csv"
    for field, unit, example in (
        ("population", "category", "DN_I_local"),
        ("count_or_fraction", "fraction", "0.15"),
        ("evidence_source", "citation/path", "literature_or_dataset"),
        ("species_context", "text", "mouse_or_human"),
        ("brain_region_context", "text", "dentate_nucleus"),
        ("functional_role", "text", "local_inhibition"),
        ("distinct_parameters", "text", "ratio_and_role_distinct_from_DN_I_NO"),
        ("validation_status", "text", "literature_curated_or_experimental"),
        ("source_type", "category", "literature_curated"),
        ("experiment_or_model_id", "text", "DN_subtype_ratio_001"),
        ("confidence_interval", "text", "0.10-0.20"),
        ("evidence_note", "text", "DN_I_local not aggregated with DN_I_NO"),
    ):
        _add(
            rows,
            block="subtype_ratio",
            template_file=subtype_file,
            field_name=field,
            unit=unit,
            biological_object="DN_E/DN_I_local/DN_I_NO population proportions",
            code_consumer="DN43 -> DN49",
            provenance="literature_curated;experimental_tracing;anatomical_dataset;validated_atlas_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="Sox14_2019;CN_microcircuitry_2011;DN_review_2024",
            boundary="Supports subtype ratio constraints, not ultrasound response by itself.",
        )

    loop_file = "templates/pc_dn_io_loop_evidence_template.csv"
    for field, unit, example in (
        ("source_population", "category", "PC"),
        ("target_population", "category", "DN_E"),
        ("connection_probability", "probability", "0.5"),
        ("weight_nS", "nS", "1.0"),
        ("delay_ms", "ms", "2.0"),
        ("synapse_type", "category", "GABA_A"),
        ("receptor_or_mechanism", "text", "GABA_A"),
        ("connection_rule", "text", "microzone_or_tracing_based"),
        ("target_compartment", "text", "soma"),
        ("spatial_rule", "text", "microzone_constrained"),
        ("evidence_source", "citation/path", "tracing_or_literature"),
        ("species_context", "text", "mouse_or_human"),
        ("brain_region_context", "text", "cerebellar_cortex_to_DN"),
        ("source_type", "category", "experimental_tracing"),
        ("experiment_or_model_id", "text", "PC_DN_IO_loop_001"),
        ("negative_control", "boolean", "false"),
        ("validation_status", "text", "literature_curated_or_experimental"),
        ("evidence_note", "text", "canonical_edge_or_negative_control"),
    ):
        _add(
            rows,
            block="pc_dn_io_loop",
            template_file=loop_file,
            field_name=field,
            unit=unit,
            biological_object="PC-DN-IO loop connectivity",
            code_consumer="DN43 -> DN49",
            provenance="literature_curated;experimental_tracing;anatomical_dataset;validated_high_fidelity_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="CN_microcircuitry_2011;olivocerebellar_loop_2022;DN_review_2024",
            boundary="Supports loop constraints, not DN direct TUS efficacy.",
        )

    controls_file = "templates/confound_healthy_cost_controls_template.csv"
    for field, unit, example in (
        ("control_session_id", "text", "session_001"),
        ("condition", "category", "Normal+TUS"),
        ("sham_matched", "boolean", "true"),
        ("auditory_control_matched", "boolean", "true"),
        ("somatosensory_control_matched", "boolean", "true"),
        ("sound_masking_or_recording", "text", "recorded"),
        ("offtarget_stimulation_control", "boolean", "true"),
        ("normal_tus_healthy_cost_score", "unitless", "0.05"),
        ("dn_e_rate_change_hz", "Hz", "0.5"),
        ("dn_e_burstiness_change", "unitless", "0.0"),
        ("rebound_change", "unitless", "0.0"),
        ("source_type", "category", "experimental_fit"),
        ("experiment_or_model_id", "text", "healthy_cost_001"),
        ("evidence_note", "text", "normal+TUS does not produce abnormal DN_E"),
    ):
        _add(
            rows,
            block="confound_healthy_cost",
            template_file=controls_file,
            field_name=field,
            unit=unit,
            biological_object="auditory/somatosensory/off-target and Normal+TUS controls",
            code_consumer="DN40 -> DN48 -> DN49",
            provenance="experimental_fit;validated_high_fidelity_model",
            example=example,
            synthetic_policy=no_synth,
            rejection=f"missing_{field}",
            anchor="Braun_2024_auditory_confound;Kosnoff_2026_NatCommun;human_tFUS_controls",
            boundary="Supports specificity and healthy-cost gates, not treatment efficacy.",
        )
    return rows


def build_manifest(fields: list[DataPackField], dn49_gate_rows: list[dict[str, Any]]) -> list[DataPackManifestRow]:
    gate_status = {row.get("gate_name", ""): row.get("observed_status", "missing") for row in dn49_gate_rows}
    block_to_gate = {
        "acoustic_dose": "acoustic_safety_context",
        "safety": "acoustic_safety_context",
        "mechanosensitive_channel": "mechanosensitive_channel_current",
        "cell_type_response": "cell_type_response_bridge",
        "subtype_ratio": "subtype_loop_evidence",
        "pc_dn_io_loop": "subtype_loop_evidence",
        "confound_healthy_cost": "confound_and_healthy_cost_controls",
    }
    priority = {
        "acoustic_dose": 1,
        "safety": 1,
        "mechanosensitive_channel": 2,
        "cell_type_response": 2,
        "subtype_ratio": 3,
        "pc_dn_io_loop": 3,
        "confound_healthy_cost": 1,
    }
    grouped: dict[str, list[DataPackField]] = {}
    for field in fields:
        grouped.setdefault(field.block, []).append(field)
    rows: list[DataPackManifestRow] = []
    for block, block_fields in grouped.items():
        template = block_fields[0].template_file
        rows.append(
            DataPackManifestRow(
                block=block,
                template_file=template,
                required_field_count=sum(1 for field in block_fields if field.required),
                required_for_gate=block_to_gate[block],
                current_dn49_gate_status=gate_status.get(block_to_gate[block], "missing"),
                priority=priority[block],
                real_data_source_options=block_fields[0].accepted_provenance,
                cannot_be_replaced_by="DN30 proxy windows; synthetic rows; literature anchors without DN-specific values",
                next_action=f"Fill {template} with real or validated high-fidelity rows and rerun upstream gate.",
            )
        )
    return sorted(rows, key=lambda row: (row.priority, row.block))


def build_literature_boundaries() -> list[LiteratureBoundaryRow]:
    return [
        LiteratureBoundaryRow("Yu_2021_NatCommun", 2021, "Nature Communications", "cell-type/PRF selectivity", "PRF can bias functional responses across excitatory/inhibitory populations.", "DN_E/DN_I_local/DN_I_NO parameters or treatment efficacy.", "Anchor cell-type response schema and PRF sweep rationale.", "https://www.nature.com/articles/s41467-021-22743-7"),
        LiteratureBoundaryRow("Yoo_2022_NatCommun", 2022, "Nature Communications", "mechanosensitive Ca/channel amplification", "Mechanical Ca influx and ion-channel amplification can support ultrasound excitation mechanisms.", "DN-specific TRPC6/Piezo density or fitted pressure-current curves.", "Anchor Ca response and channel-amplification fields.", "https://www.nature.com/articles/s41467-022-28040-1"),
        LiteratureBoundaryRow("Matsushita_2024_PNAS_TRPC6", 2024, "PNAS", "TRPC6 mechanosensitive candidate", "TRPC6 is a plausible mammalian-brain ultrasound neuromodulation channel.", "DN-specific cell-type channel calibration.", "Anchor TRPC6 parameter block, not values.", "https://www.pnas.org/doi/10.1073/pnas.2404877121"),
        LiteratureBoundaryRow("Zhu_2023_Piezo1", 2023, "PNAS", "Piezo1 mechanosensitive candidate", "Piezo1 supports an ultrasound-sensitive mechanotransduction hypothesis.", "DN-specific Piezo1 pressure-to-current parameters.", "Anchor Piezo1 parameter block, not values.", "https://www.pnas.org/"),
        LiteratureBoundaryRow("BabelBrain_kWave_OpenLIFU", 2021, "software/toolchain", "skull-aware acoustic planning", "Acoustic and thermal simulation route for local DN dose.", "A completed project-specific skull/DN field map.", "Anchor acoustic and safety data-pack fields.", "https://github.com/ProteusMRIgHIFU/BabelBrain"),
        LiteratureBoundaryRow("Braun_2024_auditory_confound", 2024, "confound evidence", "auditory/somatosensory control", "Auditory and indirect sensory confounds must be controlled.", "DN-specific direct neural mechanism.", "Anchor sham/auditory/off-target controls.", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11349300/"),
        LiteratureBoundaryRow("Kosnoff_2026_NatCommun", 2026, "Nature Communications", "human subthreshold specificity", "Human tFUS may act as spatially specific subthreshold modulation and needs careful controls.", "Therapeutic efficacy or direct activation without controls.", "Anchor healthy-cost and specificity controls.", "https://www.nature.com/articles/s41467-026-69853-8"),
        LiteratureBoundaryRow("DN_DBS_target_anchor", 2026, "clinical/network target anchor", "DN intervention plausibility", "DN can be a rational network intervention target.", "TUS efficacy or ultrasound mechanism.", "Anchor target rationale only.", "https://pubmed.ncbi.nlm.nih.gov/41204790/"),
    ]


def template_fieldnames(fields: list[DataPackField], template_file: str) -> list[str]:
    return [field.field_name for field in fields if field.template_file == template_file]


def build_empty_template_status(fields: list[DataPackField], output_dir: Path) -> list[EmptyTemplateStatusRow]:
    status: list[EmptyTemplateStatusRow] = []
    for template in sorted({field.template_file for field in fields}):
        block = next(field.block for field in fields if field.template_file == template)
        path = output_dir / template
        write_csv(path, [], fieldnames=template_fieldnames(fields, template))
        status.append(
            EmptyTemplateStatusRow(
                template_file=template,
                block=block,
                row_count=0,
                intentionally_empty=True,
                reason="Template only; real data must be supplied externally before gates can pass.",
            )
        )
    return status


def build_priority_doc(summary: dict[str, Any], manifest: list[DataPackManifestRow], literature: list[LiteratureBoundaryRow]) -> str:
    manifest_rows = "\n".join(
        f"| {row.priority} | {row.block} | {row.required_for_gate} | {row.current_dn49_gate_status} | {row.real_data_source_options} |"
        for row in manifest
    )
    lit_rows = "\n".join(
        f"| {row.anchor_id} | {row.mechanism_layer} | {row.supports} | {row.does_not_support} |"
        for row in literature
    )
    return f"""# DN50 真实输入数据包采集优先级

Generated UTC: `{summary['generated_at_utc']}`

## 1. 总结

DN50 不运行网络、不生成 synthetic evidence、不宣称机制通过。它只把 DN49 的 blocked gates 转换成可填写的真实输入数据包模板。

- template_count: `{summary['template_count']}`
- manifest_block_count: `{summary['manifest_block_count']}`
- intentionally_empty_templates: `{summary['intentionally_empty_template_count']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

当前结论：真实机制缺口已经从“模型怎么调”转为“哪些真实/高保真数据必须进入”。

## 2. 采集优先级

| priority | block | gate | current DN49 status | allowed real sources |
| ---: | --- | --- | --- | --- |
{manifest_rows}

优先级解释：

- Priority 1：没有这些数据，任何 pressure-dependent 或 specificity 结论都不能写。
- Priority 2：决定超声如何进入 DN_E/DN_I_local/DN_I_NO 的核心机制层。
- Priority 3：约束网络结构和分型解释，防止 DN_I_local / DN_I_NO 再次混写。

## 3. 文献证据边界

| anchor | layer | supports | does not support |
| --- | --- | --- | --- |
{lit_rows}

## 4. 下一步

下一轮应优先填充真实或 validated high-fidelity rows，然后按顺序重跑 DN45/DN46、DN47、DN42/DN48、DN43、DN49。只有 DN49 变为 pass 后，才允许更新 DN44 并考虑真实机制网络重跑。
"""


def build_summary(
    fields: list[DataPackField],
    manifest: list[DataPackManifestRow],
    empty_status: list[EmptyTemplateStatusRow],
    literature: list[LiteratureBoundaryRow],
    *,
    seed: int,
    dn49_summary: dict[str, Any],
) -> dict[str, Any]:
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real-input data-pack template only; no network rerun, no mechanism pass, no treatment claim",
        "template_count": len({field.template_file for field in fields}),
        "field_count": len(fields),
        "manifest_block_count": len(manifest),
        "literature_boundary_count": len(literature),
        "intentionally_empty_template_count": sum(1 for row in empty_status if row.intentionally_empty),
        "all_templates_intentionally_empty": all(row.intentionally_empty and row.row_count == 0 for row in empty_status),
        "allowed_real_provenance_values": list(ALLOWED_REAL_PROVENANCE),
        "dn49_ready_before_dn50": dn49_summary.get("ready_for_real_biophysical_network_rerun", False),
        "ready_for_real_biophysical_network_rerun": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "synthetic_rows_counted_as_real_evidence": False,
        "next_required_action": [
            "Fill acoustic and safety templates with skull-aware or measured data.",
            "Fill TRPC6/Piezo channel templates with DN-specific experimental_fit or validated_high_fidelity_model rows.",
            "Fill cell-type response templates for DN_E, DN_I_local, and DN_I_NO with controls and heldout splits.",
            "Fill subtype/loop templates with literature-curated, tracing, anatomical, or atlas evidence.",
            "Fill confound/healthy-cost controls before rerunning DN49.",
        ],
    }


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = build_data_pack_fields()
    dn49_summary = read_json(DN49_SUMMARY)
    dn49_gate_rows = read_csv(DN49_GATE_TABLE)
    manifest = build_manifest(fields, dn49_gate_rows)
    literature = build_literature_boundaries()
    empty_status = build_empty_template_status(fields, output_dir)
    summary = build_summary(fields, manifest, empty_status, literature, seed=seed, dn49_summary=dn49_summary)
    outputs = {
        "data_pack_schema": write_csv(output_dir / "real_input_data_pack_schema.csv", [asdict(row) for row in fields]),
        "manifest": write_csv(output_dir / "real_input_data_pack_manifest.csv", [asdict(row) for row in manifest]),
        "empty_template_status": write_csv(output_dir / "empty_template_status.csv", [asdict(row) for row in empty_status]),
        "literature_boundaries": write_csv(output_dir / "literature_evidence_boundaries.csv", [asdict(row) for row in literature]),
        "summary": str(output_dir / "dn50_real_input_data_pack_template_summary.json"),
        "priority_doc": str(output_dir / "data_acquisition_priority_zh.md"),
        "boundary": str(output_dir / "dn50_real_input_data_pack_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["priority_doc"]).write_text(build_priority_doc(summary, manifest, literature), encoding="utf-8")
    Path(outputs["boundary"]).write_text(
        f"""# DN50 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN50 只生成真实输入数据包模板，不运行网络。
- 所有 templates 默认空行，不能被解释为真实证据。
- synthetic rows 只能用于软件路径测试，不能计入真实机制。
- 文献锚点只支持机制层级和字段设计，不能替代 DN 特异参数。
- 当前 `ready_for_real_biophysical_network_rerun = false`，`mechanism_calibrated_accepted_count = 0`。
""",
        encoding="utf-8",
    )
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_files": {
                "dn49_summary": str(DN49_SUMMARY),
                "dn49_gate_table": str(DN49_GATE_TABLE),
            },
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
