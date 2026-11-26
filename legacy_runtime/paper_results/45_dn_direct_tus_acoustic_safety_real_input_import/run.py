#!/usr/bin/env python3
"""DN-direct TUS acoustic/safety real-input import.

DN45 is the first concrete repair for the DN40/DN44 bottleneck. It defines and
audits importable acoustic-dose and safety rows that could come from k-Wave,
BabelBrain, OpenLIFU, or an equivalent skull-aware pipeline. By default there
is no real input, so the gates remain blocked.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "45_dn_direct_tus_acoustic_safety_real_input_import"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 450001
DEFAULT_ACOUSTIC_INPUT = MODULE_DIR / "dn_acoustic_real_input.csv"
DEFAULT_SAFETY_INPUT = MODULE_DIR / "dn_safety_real_input.csv"

DN40_SUMMARY = PROJECT_ROOT / "paper_results" / "40_dn_direct_tus_real_input_package_contract" / "dn40_real_input_package_summary.json"
DN44_SUMMARY = PROJECT_ROOT / "paper_results" / "44_dn_direct_tus_integrated_true_mechanism_rerun_gate" / "dn44_integrated_true_mechanism_rerun_gate_summary.json"

REAL_ACOUSTIC_SOURCE_TYPES = {"skull_aware_simulation", "atlas_skull_aware_simulation", "experimentally_measured_field"}
REAL_SAFETY_SOURCE_TYPES = {"thermal_simulation", "experimentally_measured_temperature", "validated_safety_model"}


@dataclass(frozen=True)
class AcousticInputField:
    field_name: str
    unit: str
    required: bool
    role: str
    acceptance_criterion: str
    literature_anchor: str


@dataclass(frozen=True)
class SafetyInputField:
    field_name: str
    unit: str
    required: bool
    role: str
    acceptance_criterion: str
    literature_anchor: str


@dataclass(frozen=True)
class AcousticImportAudit:
    row_count: int
    required_field_count: int
    present_required_field_count: int
    source_type_values: str
    allowed_real_source: bool
    files_declared: bool
    skull_model_present: bool
    masks_declared: bool
    dose_values_valid: bool
    off_target_pass: bool
    acoustic_import_gate_pass: bool
    rejection_reasons: str


@dataclass(frozen=True)
class SafetyImportAudit:
    row_count: int
    required_field_count: int
    present_required_field_count: int
    source_type_values: str
    allowed_real_source: bool
    thermal_pass: bool
    mechanical_index_pass: bool
    thermal_index_pass: bool
    cavitation_pass: bool
    intensity_declared: bool
    safety_import_gate_pass: bool
    rejection_reasons: str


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


def read_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _nonempty(value: Any) -> bool:
    return str(value).strip() not in {"", "None", "nan"}


def _float(row: dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, default))
    except (TypeError, ValueError):
        return default


def _bool(row: dict[str, Any], key: str) -> bool:
    return str(row.get(key, "")).strip().lower() in {"true", "1", "yes"}


def build_acoustic_schema() -> list[AcousticInputField]:
    fields = []
    for name, unit, role, criterion in (
        ("source_type", "category", "real acoustic provenance", "skull-aware or measured field source"),
        ("acoustic_solver", "category", "solver/tool identity", "BabelBrain, k-Wave, OpenLIFU, or equivalent"),
        ("subject_or_atlas_id", "text", "anatomical context", "non-empty"),
        ("voxel_spacing_mm", "mm", "map geometry", "three positive values"),
        ("carrier_frequency_hz", "Hz", "carrier frequency", "positive"),
        ("pressure_map_path", "path", "pressure field", "declared and source-traceable"),
        ("pressure_unit", "category", "pressure units", "Pa or kPa"),
        ("dn_mask_path", "path", "DN target mask", "declared"),
        ("pc_offtarget_mask_path", "path", "PC/off-target mask", "declared"),
        ("dn_mean_pressure_kpa", "kPa", "DN dose summary", "finite and positive"),
        ("dn_p95_pressure_kpa", "kPa", "DN high-dose summary", "finite and positive"),
        ("pc_offtarget_ratio", "fraction", "off-target exposure", "0 <= value <= threshold"),
        ("skull_model_present", "boolean", "skull-aware propagation", "true"),
        ("tissue_property_source", "citation/path", "medium parameters", "non-empty"),
    ):
        fields.append(AcousticInputField(name, unit, True, role, criterion, "BabelBrain; k-Wave; OpenLIFU"))
    return fields


def build_safety_schema() -> list[SafetyInputField]:
    fields = []
    for name, unit, role, criterion in (
        ("source_type", "category", "safety provenance", "thermal simulation or measurement source"),
        ("temperature_rise_c", "degC", "thermal safety", "finite and <= max_temperature_rise_c"),
        ("max_temperature_rise_c", "degC", "thermal threshold", "finite and positive"),
        ("mechanical_index", "MI", "mechanical safety", "finite and <= max_mechanical_index"),
        ("max_mechanical_index", "MI", "MI threshold", "finite and positive"),
        ("thermal_index", "TI", "thermal index", "finite and <= max_thermal_index"),
        ("max_thermal_index", "TI", "TI threshold", "finite and positive"),
        ("derated_intensity_w_cm2", "W/cm2", "derated exposure", "finite and positive"),
        ("cavitation_risk", "category/probability", "cavitation boundary", "low or quantified below threshold"),
        ("exposure_duration_ms", "ms", "sonication duration", "positive"),
        ("safety_threshold_source", "citation/path", "threshold provenance", "non-empty"),
    ):
        fields.append(SafetyInputField(name, unit, True, role, criterion, "k-Wave heating; BabelBrain thermal modeling; local safety standard"))
    return fields


def _present_required(rows: list[dict[str, Any]], required: list[str]) -> int:
    if not rows:
        return 0
    return sum(1 for field in required if all(_nonempty(row.get(field)) for row in rows))


def audit_acoustic_import(rows: list[dict[str, Any]] | None = None, *, off_target_threshold: float = 0.35) -> AcousticImportAudit:
    rows = rows or []
    required = [field.field_name for field in build_acoustic_schema() if field.required]
    present = _present_required(rows, required)
    source_types = sorted({str(row.get("source_type", "")).strip() for row in rows if _nonempty(row.get("source_type"))})
    allowed = bool(rows) and all(source in REAL_ACOUSTIC_SOURCE_TYPES for source in source_types)
    files_declared = bool(rows) and all(_nonempty(row.get("pressure_map_path")) for row in rows)
    masks_declared = bool(rows) and all(_nonempty(row.get("dn_mask_path")) and _nonempty(row.get("pc_offtarget_mask_path")) for row in rows)
    skull = bool(rows) and all(_bool(row, "skull_model_present") for row in rows)
    dose_valid = bool(rows) and all(_float(row, "dn_mean_pressure_kpa") > 0 and _float(row, "dn_p95_pressure_kpa") > 0 for row in rows)
    off_target = bool(rows) and all(0.0 <= _float(row, "pc_offtarget_ratio", 1e9) <= off_target_threshold for row in rows)
    reasons: list[str] = []
    if not rows:
        reasons.append("missing_rows")
    if present < len(required):
        reasons.append("missing_required_fields")
    if not allowed:
        reasons.append("missing_real_acoustic_source")
    if not files_declared:
        reasons.append("missing_pressure_map_path")
    if not masks_declared:
        reasons.append("missing_masks")
    if not skull:
        reasons.append("skull_model_missing")
    if not dose_valid:
        reasons.append("invalid_dose_values")
    if not off_target:
        reasons.append("off_target_exposure_fail")
    return AcousticImportAudit(
        row_count=len(rows),
        required_field_count=len(required),
        present_required_field_count=present,
        source_type_values=";".join(source_types),
        allowed_real_source=allowed,
        files_declared=files_declared,
        skull_model_present=skull,
        masks_declared=masks_declared,
        dose_values_valid=dose_valid,
        off_target_pass=off_target,
        acoustic_import_gate_pass=len(reasons) == 0,
        rejection_reasons=";".join(reasons),
    )


def audit_safety_import(rows: list[dict[str, Any]] | None = None) -> SafetyImportAudit:
    rows = rows or []
    required = [field.field_name for field in build_safety_schema() if field.required]
    present = _present_required(rows, required)
    source_types = sorted({str(row.get("source_type", "")).strip() for row in rows if _nonempty(row.get("source_type"))})
    allowed = bool(rows) and all(source in REAL_SAFETY_SOURCE_TYPES for source in source_types)
    thermal = bool(rows) and all(_float(row, "temperature_rise_c", 1e9) <= _float(row, "max_temperature_rise_c", -1.0) for row in rows)
    mi = bool(rows) and all(_float(row, "mechanical_index", 1e9) <= _float(row, "max_mechanical_index", -1.0) for row in rows)
    ti = bool(rows) and all(_float(row, "thermal_index", 1e9) <= _float(row, "max_thermal_index", -1.0) for row in rows)
    cav = bool(rows) and all(str(row.get("cavitation_risk", "")).strip().lower() in {"low", "none", "below_threshold"} for row in rows)
    intensity = bool(rows) and all(_float(row, "derated_intensity_w_cm2") > 0 for row in rows)
    reasons: list[str] = []
    if not rows:
        reasons.append("missing_rows")
    if present < len(required):
        reasons.append("missing_required_fields")
    if not allowed:
        reasons.append("missing_real_safety_source")
    if not thermal:
        reasons.append("temperature_rise_fail")
    if not mi:
        reasons.append("mechanical_index_fail")
    if not ti:
        reasons.append("thermal_index_fail")
    if not cav:
        reasons.append("cavitation_risk_fail")
    if not intensity:
        reasons.append("derated_intensity_missing")
    return SafetyImportAudit(
        row_count=len(rows),
        required_field_count=len(required),
        present_required_field_count=present,
        source_type_values=";".join(source_types),
        allowed_real_source=allowed,
        thermal_pass=thermal,
        mechanical_index_pass=mi,
        thermal_index_pass=ti,
        cavitation_pass=cav,
        intensity_declared=intensity,
        safety_import_gate_pass=len(reasons) == 0,
        rejection_reasons=";".join(reasons),
    )


def build_summary(
    acoustic: AcousticImportAudit,
    safety: SafetyImportAudit,
    *,
    seed: int,
    acoustic_input: Path,
    safety_input: Path,
) -> dict[str, Any]:
    dn40 = {}
    dn44 = {}
    if DN40_SUMMARY.exists():
        dn40 = json.loads(DN40_SUMMARY.read_text(encoding="utf-8"))
    if DN44_SUMMARY.exists():
        dn44 = json.loads(DN44_SUMMARY.read_text(encoding="utf-8"))
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "acoustic_input_path": str(acoustic_input),
        "safety_input_path": str(safety_input),
        "claim_boundary": "acoustic/safety import only; no DN40 real-input pass unless acoustic and safety gates pass",
        "dn40_all_real_input_blocks_pass": dn40.get("all_real_input_blocks_pass", False),
        "dn44_ready_for_integrated_rerun": dn44.get("ready_for_integrated_rerun", False),
        "acoustic_import_gate_pass": acoustic.acoustic_import_gate_pass,
        "safety_import_gate_pass": safety.safety_import_gate_pass,
        "acoustic_safety_import_pass": acoustic.acoustic_import_gate_pass and safety.safety_import_gate_pass,
        "may_update_dn40_acoustic_safety_blocks": acoustic.acoustic_import_gate_pass and safety.safety_import_gate_pass,
        "mechanism_calibrated_accepted_count": 0,
        "rejection_reasons": {
            "acoustic": acoustic.rejection_reasons,
            "safety": safety.rejection_reasons,
        },
        "next_required_data": [
            "Skull-aware pressure map with DN and PC/off-target masks",
            "Temperature rise, MI, TI, derated intensity, cavitation risk and threshold provenance",
            "Then rerun DN40 package audit using imported acoustic/safety rows",
        ],
    }


def build_report_zh(summary: dict[str, Any], acoustic: AcousticImportAudit, safety: SafetyImportAudit) -> str:
    return f"""# DN45 acoustic-safety real-input import

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN45 接入真实 acoustic dose 与 safety 输入，用于修复 DN40/DN44 的第一道阻断。当前：

