#!/usr/bin/env python3
"""DN58 real-trajectory data-pack template and exporter contract.

DN58 freezes the minimum CSV contract for future real-biophysical trajectory
exports consumed by DN57. It creates an empty `real_trajectory_input.csv`
template, a field/unit/provenance contract, paired-condition requirements, and
an optional compliance audit for externally supplied trajectory rows. It does
not run the DN network, does not score accepted windows, and does not create
synthetic evidence.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "58_dn_direct_tus_real_trajectory_pack_contract"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 580001

DN56_RUN = PROJECT_ROOT / "paper_results" / "56_dn_direct_tus_real_biophysical_network_rerun_protocol" / "run.py"
DN56_SCHEMA = (
    PROJECT_ROOT
    / "paper_results"
    / "56_dn_direct_tus_real_biophysical_network_rerun_protocol"
    / "dn56_required_trajectory_schema.csv"
)
DN57_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "57_dn_direct_tus_real_trajectory_gate_scorer"
    / "dn57_real_trajectory_gate_scorer_summary.json"
)

REQUIRED_CONDITIONS = ("SCA+TUS", "SCA+sham", "Normal+TUS", "Normal+sham")
CONTROL_CONDITIONS = ("sham", "auditory", "somatosensory", "offtarget")
REQUIRED_CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")
ALLOWED_REAL_PROVENANCE = ("experimental_fit", "validated_high_fidelity_model", "real_biophysical_network_rerun")
PROXY_MARKERS = ("synthetic", "demo", "proxy", "surrogate", "software_path")
REQUIRED_EXTRA_FIELDS = (
    "provenance_type",
    "source_type",
    "paired_seed_group",
    "parameter_set_id",
    "split",
    "exporter_id",
    "trajectory_hash",
    "sampling_window",
    "time_window_start_ms",
    "time_window_end_ms",
    "source_url_or_doi",
)


@dataclass(frozen=True)
class TrajectoryFieldContractRow:
    field: str
    unit: str
    required: bool
    source_layer: str
    allowed_values_or_range: str
    exporter_rule: str
    paired_seed_rule: str
    provenance_requirement: str
    rejection_if_missing_or_invalid: str
    dn57_consumer_role: str


@dataclass(frozen=True)
class PairedConditionRequirementRow:
    condition: str
    network_state: str
    required_cell_types: str
    required_per_parameter_set: bool
    seed_rule: str
    comparator_role: str
    rejection_if_missing: str


@dataclass(frozen=True)
class ExporterContractRow:
    requirement_id: str
    requirement: str
    pass_rule: str
    rejection_if_failed: str
    rationale: str


@dataclass(frozen=True)
class ComplianceAuditRow:
    audit_id: str
    pass_status: bool
    observed: str
    expected: str
    rejection_reason: str
    repair_action: str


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


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def _float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def _has_proxy_marker(values: Iterable[str]) -> bool:
    joined = ";".join(str(value).lower() for value in values)
    return any(marker in joined for marker in PROXY_MARKERS)


def load_dn56_schema(path: Path = DN56_SCHEMA) -> list[dict[str, Any]]:
    rows = read_csv(path)
    if rows:
        return rows
    dn56 = _load_module(DN56_RUN, "dn56_for_dn58")
    return [asdict(row) for row in dn56.build_trajectory_schema()]


def _range_for_field(field: str) -> str:
    if field == "condition":
        return ";".join(REQUIRED_CONDITIONS + CONTROL_CONDITIONS)
    if field == "network_state":
        return "SCA;Normal"
    if field == "cell_type":
        return ";".join(REQUIRED_CELL_TYPES)
    if field == "provenance_type":
        return ";".join(ALLOWED_REAL_PROVENANCE)
    if field == "source_type":
        return ";".join(ALLOWED_REAL_PROVENANCE)
    if field == "split":
        return "train;heldout"
    if field.endswith("_hz") or field in {"carrier_frequency_hz", "prf_hz"}:
        return "numeric_nonnegative"
    if field.endswith("_kpa") or field.endswith("_pA") or field.endswith("_ms"):
        return "numeric_finite"
    if field in {"duty_cycle", "mechanical_index", "temperature_rise_c", "normal_tus_healthy_cost_score", "offtarget_score"}:
        return "numeric_finite"
    if field in {"dn_e_burstiness", "dn_e_dn_i_local_balance", "dn_i_no_feedback_risk", "ca_proxy_or_concentration"}:
        return "numeric_finite_or_declared_unit_value"
    return "nonempty"


def build_field_contract(schema_rows: list[dict[str, Any]]) -> list[TrajectoryFieldContractRow]:
    fields: list[TrajectoryFieldContractRow] = []
    for row in schema_rows:
        field = row["field"]
        fields.append(
            TrajectoryFieldContractRow(
                field=field,
                unit=row.get("unit", ""),
                required=str(row.get("required", "")).lower() == "true",
                source_layer=row.get("population_or_layer", ""),
                allowed_values_or_range=_range_for_field(field),
                exporter_rule="Export one row per condition x cell_type x parameter_set_id x paired_seed_group.",
                paired_seed_rule="Values must be paired within the same seed and parameter_set_id across SCA+TUS/SCA+sham/Normal+TUS/Normal+sham.",
                provenance_requirement=row.get("provenance_requirement", ""),
                rejection_if_missing_or_invalid=f"missing_or_invalid_{field}",
                dn57_consumer_role="required by DN57 trajectory input audit or full-gate scoring",
            )
        )
    extra_specs = {
        "provenance_type": ("category", "trajectory provenance", "DN57 requires real or validated provenance."),
        "source_type": ("category", "source provenance", "DN57 excludes synthetic/proxy/source markers."),
        "paired_seed_group": ("id", "paired seed grouping", "Ensures four-condition matched seed comparison."),
        "parameter_set_id": ("id", "parameter grouping", "Ensures pressure/PRF/duty/duration are paired."),
        "split": ("train/heldout", "validation split", "Prevents using scoring rows as fitting rows without declaration."),
        "exporter_id": ("text", "export tool identity", "Makes the upstream runner traceable."),
        "trajectory_hash": ("hash", "reproducibility hash", "Supports exact trajectory replay and regression."),
        "sampling_window": ("label", "pre/stim/post", "Locks the analyzed window before scoring."),
        "time_window_start_ms": ("ms", "window start", "Defines scoring interval start."),
        "time_window_end_ms": ("ms", "window end", "Defines scoring interval end."),
        "source_url_or_doi": ("text", "source citation/path", "Keeps provenance auditable."),
    }
    existing = {row.field for row in fields}
    for field, (unit, source_layer, role) in extra_specs.items():
        if field in existing:
            continue
        fields.append(
            TrajectoryFieldContractRow(
                field=field,
                unit=unit,
                required=True,
                source_layer=source_layer,
                allowed_values_or_range=_range_for_field(field),
                exporter_rule="Must be exported by the real-biophysical runner, not filled post hoc.",
                paired_seed_rule="Same paired_seed_group and parameter_set_id across required conditions.",
                provenance_requirement="experimental_fit;validated_high_fidelity_model;real_biophysical_network_rerun",
                rejection_if_missing_or_invalid=f"missing_or_invalid_{field}",
                dn57_consumer_role=role,
            )
        )
    return fields


def build_paired_condition_manifest() -> list[PairedConditionRequirementRow]:
    rows: list[PairedConditionRequirementRow] = []
    roles = {
        "SCA+TUS": "test whether DN_E moves from SCA abnormal state toward Normal under TUS",
        "SCA+sham": "paired abnormal baseline for TUS comparison",
        "Normal+TUS": "healthy-cost control under same TUS parameters",
        "Normal+sham": "healthy reference for toward-normal score",
        "sham": "stimulation-procedure control",
        "auditory": "auditory confound control",
        "somatosensory": "somatosensory confound control",
        "offtarget": "PC/off-target exposure control",
    }
    for condition in REQUIRED_CONDITIONS + CONTROL_CONDITIONS:
        network_state = "SCA" if condition.startswith("SCA") else "Normal/control"
        rows.append(
            PairedConditionRequirementRow(
                condition=condition,
                network_state=network_state,
                required_cell_types=";".join(REQUIRED_CELL_TYPES),
                required_per_parameter_set=condition in REQUIRED_CONDITIONS,
                seed_rule="same seed and paired_seed_group for every required condition in a parameter_set_id",
                comparator_role=roles[condition],
                rejection_if_missing=f"missing_condition_{condition}",
            )
        )
    return rows


def build_exporter_contract() -> list[ExporterContractRow]:
    return [
        ExporterContractRow("one_row_per_cell_condition", "Export one row per condition x cell_type x parameter_set_id x paired_seed_group.", "no duplicate condition/cell rows within a paired group", "duplicate_or_missing_rows", "DN57 scoring assumes separated DN_E/DN_I_local/DN_I_NO trajectories."),
        ExporterContractRow("four_condition_pairing", "Every required parameter_set_id must include SCA+TUS, SCA+sham, Normal+TUS, Normal+sham.", "all four required conditions present", "missing_required_condition", "Toward-normal and healthy-cost gates require paired comparisons."),
        ExporterContractRow("three_celltype_pairing", "Every required condition must include DN_E, DN_I_local, DN_I_NO.", "all three cell types present", "missing_required_cell_type", "Aggregated DN_I is not biologically acceptable for this model."),
        ExporterContractRow("same_seed_rule", "All rows in a parameter_set_id x paired_seed_group must use the same seed.", "unique seed count equals one", "unpaired_seed_group", "Prevents stochastic resampling from masquerading as TUS response."),
        ExporterContractRow("same_parameter_rule", "All rows in a parameter_set_id must share pressure, PRF, duty, duration, and carrier frequency.", "parameter tuple is constant", "unpaired_parameter_tuple", "Prevents comparing different TUS protocols as paired conditions."),
        ExporterContractRow("real_provenance_only", "provenance_type and source_type must be real or validated high-fidelity.", "no proxy/synthetic/surrogate/software_path values", "invalid_provenance", "DN57 must not score proxy rows as real mechanism evidence."),
        ExporterContractRow("declared_windows", "Rows must declare sampling_window and time_window_start/end_ms.", "pre/stim/post window is declared and finite", "missing_window_definition", "Burstiness and rebound gates depend on locked windows."),
        ExporterContractRow("hash_reproducibility", "Rows must include trajectory_hash from the exported spike/current trajectory.", "hash is nonempty", "missing_trajectory_hash", "Allows exact rerun and regression audit."),
        ExporterContractRow("unit_consistency", "Units must match DN56 field contract.", "field units are those declared by DN58", "unit_mismatch", "Prevents hidden unit conversion errors."),
        ExporterContractRow("no_treatment_claim", "Exporter metadata must not label rows as therapy, cure, recovery, or clinical efficacy.", "construction/mechanism labels only", "therapeutic_claim_in_export", "DN58 is a data contract, not a clinical claim."),
    ]


def template_header(field_contract: list[TrajectoryFieldContractRow]) -> list[str]:
    return [row.field for row in field_contract]


def _parameter_tuple(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(row.get("local_pressure_kpa", "")),
        str(row.get("carrier_frequency_hz", "")),
        str(row.get("prf_hz", "")),
        str(row.get("duty_cycle", "")),
        str(row.get("sonication_duration_ms", "")),
    )


def _group_key(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row.get("parameter_set_id", "")), str(row.get("paired_seed_group", "")))


def _numeric_fields(field_contract: list[TrajectoryFieldContractRow]) -> set[str]:
    numeric_tokens = ("numeric", "kPa", "Hz", "ms", "pA", "degC", "fraction", "unitless", "MI")
    return {
        row.field
        for row in field_contract
        if any(token in row.unit or token in row.allowed_values_or_range for token in numeric_tokens)
        and row.field not in {"seed"}
    }


def audit_trajectory_pack(rows: list[dict[str, Any]], field_contract: list[TrajectoryFieldContractRow]) -> list[ComplianceAuditRow]:
    required_fields = [row.field for row in field_contract if row.required]
    observed_fields = set(rows[0]) if rows else set()
    missing_fields = sorted(set(required_fields) - observed_fields)
    conditions = {str(row.get("condition", "")) for row in rows}
    cell_types = {str(row.get("cell_type", "")) for row in rows}
    provenance_values = {
        str(row.get("provenance_type", "")).strip()
        for row in rows
        if str(row.get("provenance_type", "")).strip()
    }
    source_values = {
        str(row.get("source_type", "")).strip()
        for row in rows
        if str(row.get("source_type", "")).strip()
    }
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(_group_key(row), []).append(row)
    complete_groups = 0
    seed_failures = 0
    parameter_failures = 0
    duplicate_failures = 0
    for key, group_rows in groups.items():
        if not all(key):
            continue
        group_conditions = {str(row.get("condition", "")) for row in group_rows}
        group_cell_types = {str(row.get("cell_type", "")) for row in group_rows if row.get("condition") in REQUIRED_CONDITIONS}
        seeds = {str(row.get("seed", "")) for row in group_rows}
        parameter_tuples = {_parameter_tuple(row) for row in group_rows}
        row_keys = {(row.get("condition"), row.get("cell_type")) for row in group_rows}
        if len(row_keys) != len(group_rows):
            duplicate_failures += 1
        if len(seeds) != 1:
            seed_failures += 1
        if len(parameter_tuples) != 1:
            parameter_failures += 1
        if set(REQUIRED_CONDITIONS) <= group_conditions and set(REQUIRED_CELL_TYPES) <= group_cell_types:
            complete_groups += 1
    numeric_failures: list[str] = []
    for field in sorted(_numeric_fields(field_contract)):
        if field not in observed_fields:
            continue
        for row in rows:
            value = row.get(field, "")
            if str(value).strip() and math.isnan(_float(value)):
                numeric_failures.append(field)
                break
    proxy_detected = _has_proxy_marker(provenance_values | source_values)
    real_provenance = bool(rows) and bool(provenance_values) and provenance_values <= set(ALLOWED_REAL_PROVENANCE)
    source_real = bool(rows) and bool(source_values) and source_values <= set(ALLOWED_REAL_PROVENANCE)
    audits = [
        ComplianceAuditRow("row_count", bool(rows), str(len(rows)), ">0", "" if rows else "empty_or_missing_trajectory_rows", "Export real trajectory rows before DN57 scoring."),
        ComplianceAuditRow("required_fields", bool(rows) and not missing_fields, ";".join(sorted(observed_fields)), ";".join(required_fields), "" if rows and not missing_fields else "missing_fields:" + "|".join(missing_fields), "Use DN58 real_trajectory_input_template.csv header."),
        ComplianceAuditRow("four_required_conditions", set(REQUIRED_CONDITIONS) <= conditions, ";".join(sorted(conditions)), ";".join(REQUIRED_CONDITIONS), "" if set(REQUIRED_CONDITIONS) <= conditions else "missing_conditions:" + "|".join(sorted(set(REQUIRED_CONDITIONS) - conditions)), "Export SCA+TUS, SCA+sham, Normal+TUS, and Normal+sham."),
        ComplianceAuditRow("three_dn_cell_types", set(REQUIRED_CELL_TYPES) <= cell_types and "DN_I" not in cell_types, ";".join(sorted(cell_types)), ";".join(REQUIRED_CELL_TYPES), "" if set(REQUIRED_CELL_TYPES) <= cell_types and "DN_I" not in cell_types else "missing_or_aggregated_cell_type", "Export DN_E, DN_I_local, and DN_I_NO separately."),
        ComplianceAuditRow("paired_group_complete", complete_groups > 0, str(complete_groups), ">=1 complete parameter_set_id x paired_seed_group", "" if complete_groups > 0 else "no_complete_paired_group", "Use one parameter_set_id and paired_seed_group across required conditions."),
        ComplianceAuditRow("same_seed_within_group", bool(groups) and seed_failures == 0, str(seed_failures), "0 seed failures", "" if bool(groups) and seed_failures == 0 else "unpaired_seed_group", "Keep the same seed within each paired group."),
        ComplianceAuditRow("same_parameter_within_group", bool(groups) and parameter_failures == 0, str(parameter_failures), "0 parameter failures", "" if bool(groups) and parameter_failures == 0 else "unpaired_parameter_tuple", "Keep pressure/carrier/PRF/duty/duration identical within each paired group."),
        ComplianceAuditRow("no_duplicate_condition_cell_rows", bool(groups) and duplicate_failures == 0, str(duplicate_failures), "0 duplicate failures", "" if bool(groups) and duplicate_failures == 0 else "duplicate_condition_cell_rows", "Export one row per condition/cell type in each paired group."),
        ComplianceAuditRow("real_provenance_type", real_provenance, ";".join(sorted(provenance_values)) or "missing", ";".join(ALLOWED_REAL_PROVENANCE), "" if real_provenance else "invalid_or_missing_provenance_type", "Use only experimental_fit, validated_high_fidelity_model, or real_biophysical_network_rerun."),
        ComplianceAuditRow("real_source_type", source_real, ";".join(sorted(source_values)) or "missing", ";".join(ALLOWED_REAL_PROVENANCE), "" if source_real else "invalid_or_missing_source_type", "Use only real or validated source_type values."),
        ComplianceAuditRow("proxy_marker_exclusion", not proxy_detected, ";".join(sorted(provenance_values | source_values)) or "missing", "no synthetic/demo/proxy/surrogate/software_path", "" if not proxy_detected else "proxy_marker_detected", "Remove synthetic/proxy/surrogate/software-path rows."),
        ComplianceAuditRow("numeric_fields_parse", not numeric_failures, "|".join(sorted(set(numeric_failures))) or "all_numeric_fields_parse", "all numeric fields finite when present", "" if not numeric_failures else "non_numeric_fields:" + "|".join(sorted(set(numeric_failures))), "Fix units or numeric values before DN57 scoring."),
    ]
    return audits


def build_summary(
    audits: list[ComplianceAuditRow],
    field_contract: list[TrajectoryFieldContractRow],
    paired_manifest: list[PairedConditionRequirementRow],
    exporter_contract: list[ExporterContractRow],
    rows: list[dict[str, Any]],
    *,
    seed: int,
    source_paths: dict[str, str],
) -> dict[str, Any]:
    pass_all = all(row.pass_status for row in audits)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real trajectory data-pack contract only; no network run, no DN57 scoring, no accepted windows",
        "source_paths": source_paths,
        "trajectory_template_field_count": len(field_contract),
        "paired_condition_requirement_count": len(paired_manifest),
        "exporter_requirement_count": len(exporter_contract),
        "input_row_count": len(rows),
        "trajectory_pack_compliance_pass_all": pass_all,
        "compliance_audit_count": len(audits),
        "compliance_pass_count": sum(1 for row in audits if row.pass_status),
        "compliance_blocked_count": sum(1 for row in audits if not row.pass_status),
        "blocked_audits": [row.audit_id for row in audits if not row.pass_status],
        "ready_for_dn57_scoring": pass_all,
        "dn57_scoring_invoked": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "synthetic_proxy_can_satisfy_contract": False,
        "next_required_action": (
            "Fill real_trajectory_input_template.csv with externally generated real trajectories and rerun DN58."
            if not pass_all
            else "Trajectory pack is contract-compliant; next step is DN57 scoring under DN56 readiness."
        ),
    }


def build_report_zh(summary: dict[str, Any], audits: list[ComplianceAuditRow], exporter_contract: list[ExporterContractRow]) -> str:
    audit_table = "\n".join(
        f"| {row.audit_id} | {row.pass_status} | {row.observed} | {row.rejection_reason or 'pass'} |"
        for row in audits
    )
    exporter_table = "\n".join(
        f"| {row.requirement_id} | {row.pass_rule} | {row.rejection_if_failed} |"
        for row in exporter_contract
    )
    return f"""# DN58：真实轨迹最小数据包模板与导出器契约

