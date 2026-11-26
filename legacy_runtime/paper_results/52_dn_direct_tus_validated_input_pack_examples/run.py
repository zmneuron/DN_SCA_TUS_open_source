#!/usr/bin/env python3
"""DN52 software-path example pack and real-data requirements checklist.

DN52 creates a clearly isolated example data pack for CI/teaching.  The example
rows are never counted as real evidence and do not modify the DN50 empty
templates.  A separate checklist states what real experiments or validated
high-fidelity models must provide for each evidence block.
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


MODULE_NAME = "52_dn_direct_tus_validated_input_pack_examples"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 520001

DN50_DIR = PROJECT_ROOT / "paper_results" / "50_dn_direct_tus_real_input_data_pack_template"
DN51_RUN = PROJECT_ROOT / "paper_results" / "51_dn_direct_tus_real_input_pack_ingest_dryrun" / "run.py"


@dataclass(frozen=True)
class ExamplePackFileRow:
    block: str
    template_file: str
    example_file: str
    row_count: int
    source_type_values: str
    evidence_level: str
    real_evidence_allowed: bool
    intended_use: str


@dataclass(frozen=True)
class RealDataRequirementRow:
    block: str
    required_data: str
    acceptable_real_source: str
    minimum_controls: str
    downstream_gate: str
    literature_anchor: str
    evidence_boundary: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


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


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    write_csv(path, rows, fieldnames=list(rows[0].keys()))


def _acoustic() -> dict[str, Any]:
    return {
        "source_type": "synthetic_demo",
        "acoustic_solver": "software_path_example",
        "subject_or_atlas_id": "software_path_atlas",
        "voxel_spacing_mm": "0.5,0.5,0.5",
        "carrier_frequency_hz": 500000,
        "pressure_map_path": "software_path_pressure_map.npz",
        "pressure_unit": "kPa",
        "dn_mask_path": "software_path_dn_mask.nii.gz",
        "pc_offtarget_mask_path": "software_path_pc_mask.nii.gz",
        "dn_mean_pressure_kpa": 100,
        "dn_p95_pressure_kpa": 130,
        "pc_offtarget_ratio": 0.08,
        "skull_model_present": "true",
        "tissue_property_source": "software_path_tissue_table",
    }


def _safety() -> dict[str, Any]:
    return {
        "source_type": "synthetic_demo",
        "temperature_rise_c": 0.2,
        "max_temperature_rise_c": 1.0,
        "mechanical_index": 0.3,
        "max_mechanical_index": 1.9,
        "thermal_index": 0.2,
        "max_thermal_index": 1.0,
        "derated_intensity_w_cm2": 0.5,
        "cavitation_risk": "low",
        "exposure_duration_ms": 500,
        "safety_threshold_source": "software_path_threshold",
    }


def _channel_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for channel in ("TRPC6", "Piezo1"):
        for cell_type in ("DN_E", "DN_I_local", "DN_I_NO"):
            rows.append(
                {
                    "channel": channel,
                    "cell_type": cell_type,
                    "provenance_type": "synthetic_complete",
                    "channel_density_s_per_m2": 0.05,
                    "channel_density_unit": "S/m2",
                    "membrane_area_um2": 1000,
                    "membrane_area_unit": "um2",
                    "reversal_potential_mV": 0,
                    "reversal_potential_unit": "mV",
                    "ca_permeability_fraction": 0.25,
                    "pressure_half_activation_kpa": 80,
                    "pressure_slope_kpa": 20,
                    "pressure_unit": "kPa",
                    "max_open_probability": 0.8,
                    "activation_tau_ms": 4,
                    "inactivation_tau_ms": 80,
                    "tau_unit": "ms",
                    "fit_uncertainty": 0.1,
                    "valid_pressure_min_kpa": 25,
                    "valid_pressure_max_kpa": 150,
                    "current_output_unit": "pA",
                    "source_url_or_doi": "software_path_example",
                    "species_or_model": "software_path_model",
                }
            )
    return rows


def _response_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for cell_type, sign in (("DN_E", -1.0), ("DN_I_local", 1.0), ("DN_I_NO", 0.5)):
        for idx, pressure in enumerate([50, 75, 100, 125, 150, 175]):
            for split in ("train", "heldout"):
                prf = [300, 700, 1000, 1800, 700, 300][idx]
                duty = [0.1, 0.3, 0.5, 0.9, 0.3, 0.1][idx]
                delta = sign * (0.03 * pressure + 2.0 * duty - 0.0002 * prf)
                rows.append(
                    {
                        "cell_type": cell_type,
                        "network_state": "SCA",
                        "local_pressure_kpa": pressure,
                        "carrier_frequency_hz": 500000,
                        "prf_hz": prf,
                        "duty_cycle": duty,
                        "sonication_duration_ms": 500,
                        "baseline_rate_hz": 60,
                        "stim_rate_hz": 60 + delta,
                        "post_rate_hz": 60 + 0.5 * delta,
                        "delta_rate_hz": delta,
                        "ca_response": abs(delta) * 0.1 + 0.05,
                        "rebound_index": 0.1,
                        "burstiness": 0.4,
                        "sham_matched": "true",
                        "auditory_control_matched": "true",
                        "split": split,
                        "source_type": "synthetic",
                        "experiment_or_model_id": f"software_path_{cell_type}",
                    }
                )
    return rows


def _subtype_rows() -> list[dict[str, Any]]:
    return [
        {
            "population": population,
            "count_or_fraction": fraction,
            "evidence_source": "software_path_example",
            "species_context": "software_path",
            "brain_region_context": "dentate_nucleus",
            "functional_role": role,
            "distinct_parameters": "software_path_distinct",
            "validation_status": "synthetic",
            "source_type": "synthetic",
            "experiment_or_model_id": f"software_path_{population}",
            "confidence_interval": "software_path",
            "evidence_note": "not real evidence",
        }
        for population, fraction, role in (
            ("DN_E", 0.70, "output"),
            ("DN_I_local", 0.15, "local"),
            ("DN_I_NO", 0.15, "feedback"),
        )
    ]


def _loop_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source, target, synapse, negative in (
        ("PC", "DN_E", "GABA_A", "false"),
        ("DN_I_NO", "IO", "GABA_A", "false"),
        ("IO", "PC", "AMPA", "false"),
        ("shuffle_control", "shuffle_control", "identity", "true"),
    ):
        rows.append(
            {
                "source_population": source,
                "target_population": target,
                "connection_probability": 0.5,
                "weight_nS": 1.0,
                "delay_ms": 2.0,
                "synapse_type": synapse,
                "receptor_or_mechanism": synapse,
                "connection_rule": "software_path_microzone",
                "target_compartment": "soma",
                "spatial_rule": "software_path_microzone",
                "evidence_source": "software_path_example",
                "species_context": "software_path",
                "brain_region_context": "cerebellum",
                "source_type": "synthetic",
                "experiment_or_model_id": f"software_path_{source}_{target}",
                "negative_control": negative,
                "validation_status": "synthetic",
                "evidence_note": "not real evidence",
            }
        )
    return rows


def _controls() -> dict[str, Any]:
    return {
        "control_session_id": "software_path_session",
        "condition": "Normal+TUS",
        "sham_matched": "true",
        "auditory_control_matched": "true",
        "somatosensory_control_matched": "true",
        "sound_masking_or_recording": "software_path_recorded",
        "offtarget_stimulation_control": "true",
        "normal_tus_healthy_cost_score": 0.05,
        "dn_e_rate_change_hz": 0.5,
        "dn_e_burstiness_change": 0.0,
        "rebound_change": 0.0,
        "source_type": "synthetic",
        "experiment_or_model_id": "software_path_healthy_cost",
        "evidence_note": "not real evidence",
    }


def build_example_pack(output_dir: Path) -> tuple[Path, list[ExamplePackFileRow]]:
    example_dir = Path(output_dir) / "software_path_example_pack"
    if example_dir.exists():
        shutil.rmtree(example_dir)
    shutil.copytree(DN50_DIR, example_dir)
    rows_by_file = {
        "templates/acoustic_dose_real_input_template.csv": [_acoustic()],
        "templates/safety_real_input_template.csv": [_safety()],
        "templates/channel_fit_parameters_template.csv": _channel_rows(),
        "templates/cell_type_response_template.csv": _response_rows(),
        "templates/subtype_ratio_evidence_template.csv": _subtype_rows(),
        "templates/pc_dn_io_loop_evidence_template.csv": _loop_rows(),
        "templates/confound_healthy_cost_controls_template.csv": [_controls()],
    }
    block_by_file = {
        "templates/acoustic_dose_real_input_template.csv": "acoustic_dose",
        "templates/safety_real_input_template.csv": "safety",
        "templates/channel_fit_parameters_template.csv": "mechanosensitive_channel",
        "templates/cell_type_response_template.csv": "cell_type_response",
        "templates/subtype_ratio_evidence_template.csv": "subtype_ratio",
        "templates/pc_dn_io_loop_evidence_template.csv": "pc_dn_io_loop",
        "templates/confound_healthy_cost_controls_template.csv": "confound_healthy_cost",
    }
    status: list[ExamplePackFileRow] = []
    for rel_path, rows in rows_by_file.items():
        path = example_dir / rel_path
        _write_rows(path, rows)
        source_values = sorted(
            {
                str(row.get("source_type", row.get("provenance_type", ""))).strip()
                for row in rows
                if str(row.get("source_type", row.get("provenance_type", ""))).strip()
            }
        )
        status.append(
            ExamplePackFileRow(
                block=block_by_file[rel_path],
                template_file=rel_path,
                example_file=str(path),
                row_count=len(rows),
                source_type_values=";".join(source_values),
                evidence_level="software_path_example",
                real_evidence_allowed=False,
                intended_use="CI and teaching only; never real mechanism evidence",
            )
        )
    return example_dir, status


def build_requirements() -> list[RealDataRequirementRow]:
    return [
        RealDataRequirementRow("acoustic_dose", "Subject/atlas skull-aware pressure map, DN mask, PC/off-target mask, DN pressure summary.", "skull_aware_simulation;atlas_skull_aware_simulation;experimentally_measured_field", "off-target exposure quantified", "DN45/DN46", "BabelBrain;k-Wave;OpenLIFU", "Dose evidence only; does not prove neural response."),
        RealDataRequirementRow("safety", "Temperature rise, MI, TI, derated intensity, cavitation risk and threshold provenance.", "thermal_simulation;experimentally_measured_temperature;validated_safety_model", "threshold source and exposure duration", "DN45/DN46", "k-Wave heating;BabelBrain thermal", "Safety evidence only; does not prove efficacy."),
        RealDataRequirementRow("mechanosensitive_channel", "DN_E/DN_I_local/DN_I_NO TRPC6/Piezo density, area, Erev, Popen, tau, uncertainty.", "experimental_fit;validated_high_fidelity_model", "pressure range and unit audit", "DN47", "Matsushita 2024;Yoo 2022;Piezo1 anchor", "Candidate channel evidence does not substitute DN-specific fit."),
        RealDataRequirementRow("cell_type_response", "DN_E/DN_I_local/DN_I_NO delta-rate, Ca response, burstiness, rebound over pressure/PRF/duty.", "experimental_fit;validated_high_fidelity_model", "sham, auditory, heldout split", "DN42/DN48", "Yu 2021;Yoo 2022;Zadeh 2024", "Cell response evidence needed before network perturbation."),
        RealDataRequirementRow("subtype_ratio", "DN_E/DN_I_local/DN_I_NO proportions with species and region context.", "literature_curated;experimental_tracing;anatomical_dataset;validated_atlas_model", "confidence intervals and non-aggregation of DN_I subtypes", "DN43", "Sox14;CN microcircuitry;DN review", "Subtype evidence does not prove TUS response."),
        RealDataRequirementRow("pc_dn_io_loop", "PC->DN_E, DN_I_NO->IO, IO->PC canonical edges with receptor, weight, delay, spatial rule.", "literature_curated;experimental_tracing;anatomical_dataset;validated_high_fidelity_model", "negative control edge", "DN43", "CN microcircuitry;olivocerebellar loop", "Loop evidence constrains network only."),
        RealDataRequirementRow("confound_healthy_cost", "Sham, auditory, somatosensory, off-target, Normal+TUS healthy-cost readouts.", "experimental_fit;validated_high_fidelity_model", "paired sessions and control provenance", "DN49", "Braun 2024;Kosnoff 2026", "Specificity controls do not prove treatment efficacy."),
    ]


def build_checklist_doc(summary: dict[str, Any], requirements: list[RealDataRequirementRow]) -> str:
    rows = "\n".join(
        f"| {row.block} | {row.required_data} | {row.acceptable_real_source} | {row.minimum_controls} | {row.downstream_gate} |"
        for row in requirements
    )
    return f"""# DN52 真实数据需求清单

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN52 生成的是 `software_path_example_pack`，仅用于 CI/教学。它不是 DN direct TUS 的真实机制证据。