- acoustic_import_gate_pass: `{summary['acoustic_import_gate_pass']}`
- safety_import_gate_pass: `{summary['safety_import_gate_pass']}`
- acoustic_safety_import_pass: `{summary['acoustic_safety_import_pass']}`
- may_update_dn40_acoustic_safety_blocks: `{summary['may_update_dn40_acoustic_safety_blocks']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能把 demo pressure 或缺安全字段的数据写成真实声场-安全输入。

## 2. Acoustic audit

- rows: `{acoustic.row_count}`
- fields present: `{acoustic.present_required_field_count}/{acoustic.required_field_count}`
- source: `{acoustic.source_type_values or 'missing'}`
- skull_model_present: `{acoustic.skull_model_present}`
- off_target_pass: `{acoustic.off_target_pass}`
- rejection: `{acoustic.rejection_reasons}`

## 3. Safety audit

- rows: `{safety.row_count}`
- fields present: `{safety.present_required_field_count}/{safety.required_field_count}`
- source: `{safety.source_type_values or 'missing'}`
- thermal_pass: `{safety.thermal_pass}`
- MI pass: `{safety.mechanical_index_pass}`
- TI pass: `{safety.thermal_index_pass}`
- cavitation_pass: `{safety.cavitation_pass}`
- rejection: `{safety.rejection_reasons}`
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN45 acoustic-safety boundary

Generated UTC: `{summary['generated_at_utc']}`

- DN45 只负责 acoustic/safety 真实输入导入和审计，不产生网络调控结果。
- 缺 skull-aware pressure map、DN/PC masks、温升、MI/TI、空化风险或阈值 provenance 时必须 blocked。
- 即便 DN45 通过，也只说明 DN40 的 acoustic/safety blocks 可被更新；不能跳过 DN41-DN44。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    acoustic_input: Path = DEFAULT_ACOUSTIC_INPUT,
    safety_input: Path = DEFAULT_SAFETY_INPUT,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    acoustic_rows = read_rows(Path(acoustic_input))
    safety_rows = read_rows(Path(safety_input))
    acoustic = audit_acoustic_import(acoustic_rows)
    safety = audit_safety_import(safety_rows)
    summary = build_summary(acoustic, safety, seed=seed, acoustic_input=Path(acoustic_input), safety_input=Path(safety_input))
    outputs = {
        "acoustic_schema": write_csv(output_dir / "dn45_acoustic_real_input_schema.csv", [asdict(row) for row in build_acoustic_schema()]),
        "safety_schema": write_csv(output_dir / "dn45_safety_real_input_schema.csv", [asdict(row) for row in build_safety_schema()]),
        "acoustic_audit": write_csv(output_dir / "dn45_acoustic_real_input_audit.csv", [asdict(acoustic)]),
        "safety_audit": write_csv(output_dir / "dn45_safety_real_input_audit.csv", [asdict(safety)]),
        "summary": str(output_dir / "dn45_acoustic_safety_real_input_import_summary.json"),
        "report": str(output_dir / "dn45_acoustic_safety_real_input_import_report_zh.md"),
        "boundary": str(output_dir / "dn45_acoustic_safety_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, acoustic, safety), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "acoustic_input_path": str(acoustic_input),
            "safety_input_path": str(safety_input),
            "source_files": {
                "dn40_summary": str(DN40_SUMMARY),
                "dn44_summary": str(DN44_SUMMARY),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--acoustic-input", type=Path, default=DEFAULT_ACOUSTIC_INPUT)
    parser.add_argument("--safety-input", type=Path, default=DEFAULT_SAFETY_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        acoustic_input=args.acoustic_input,
        safety_input=args.safety_input,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