Generated UTC: `{summary['generated_at_utc']}`

## 1. 当前结论

DN58 定义 DN57 所需的 `real_trajectory_input.csv` 最小字段、单位、paired seed 规则、四条件对照、三类 DN 细胞分型和 provenance 规则。它不运行网络、不调用 DN57、不产生 accepted window。

- trajectory_pack_compliance_pass_all: `{summary['trajectory_pack_compliance_pass_all']}`
- ready_for_dn57_scoring: `{summary['ready_for_dn57_scoring']}`
- dn57_scoring_invoked: `{summary['dn57_scoring_invoked']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. 合规审计

| audit | pass | observed | rejection |
| --- | --- | --- | --- |
{audit_table}

## 3. 导出器硬约束

| requirement | pass rule | rejection |
| --- | --- | --- |
{exporter_table}

## 4. 边界

DN58 只回答“一个真实轨迹 CSV 是否具备进入 DN57 的最低合同条件”。即使未来 DN58 合规通过，也只表示可以进入 DN57 scoring；不能表示真实机制已完成、DN direct TUS 已经双向调控成功，或具有治疗有效性。"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN58 边界

Generated UTC: `{summary['generated_at_utc']}`

- DN58 是真实轨迹数据包契约，不是网络 runner。
- DN58 不调用 DN57 scoring。
- 当前 `trajectory_pack_compliance_pass_all = {summary['trajectory_pack_compliance_pass_all']}`。
- 当前 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`。
- `real_trajectory_input_template.csv` 默认为空模板，不是证据。
- synthetic、demo、proxy、surrogate、software_path provenance 不能满足 DN58。
- 必须同时具备 `SCA+TUS / SCA+sham / Normal+TUS / Normal+sham`，且每个 required condition 都包含 `DN_E / DN_I_local / DN_I_NO`。
- paired seed 和 parameter_set_id 必须一致；平均 DN_E firing rate 下降仍不能单独构成有效抑制。"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    trajectory_input: Path | None = None,
    dn56_schema: Path = DN56_SCHEMA,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    schema_rows = load_dn56_schema(Path(dn56_schema))
    field_contract = build_field_contract(schema_rows)
    paired_manifest = build_paired_condition_manifest()
    exporter_contract = build_exporter_contract()
    template_path = output_dir / "real_trajectory_input_template.csv"
    write_csv(template_path, [], fieldnames=template_header(field_contract))
    input_path = Path(trajectory_input) if trajectory_input is not None else template_path
    rows = read_csv(input_path)
    audits = audit_trajectory_pack(rows, field_contract)
    source_paths = {
        "dn56_schema": str(dn56_schema),
        "dn57_summary": str(DN57_SUMMARY),
        "trajectory_input": str(input_path),
        "template": str(template_path),
    }
    summary = build_summary(
        audits,
        field_contract,
        paired_manifest,
        exporter_contract,
        rows,
        seed=seed,
        source_paths=source_paths,
    )
    outputs = {
        "trajectory_template": str(template_path),
        "field_contract": write_csv(output_dir / "dn58_real_trajectory_field_contract.csv", [asdict(row) for row in field_contract]),
        "paired_condition_manifest": write_csv(output_dir / "dn58_paired_condition_manifest.csv", [asdict(row) for row in paired_manifest]),
        "exporter_contract": write_csv(output_dir / "dn58_exporter_contract.csv", [asdict(row) for row in exporter_contract]),
        "compliance_audit": write_csv(output_dir / "dn58_trajectory_pack_compliance_audit.csv", [asdict(row) for row in audits]),
        "summary": str(output_dir / "dn58_real_trajectory_pack_contract_summary.json"),
        "report": str(output_dir / "dn58_real_trajectory_pack_contract_report_zh.md"),
        "boundary": str(output_dir / "dn58_real_trajectory_pack_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, audits, exporter_contract), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_paths": source_paths,
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--trajectory-input", type=Path, default=None)
    parser.add_argument("--dn56-schema", type=Path, default=DN56_SCHEMA)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        trajectory_input=args.trajectory_input,
        dn56_schema=args.dn56_schema,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