- example_pack_created: `{summary['example_pack_created']}`
- example_real_evidence_allowed: `{summary['example_real_evidence_allowed']}`
- example_dryrun_software_path_pass: `{summary['example_dryrun_software_path_pass']}`
- example_dryrun_real_pass: `{summary['example_dryrun_real_pass']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. 真实数据需求

| block | required data | acceptable real source | minimum controls | downstream gate |
| --- | --- | --- | --- | --- |
{rows}

## 3. 使用边界

`software_path_example_pack` 可以用于确认字段、CI、教程和 dryrun。它不得覆盖 DN50 空模板，不得写入真实证据目录，不得触发 DN44 网络重跑。
"""


def build_summary(example_rows: list[ExamplePackFileRow], requirements: list[RealDataRequirementRow], dryrun_summary: dict[str, Any], *, seed: int, example_dir: Path) -> dict[str, Any]:
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "software-path examples only; no real evidence, no network rerun, no mechanism pass",
        "example_pack_dir": str(example_dir),
        "example_pack_created": True,
        "example_file_count": len(example_rows),
        "requirements_count": len(requirements),
        "example_real_evidence_allowed": False,
        "example_rows_counted_as_real_evidence": False,
        "example_dryrun_software_path_pass": bool(dryrun_summary.get("all_software_path_gates_pass", False)),
        "example_dryrun_real_pass": bool(dryrun_summary.get("all_real_dryrun_gates_pass", False)),
        "ready_for_real_biophysical_network_rerun": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "next_required_action": [
            "Use software_path_example_pack only for CI/teaching.",
            "Collect real or validated high-fidelity data according to real_data_requirements_checklist_zh.md.",
            "Run DN51 against a real data pack before rerunning DN49.",
        ],
    }


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    example_dir, example_rows = build_example_pack(output_dir)
    requirements = build_requirements()
    dn51 = _load_module(DN51_RUN, "dn51_for_dn52")
    dryrun_payload = dn51.run_experiment(output_dir / "example_pack_dryrun", seed=seed, data_pack_dir=example_dir)
    summary = build_summary(example_rows, requirements, dryrun_payload["summary"], seed=seed, example_dir=example_dir)
    outputs = {
        "example_pack_status": write_csv(output_dir / "software_path_example_pack_status.csv", [asdict(row) for row in example_rows]),
        "real_data_requirements": write_csv(output_dir / "real_data_requirements.csv", [asdict(row) for row in requirements]),
        "summary": str(output_dir / "dn52_validated_input_pack_examples_summary.json"),
        "checklist": str(output_dir / "real_data_requirements_checklist_zh.md"),
        "boundary": str(output_dir / "dn52_validated_input_pack_examples_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["checklist"]).write_text(build_checklist_doc(summary, requirements), encoding="utf-8")
    Path(outputs["boundary"]).write_text(
        f"""# DN52 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN52 只生成 software-path example pack。
- example rows 不得计入真实机制证据。
- example pack 不覆盖 DN50 空模板。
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
            "example_dir": str(example_dir),
            "dn51_example_dryrun_summary": dryrun_payload["outputs"]["summary"],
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
