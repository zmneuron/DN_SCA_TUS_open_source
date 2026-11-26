#!/usr/bin/env python3
"""DN59 real runner output adapter for DN-direct TUS.

DN59 converts externally supplied real-network or validated high-fidelity model
outputs into the DN58 `real_trajectory_input.csv` contract. It performs field
mapping, unit/provenance checks, trajectory hashing, and paired-group integrity
audits. It does not run a network, does not call DN57 scoring, and does not
create accepted windows.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "59_dn_direct_tus_real_runner_output_adapter"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 590001

DN58_RUN = PROJECT_ROOT / "paper_results" / "58_dn_direct_tus_real_trajectory_pack_contract" / "run.py"
DN58_FIELD_CONTRACT = (
    PROJECT_ROOT
    / "paper_results"
    / "58_dn_direct_tus_real_trajectory_pack_contract"
    / "dn58_real_trajectory_field_contract.csv"
)
DN58_TEMPLATE = (
    PROJECT_ROOT
    / "paper_results"
    / "58_dn_direct_tus_real_trajectory_pack_contract"
    / "real_trajectory_input_template.csv"
)
DEFAULT_RAW_INPUT = MODULE_DIR / "real_runner_raw_output.csv"

ALLOWED_REAL_PROVENANCE = {"experimental_fit", "validated_high_fidelity_model", "real_biophysical_network_rerun"}
PROXY_MARKERS = ("synthetic", "demo", "proxy", "surrogate", "software_path")
REQUIRED_CONDITIONS = ("SCA+TUS", "SCA+sham", "Normal+TUS", "Normal+sham")
REQUIRED_CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")

SOURCE_ALIASES = {
    "local_pressure_kpa": ("local_pressure_kpa", "pressure_kpa", "dn_pressure_kpa"),
    "carrier_frequency_hz": ("carrier_frequency_hz", "carrier_hz", "freq_hz"),
    "prf_hz": ("prf_hz", "pulse_repetition_frequency_hz"),
    "duty_cycle": ("duty_cycle", "duty"),
    "sonication_duration_ms": ("sonication_duration_ms", "duration_ms"),
    "dn_e_firing_rate_hz": ("dn_e_firing_rate_hz", "rate_hz", "firing_rate_hz"),
    "dn_i_local_firing_rate_hz": ("dn_i_local_firing_rate_hz", "rate_hz", "firing_rate_hz"),
    "dn_i_no_firing_rate_hz": ("dn_i_no_firing_rate_hz", "rate_hz", "firing_rate_hz"),
    "dn_e_burstiness": ("dn_e_burstiness", "burstiness", "burstiness_index"),
    "dn_e_rebound_peak_hz": ("dn_e_rebound_peak_hz", "rebound_peak_hz"),
    "dn_i_no_feedback_risk": ("dn_i_no_feedback_risk", "feedback_risk", "io_feedback_risk"),
    "ca_proxy_or_concentration": ("ca_proxy_or_concentration", "ca_response", "ca"),
    "trajectory_hash": (
        "trajectory_hash",
        "raw_trajectory_hash",
        "trajectory_sha256",
        "trace_sha256",
        "spike_train_hash",
        "spike_times_hash",
        "voltage_trace_hash",
        "vm_trace_hash",
        "current_trace_hash",
    ),
}

TRACE_PAYLOAD_FIELDS = (
    "spike_times_ms",
    "spike_train",
    "spike_train_json",
    "vm_trace_mv",
    "voltage_trace_mv",
    "current_trace_pa",
    "state_trace_json",
    "trajectory_json",
)
UNIT_CONFIRMATION_FIELDS = ("dn58_units_confirmed", "units_confirmed", "unit_system_confirmed")
NON_UNIT_FIELDS = {
    "run_id",
    "seed",
    "condition",
    "network_state",
    "cell_type",
    "provenance_type",
    "source_type",
    "paired_seed_group",
    "parameter_set_id",
    "split",
    "exporter_id",
    "trajectory_hash",
    "sampling_window",
    "source_url_or_doi",
}
UNIT_SYNONYMS = {
    "kpa": {"kpa", "kilopascal", "kilopascals"},
    "hz": {"hz", "hertz"},
    "ms": {"ms", "millisecond", "milliseconds"},
    "pa": {"pa", "pA".lower(), "picoamp", "picoamps", "picoampere", "picoamperes"},
    "degc": {"degc", "c", "celsius", "degreec", "degree_celsius"},
    "unitless": {"unitless", "dimensionless", "1"},
    "fraction": {"fraction", "unitless", "dimensionless", "1"},
    "index": {"index", "unitless", "dimensionless", "1"},
    "ratio_or_difference": {"ratio_or_difference", "ratio", "difference", "unitless", "dimensionless", "1"},
    "declared": {"declared", "proxy_declared", "concentration_declared"},
}


@dataclass(frozen=True)
class MappingContractRow:
    dn58_field: str
    accepted_raw_fields: str
    required: bool
    default_policy: str
    unit_policy: str
    rejection_if_unmapped: str


@dataclass(frozen=True)
class AdapterAuditRow:
    audit_id: str
    pass_status: bool
    observed: str
    expected: str
    rejection_reason: str
    repair_action: str


@dataclass(frozen=True)
class HashAuditRow:
    run_id: str
    parameter_set_id: str
    paired_seed_group: str
    condition: str
    cell_type: str
    trajectory_hash: str
    hash_source_fields: str
    hash_origin: str
    pass_status: bool
    rejection_reason: str
    reproducibility_role: str


@dataclass(frozen=True)
class PairedGroupAuditRow:
    parameter_set_id: str
    paired_seed_group: str
    row_count: int
    required_condition_count: int
    required_cell_type_count: int
    unique_seed_count: int
    unique_parameter_tuple_count: int
    duplicate_condition_cell_count: int
    pass_status: bool
    rejection_reason: str


@dataclass(frozen=True)
class UnitAuditRow:
    field: str
    expected_unit: str
    observed_unit: str
    unit_source: str
    pass_status: bool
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


def _nonempty(value: Any) -> bool:
    return str(value).strip() != ""


def _has_proxy_marker(values: Iterable[str]) -> bool:
    blob = ";".join(str(value).lower() for value in values)
    return any(marker in blob for marker in PROXY_MARKERS)


def load_dn58_field_contract(path: Path = DN58_FIELD_CONTRACT) -> list[dict[str, Any]]:
    rows = read_csv(path)
    if rows:
        return rows
    dn58 = _load_module(DN58_RUN, "dn58_for_dn59")
    schema = dn58.load_dn56_schema()
    return [asdict(row) for row in dn58.build_field_contract(schema)]


def output_fields(contract_rows: list[dict[str, Any]]) -> list[str]:
    return [row["field"] for row in contract_rows]


def build_mapping_contract(contract_rows: list[dict[str, Any]]) -> list[MappingContractRow]:
    rows: list[MappingContractRow] = []
    for field in output_fields(contract_rows):
        aliases = SOURCE_ALIASES.get(field, (field,))
        if field == "trajectory_hash":
            default_policy = "computed_from_raw_row_if_missing"
        elif field in {"split"}:
            default_policy = "default_heldout_if_missing"
        elif field in {"sampling_window"}:
            default_policy = "default_full_window_if_missing"
        else:
            default_policy = "must_map_from_raw"
        unit = next((row.get("unit", "") for row in contract_rows if row.get("field") == field), "")
        rows.append(
            MappingContractRow(
                dn58_field=field,
                accepted_raw_fields=";".join(aliases),
                required=True,
                default_policy=default_policy,
                unit_policy=f"DN58 unit={unit}; no implicit scaling except exact alias copy",
                rejection_if_unmapped=f"missing_mapping_for_{field}",
            )
        )
    return rows


def _first_value(raw: dict[str, Any], field: str) -> str:
    for alias in SOURCE_ALIASES.get(field, (field,)):
        if alias in raw and _nonempty(raw[alias]):
            return str(raw[alias]).strip()
    return ""


def _cell_specific_zero(raw: dict[str, Any], field: str, value: str) -> str:
    cell_type = str(raw.get("cell_type", ""))
    if field.startswith("dn_e_") and cell_type != "DN_E":
        return "0"
    if field.startswith("dn_i_local_") and cell_type != "DN_I_local":
        return "0"
    if field.startswith("dn_i_no_") and cell_type != "DN_I_NO":
        return "0"
    return value


def _row_payload_hash(row: dict[str, Any], fields: Iterable[str]) -> str:
    payload = "|".join(f"{field}={row.get(field, '')}" for field in fields)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _trace_payload(raw: dict[str, Any]) -> tuple[str, str]:
    payload_parts: list[str] = []
    used_fields: list[str] = []
    for field in TRACE_PAYLOAD_FIELDS:
        value = str(raw.get(field, "")).strip()
        if value:
            payload_parts.append(f"{field}={value}")
            used_fields.append(field)
    return "\n".join(payload_parts), ";".join(used_fields)


def _trajectory_hash(raw: dict[str, Any], out: dict[str, Any]) -> tuple[str, str, str, bool, str]:
    supplied = _first_value(raw, "trajectory_hash")
    if supplied:
        return supplied, "external_runner_supplied_hash", "trajectory_hash/raw_trajectory_hash alias", True, ""
    trace_payload, trace_fields = _trace_payload(raw)
    if trace_payload:
        return hashlib.sha256(trace_payload.encode("utf-8")).hexdigest(), "computed_from_raw_trajectory_payload", trace_fields, True, ""
    metadata_fields = (
        "run_id",
        "seed",
        "condition",
        "network_state",
        "cell_type",
        "parameter_set_id",
        "paired_seed_group",
        "local_pressure_kpa",
        "carrier_frequency_hz",
        "prf_hz",
        "duty_cycle",
        "sonication_duration_ms",
        "time_window_start_ms",
        "time_window_end_ms",
    )
    metadata_hash = _row_payload_hash(out, metadata_fields)[:24]
    return metadata_hash, "metadata_fingerprint_only", ";".join(metadata_fields), False, "missing_external_hash_or_raw_trajectory_payload"


def adapt_rows(raw_rows: list[dict[str, Any]], contract_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[HashAuditRow]]:
    fields = output_fields(contract_rows)
    adapted: list[dict[str, Any]] = []
    hashes: list[HashAuditRow] = []
    for raw in raw_rows:
        out: dict[str, Any] = {}
        for field in fields:
            value = _first_value(raw, field)
            if not value and field == "split":
                value = "heldout"
            if not value and field == "sampling_window":
                value = "full_window"
            if not value and field == "source_url_or_doi":
                value = str(raw.get("source_url_or_doi", raw.get("source_path", ""))).strip()
            if not value and field == "time_window_start_ms":
                value = str(raw.get("window_start_ms", "0")).strip()
            if not value and field == "time_window_end_ms":
                value = str(raw.get("window_end_ms", raw.get("sonication_duration_ms", ""))).strip()
            if not value and field in {"provenance_type", "source_type"}:
                value = str(raw.get("provenance", "")).strip()
            if not value and field == "trajectory_hash":
                value = "pending"
            value = _cell_specific_zero(raw, field, value)
            out[field] = value
        hash_value, hash_origin, hash_fields, hash_pass, hash_rejection = _trajectory_hash(raw, out)
        out["trajectory_hash"] = hash_value
        adapted.append(out)
        hashes.append(
            HashAuditRow(
                run_id=str(out.get("run_id", "")),
                parameter_set_id=str(out.get("parameter_set_id", "")),
                paired_seed_group=str(out.get("paired_seed_group", "")),
                condition=str(out.get("condition", "")),
                cell_type=str(out.get("cell_type", "")),
                trajectory_hash=str(out.get("trajectory_hash", "")),
                hash_source_fields=hash_fields,
                hash_origin=hash_origin,
                pass_status=hash_pass,
                rejection_reason=hash_rejection,
                reproducibility_role="stable raw trajectory identity for DN58/DN57 audit; metadata-only fingerprints are rejected",
            )
        )
    return adapted, hashes


def _normalize_unit(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_", "")


def _unit_matches(expected: str, observed: str) -> bool:
    expected_norm = _normalize_unit(expected)
    observed_norm = _normalize_unit(observed)
    if not expected_norm:
        return True
    if expected_norm in {"id", "integer", "label", "category", "train/heldout", "text", "hash"}:
        return True
    if expected_norm == observed_norm:
        return True
    return observed_norm in UNIT_SYNONYMS.get(expected_norm, set())


def _global_unit_confirmation(row: dict[str, Any]) -> bool:
    for field in UNIT_CONFIRMATION_FIELDS:
        value = str(row.get(field, "")).strip().lower()
        if value in {"true", "1", "yes", "dn58", "dn58_contract", "dn58_units", "confirmed"}:
            return True
    return False


def _unit_value(raw: dict[str, Any], field: str) -> tuple[str, str]:
    candidates = (f"{field}_unit", f"unit_{field}")
    for candidate in candidates:
        value = str(raw.get(candidate, "")).strip()
        if value:
            return value, candidate
    return "", ""


def audit_units(raw_rows: list[dict[str, Any]], contract_rows: list[dict[str, Any]]) -> list[UnitAuditRow]:
    rows: list[UnitAuditRow] = []
    for contract in contract_rows:
        field = str(contract.get("field", ""))
        expected = str(contract.get("unit", ""))
        if field in NON_UNIT_FIELDS:
            continue
        observed_values: set[str] = set()
        unit_sources: set[str] = set()
        missing_count = 0
        mismatch_values: set[str] = set()
        for raw in raw_rows:
            if _global_unit_confirmation(raw):
                observed_values.add("DN58_contract_confirmed")
                unit_sources.add("global_dn58_units_confirmed")
                continue
            observed, source = _unit_value(raw, field)
            if not observed:
                missing_count += 1
                continue
            observed_values.add(observed)
            unit_sources.add(source)
            if not _unit_matches(expected, observed):
                mismatch_values.add(observed)
        if not raw_rows:
            rows.append(
                UnitAuditRow(
                    field=field,
                    expected_unit=expected,
                    observed_unit="missing",
                    unit_source="no_raw_rows",
                    pass_status=False,
                    rejection_reason="missing_raw_rows_for_unit_audit",
                    repair_action="Provide raw runner rows with DN58 unit confirmation or per-field unit columns.",
                )
            )
            continue
        pass_status = missing_count == 0 and not mismatch_values
        rejection_parts: list[str] = []
        if missing_count:
            rejection_parts.append(f"missing_unit_declaration_rows={missing_count}")
        if mismatch_values:
            rejection_parts.append("unit_mismatch:" + "|".join(sorted(mismatch_values)))
        rows.append(
            UnitAuditRow(
                field=field,
                expected_unit=expected,
                observed_unit=";".join(sorted(observed_values)) or "missing",
                unit_source=";".join(sorted(unit_sources)) or "missing",
                pass_status=pass_status,
                rejection_reason=";".join(rejection_parts),
                repair_action="Declare DN58 units globally or export per-field *_unit columns without implicit scaling.",
            )
        )
    return rows


def audit_adapter_inputs(raw_rows: list[dict[str, Any]], adapted_rows: list[dict[str, Any]], contract_rows: list[dict[str, Any]]) -> list[AdapterAuditRow]:
    fields = output_fields(contract_rows)
    observed_fields = set(raw_rows[0]) if raw_rows else set()
    missing_required_mappings = sorted(
        field
        for field in fields
        if field not in {"trajectory_hash", "split", "sampling_window", "source_url_or_doi", "time_window_start_ms", "time_window_end_ms"}
        and not any(alias in observed_fields for alias in SOURCE_ALIASES.get(field, (field,)))
    )
    provenance_values = {str(row.get("provenance_type", "")).strip() for row in adapted_rows if _nonempty(row.get("provenance_type", ""))}
    source_values = {str(row.get("source_type", "")).strip() for row in adapted_rows if _nonempty(row.get("source_type", ""))}
    numeric_failures: list[str] = []
    for row in adapted_rows:
        for field in fields:
            contract = next((item for item in contract_rows if item["field"] == field), {})
            allowed = contract.get("allowed_values_or_range", "")
            unit = contract.get("unit", "")
            if "numeric" in allowed or unit in {"Hz", "kPa", "ms", "pA", "degC", "fraction", "unitless", "MI"}:
                if _nonempty(row.get(field, "")) and math.isnan(_float(row.get(field))):
                    numeric_failures.append(field)
    proxy_detected = _has_proxy_marker(provenance_values | source_values)
    real_provenance = bool(adapted_rows) and bool(provenance_values) and provenance_values <= ALLOWED_REAL_PROVENANCE
    source_real = bool(adapted_rows) and bool(source_values) and source_values <= ALLOWED_REAL_PROVENANCE
    audits = [
        AdapterAuditRow("raw_input_present", bool(raw_rows), str(len(raw_rows)), ">0 rows", "" if raw_rows else "missing_or_empty_raw_runner_output", "Provide externally generated real runner/high-fidelity output CSV."),
        AdapterAuditRow("all_dn58_fields_exported", bool(adapted_rows) and all(set(fields) <= set(row) for row in adapted_rows), str(len(fields)), f"{len(fields)} fields", "" if adapted_rows else "no_adapted_rows", "Use DN58 field contract as output header."),
        AdapterAuditRow("required_mapping_present", bool(raw_rows) and not missing_required_mappings, ";".join(sorted(observed_fields)), "raw fields or accepted aliases for all required DN58 fields", "" if raw_rows and not missing_required_mappings else "missing_mappings:" + "|".join(missing_required_mappings), "Export raw runner fields using DN59 accepted aliases."),
        AdapterAuditRow("real_provenance_type", real_provenance, ";".join(sorted(provenance_values)) or "missing", ";".join(sorted(ALLOWED_REAL_PROVENANCE)), "" if real_provenance else "invalid_or_missing_provenance_type", "Use experimental_fit, validated_high_fidelity_model, or real_biophysical_network_rerun."),
        AdapterAuditRow("real_source_type", source_real, ";".join(sorted(source_values)) or "missing", ";".join(sorted(ALLOWED_REAL_PROVENANCE)), "" if source_real else "invalid_or_missing_source_type", "Use real or validated source_type values."),
        AdapterAuditRow("proxy_marker_exclusion", not proxy_detected, ";".join(sorted(provenance_values | source_values)) or "missing", "no synthetic/demo/proxy/surrogate/software_path", "" if not proxy_detected else "proxy_marker_detected", "Remove proxy/synthetic/software-path rows before adaptation."),
        AdapterAuditRow("numeric_unit_parse", not numeric_failures, "|".join(sorted(set(numeric_failures))) or "all_numeric_fields_parse", "all numeric DN58 fields finite when present", "" if not numeric_failures else "non_numeric_fields:" + "|".join(sorted(set(numeric_failures))), "Fix unit conversion or raw numeric fields before DN58."),
        AdapterAuditRow("trajectory_hash_nonempty", bool(adapted_rows) and all(_nonempty(row.get("trajectory_hash", "")) for row in adapted_rows), str(sum(1 for row in adapted_rows if _nonempty(row.get("trajectory_hash", "")))), "all adapted rows hashed", "" if adapted_rows and all(_nonempty(row.get("trajectory_hash", "")) for row in adapted_rows) else "missing_hash", "Let DN59 compute or pass through stable trajectory_hash."),
    ]
    return audits


def _group_key(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row.get("parameter_set_id", "")), str(row.get("paired_seed_group", "")))


def _parameter_tuple(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(row.get("local_pressure_kpa", "")),
        str(row.get("carrier_frequency_hz", "")),
        str(row.get("prf_hz", "")),
        str(row.get("duty_cycle", "")),
        str(row.get("sonication_duration_ms", "")),
    )


def audit_paired_groups(adapted_rows: list[dict[str, Any]]) -> list[PairedGroupAuditRow]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in adapted_rows:
        groups.setdefault(_group_key(row), []).append(row)
    out: list[PairedGroupAuditRow] = []
    for (parameter_set_id, paired_seed_group), rows in sorted(groups.items()):
        conditions = {str(row.get("condition", "")) for row in rows}
        required_cell_types = {str(row.get("cell_type", "")) for row in rows if row.get("condition") in REQUIRED_CONDITIONS}
        seeds = {str(row.get("seed", "")) for row in rows}
        parameters = {_parameter_tuple(row) for row in rows}
        condition_cell_pairs = [(str(row.get("condition", "")), str(row.get("cell_type", ""))) for row in rows]
        duplicate_count = len(condition_cell_pairs) - len(set(condition_cell_pairs))
        reasons: list[str] = []
        if not set(REQUIRED_CONDITIONS) <= conditions:
            reasons.append("missing_required_conditions")
        if not set(REQUIRED_CELL_TYPES) <= required_cell_types:
            reasons.append("missing_required_cell_types")
        if len(seeds) != 1:
            reasons.append("seed_mismatch")
        if len(parameters) != 1:
            reasons.append("parameter_mismatch")
        if duplicate_count:
            reasons.append("duplicate_condition_cell_rows")
        if not parameter_set_id or not paired_seed_group:
            reasons.append("missing_group_id")
        out.append(
            PairedGroupAuditRow(
                parameter_set_id=parameter_set_id,
                paired_seed_group=paired_seed_group,
                row_count=len(rows),
                required_condition_count=len(set(REQUIRED_CONDITIONS) & conditions),
                required_cell_type_count=len(set(REQUIRED_CELL_TYPES) & required_cell_types),
                unique_seed_count=len(seeds),
                unique_parameter_tuple_count=len(parameters),
                duplicate_condition_cell_count=duplicate_count,
                pass_status=not reasons,
                rejection_reason=";".join(reasons),
            )
        )
    return out


def build_summary(
    adapter_audits: list[AdapterAuditRow],
    paired_audits: list[PairedGroupAuditRow],
    hash_audits: list[HashAuditRow],
    unit_audits: list[UnitAuditRow],
    adapted_rows: list[dict[str, Any]],
    *,
    seed: int,
    source_paths: dict[str, str],
) -> dict[str, Any]:
    adapter_pass = all(row.pass_status for row in adapter_audits)
    paired_pass = bool(paired_audits) and all(row.pass_status for row in paired_audits)
    hash_pass = bool(hash_audits) and all(row.pass_status for row in hash_audits)
    unit_pass = bool(unit_audits) and all(row.pass_status for row in unit_audits)
    pass_all = adapter_pass and paired_pass and hash_pass and unit_pass
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real runner output adapter only; no network run, no DN58/DN57 scoring, no accepted windows",
        "source_paths": source_paths,
        "adapted_row_count": len(adapted_rows),
        "adapter_audit_count": len(adapter_audits),
        "adapter_audit_pass_count": sum(1 for row in adapter_audits if row.pass_status),
        "adapter_audit_blocked_count": sum(1 for row in adapter_audits if not row.pass_status),
        "blocked_adapter_audits": [row.audit_id for row in adapter_audits if not row.pass_status],
        "paired_group_count": len(paired_audits),
        "paired_group_pass_count": sum(1 for row in paired_audits if row.pass_status),
        "paired_group_blocked_count": sum(1 for row in paired_audits if not row.pass_status),
        "trajectory_hash_audit_count": len(hash_audits),
        "trajectory_hash_pass_count": sum(1 for row in hash_audits if row.pass_status),
        "trajectory_hash_blocked_count": sum(1 for row in hash_audits if not row.pass_status),
        "blocked_trajectory_hash_rows": [
            {
                "parameter_set_id": row.parameter_set_id,
                "paired_seed_group": row.paired_seed_group,
                "condition": row.condition,
                "cell_type": row.cell_type,
                "hash_origin": row.hash_origin,
                "rejection_reason": row.rejection_reason,
            }
            for row in hash_audits
            if not row.pass_status
        ],
        "unit_audit_count": len(unit_audits),
        "unit_audit_pass_count": sum(1 for row in unit_audits if row.pass_status),
        "unit_audit_blocked_count": sum(1 for row in unit_audits if not row.pass_status),
        "blocked_unit_fields": [row.field for row in unit_audits if not row.pass_status],
        "adapter_pass_all": pass_all,
        "ready_for_dn58_compliance_check": pass_all,
        "dn58_compliance_invoked": False,
        "dn57_scoring_invoked": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "synthetic_proxy_can_satisfy_adapter": False,
        "next_required_action": (
            "Provide real runner or validated high-fidelity raw rows that satisfy DN59 mapping and paired-group checks."
            if not pass_all
            else "DN59 output is adapter-clean; next step is DN58 compliance check, then DN57 scoring only if DN56 readiness passes."
        ),
    }


def build_report_zh(summary: dict[str, Any], adapter_audits: list[AdapterAuditRow], paired_audits: list[PairedGroupAuditRow]) -> str:
    audit_table = "\n".join(
        f"| {row.audit_id} | {row.pass_status} | {row.observed} | {row.rejection_reason or 'pass'} |"
        for row in adapter_audits
    )
    paired_table = "\n".join(
        f"| {row.parameter_set_id} | {row.paired_seed_group} | {row.row_count} | {row.pass_status} | {row.rejection_reason or 'pass'} |"
        for row in paired_audits
    )
    if not paired_table:
        paired_table = "| no-group | no-group | 0 | False | no adapted rows |"
    return f"""# DN59：真实 runner 输出适配器

Generated UTC: `{summary['generated_at_utc']}`

## 1. 当前结论

DN59 只把外部真实网络或 validated high-fidelity model 输出转换成 DN58 `real_trajectory_input.csv` 格式，并执行字段映射、单位解析、hash、paired-group 完整性和 provenance 检查。它不运行网络、不调用 DN58/DN57、不生成 accepted window。

- adapter_pass_all: `{summary['adapter_pass_all']}`
- ready_for_dn58_compliance_check: `{summary['ready_for_dn58_compliance_check']}`
- dn58_compliance_invoked: `{summary['dn58_compliance_invoked']}`
- dn57_scoring_invoked: `{summary['dn57_scoring_invoked']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. 适配审计

| audit | pass | observed | rejection |
| --- | --- | --- | --- |
{audit_table}

## 3. Paired-group 审计

| parameter_set_id | paired_seed_group | rows | pass | rejection |
| --- | --- | ---: | --- | --- |
{paired_table}

## 4. 边界

DN59 输出即使 pass，也只表示“格式、单位、hash 和配对结构适合进入 DN58 合规检查”。它不能替代真实声场、真实通道校准、真实细胞响应，也不能写成真实双向调控结果或治疗结论。"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN59 边界

Generated UTC: `{summary['generated_at_utc']}`

- DN59 是 adapter，不是 runner。
- DN59 不调用 DN58 compliance，也不调用 DN57 scoring。
- 当前 `adapter_pass_all = {summary['adapter_pass_all']}`。
- 当前 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`。
- synthetic、demo、proxy、surrogate、software_path provenance 不能通过 DN59。
- DN59 只做字段映射、单位解析、trajectory_hash 和 paired-group 完整性检查。
- DN59 pass 不等于真实机制 pass，也不等于治疗有效。"""


def build_report_zh_v2(
    summary: dict[str, Any],
    adapter_audits: list[AdapterAuditRow],
    paired_audits: list[PairedGroupAuditRow],
    hash_audits: list[HashAuditRow],
    unit_audits: list[UnitAuditRow],
) -> str:
    audit_table = "\n".join(
        f"| {row.audit_id} | {row.pass_status} | {row.observed} | {row.rejection_reason or 'pass'} |"
        for row in adapter_audits
    ) or "| no-audit | False | missing | no adapted rows |"
    paired_table = "\n".join(
        f"| {row.parameter_set_id} | {row.paired_seed_group} | {row.row_count} | {row.pass_status} | {row.rejection_reason or 'pass'} |"
        for row in paired_audits
    ) or "| no-group | no-group | 0 | False | no adapted rows |"
    hash_table = "\n".join(
        f"| {row.parameter_set_id} | {row.paired_seed_group} | {row.condition} | {row.cell_type} | {row.hash_origin} | {row.pass_status} | {row.rejection_reason or 'pass'} |"
        for row in hash_audits
    ) or "| no-param | no-pair | no-condition | no-cell | no-hash | False | no adapted rows |"
    unit_table = "\n".join(
        f"| {row.field} | {row.expected_unit} | {row.observed_unit} | {row.pass_status} | {row.rejection_reason or 'pass'} |"
        for row in unit_audits
    ) or "| no-field | no-unit | missing | False | no raw rows |"
    return f"""# DN59：真实 runner 输出适配器
Generated UTC: `{summary['generated_at_utc']}`

## 1. 当前结论

DN59 只把外部真实网络或 validated high-fidelity model 的原始输出转换成 DN58 `real_trajectory_input.csv` 格式，并执行字段映射、单位声明、真实轨迹 hash、paired-group 完整性和 provenance 检查。它不运行网络、不调用 DN58/DN57、不生成 accepted window。

- adapter_pass_all: `{summary['adapter_pass_all']}`
- ready_for_dn58_compliance_check: `{summary['ready_for_dn58_compliance_check']}`
- dn58_compliance_invoked: `{summary['dn58_compliance_invoked']}`
- dn57_scoring_invoked: `{summary['dn57_scoring_invoked']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. 适配审计

| audit | pass | observed | rejection |
| --- | --- | --- | --- |
{audit_table}

## 3. Paired-group 审计

| parameter_set_id | paired_seed_group | rows | pass | rejection |
| --- | --- | ---: | --- | --- |
{paired_table}

## 4. 轨迹 hash 审计

| parameter_set_id | paired_seed_group | condition | cell_type | hash_origin | pass | rejection |
| --- | --- | --- | --- | --- | --- | --- |
{hash_table}

## 5. 单位审计

| field | expected_unit | observed_unit | pass | rejection |
| --- | --- | --- | --- | --- |
{unit_table}

## 6. 边界

DN59 输出即使 pass，也只表示“格式、单位、真实轨迹 hash 和配对结构适合进入 DN58 合规检查”。它不能替代真实声场、真实通道校准、真实细胞响应，也不能写成真实双向调控结果或治疗结论。metadata-only fingerprint 会被拒绝，不能替代外部 runner 输出的真实轨迹 hash 或可计算的原始轨迹负载。"""


def build_boundary_zh_v2(summary: dict[str, Any]) -> str:
    return f"""# DN59 边界

Generated UTC: `{summary['generated_at_utc']}`

- DN59 是 adapter，不是 runner。
- DN59 不调用 DN58 compliance，也不调用 DN57 scoring。
- 当前 `adapter_pass_all = {summary['adapter_pass_all']}`。
- 当前 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`。
- synthetic、demo、proxy、surrogate、software_path provenance 不能通过 DN59。
- DN59 只做字段映射、单位声明检查、真实 trajectory_hash 检查和 paired-group 完整性检查。
- 只有外部 runner 提供的轨迹 hash，或由原始轨迹负载计算出的 hash，才能通过轨迹 hash 守门；metadata-only fingerprint 不可作为真实轨迹证据。
- DN59 pass 不等于真实机制 pass，也不等于治疗有效。"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    raw_input: Path = DEFAULT_RAW_INPUT,
    dn58_field_contract: Path = DN58_FIELD_CONTRACT,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    contract_rows = load_dn58_field_contract(Path(dn58_field_contract))
    raw_rows = read_csv(Path(raw_input))
    mapping = build_mapping_contract(contract_rows)
    adapted_rows, hash_rows = adapt_rows(raw_rows, contract_rows)
    adapter_audits = audit_adapter_inputs(raw_rows, adapted_rows, contract_rows)
    unit_audits = audit_units(raw_rows, contract_rows)
    paired_audits = audit_paired_groups(adapted_rows)
    source_paths = {
        "raw_input": str(raw_input),
        "dn58_field_contract": str(dn58_field_contract),
        "dn58_template": str(DN58_TEMPLATE),
    }
    summary = build_summary(adapter_audits, paired_audits, hash_rows, unit_audits, adapted_rows, seed=seed, source_paths=source_paths)
    outputs = {
        "mapping_contract": write_csv(output_dir / "dn59_mapping_contract.csv", [asdict(row) for row in mapping]),
        "adapted_trajectory": write_csv(output_dir / "real_trajectory_input_adapted.csv", adapted_rows, fieldnames=output_fields(contract_rows)),
        "adapter_audit": write_csv(output_dir / "dn59_adapter_audit.csv", [asdict(row) for row in adapter_audits]),
        "hash_audit": write_csv(output_dir / "dn59_trajectory_hash_audit.csv", [asdict(row) for row in hash_rows]),
        "unit_audit": write_csv(output_dir / "dn59_unit_audit.csv", [asdict(row) for row in unit_audits]),
        "paired_group_audit": write_csv(output_dir / "dn59_paired_group_audit.csv", [asdict(row) for row in paired_audits]),
        "summary": str(output_dir / "dn59_real_runner_output_adapter_summary.json"),
        "report": str(output_dir / "dn59_real_runner_output_adapter_report_zh.md"),
        "boundary": str(output_dir / "dn59_real_runner_output_adapter_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh_v2(summary, adapter_audits, paired_audits, hash_rows, unit_audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh_v2(summary), encoding="utf-8")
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
    parser.add_argument("--raw-input", type=Path, default=DEFAULT_RAW_INPUT)
    parser.add_argument("--dn58-field-contract", type=Path, default=DN58_FIELD_CONTRACT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        raw_input=args.raw_input,
        dn58_field_contract=args.dn58_field_contract,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
