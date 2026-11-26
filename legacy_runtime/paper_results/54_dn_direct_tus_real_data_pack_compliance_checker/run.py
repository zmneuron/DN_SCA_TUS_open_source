#!/usr/bin/env python3
"""DN54 real-data-pack compliance checker.

DN54 audits an external real-data pack against the DN53 acquisition protocol.
It does not generate evidence rows, does not run the network, and does not
unlock DN49/DN44.  A compliance pass only means that the pack is formatted and
provenance-complete enough to be sent to the existing upstream gates.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "54_dn_direct_tus_real_data_pack_compliance_checker"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 540001

DN50_DIR = PROJECT_ROOT / "paper_results" / "50_dn_direct_tus_real_input_data_pack_template"
DN53_DIR = PROJECT_ROOT / "paper_results" / "53_dn_direct_tus_real_data_acquisition_protocol"
DN53_MANIFEST = DN53_DIR / "minimum_viable_real_dataset_manifest.csv"
DN53_NEGATIVE_CONTROLS = DN53_DIR / "dn53_negative_control_plan.csv"
DN53_SPLITS = DN53_DIR / "dn53_validation_split_plan.csv"

REQUIRED_BLOCKS = (
    "acoustic_dose",
    "safety",
    "mechanosensitive_channel",
    "cell_type_response",
    "subtype_ratio",
    "pc_dn_io_loop",
    "confound_healthy_cost",
)

SYNTHETIC_MARKERS = ("synthetic", "software_path", "demo", "proxy", "surrogate")


@dataclass(frozen=True)
class BlockComplianceAudit:
    block: str
    template_file: str
    row_count: int
    minimum_real_rows: int
    row_count_pass: bool
    required_fields_pass: bool
    units_pass: bool
    provenance_pass: bool
    parameter_coverage_pass: bool
    negative_controls_pass: bool
    heldout_split_pass: bool
    compliance_pass: bool
    status: str
    rejection_reasons: str
    downstream_gate_consumer: str


@dataclass(frozen=True)
class CriterionAudit:
    block: str
    criterion: str
    pass_status: bool
    observed: str
    expected: str
    rejection_reason: str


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


def _split_semicolon(value: str) -> list[str]:
    return [item.strip() for item in str(value).split(";") if item.strip()]


def _split_comma(value: str) -> list[str]:
    return [item.strip() for item in str(value).split(",") if item.strip()]


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y", "pass"}


def _source_key(block: str) -> str:
    return "provenance_type" if block == "mechanosensitive_channel" else "source_type"


def _source_values(block: str, rows: list[dict[str, Any]]) -> set[str]:
    key = _source_key(block)
    return {str(row.get(key, "")).strip() for row in rows if str(row.get(key, "")).strip()}


def _has_synthetic_marker(values: Iterable[str]) -> bool:
    joined = ";".join(values).lower()
    return any(marker in joined for marker in SYNTHETIC_MARKERS)


def _required_template_fields(template_path: Path) -> list[str]:
    if not template_path.exists():
        return []
    with template_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        return next(reader, [])


def _manifest_rows() -> list[dict[str, Any]]:
    return read_csv(DN53_MANIFEST)


def _negative_controls_by_block() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {block: [] for block in REQUIRED_BLOCKS}
    for row in read_csv(DN53_NEGATIVE_CONTROLS):
        block = row.get("block", "")
        if block in out:
            out[block].append(row.get("control_name", ""))
    return out


def _splits_by_block() -> dict[str, dict[str, Any]]:
    return {row.get("block", ""): row for row in read_csv(DN53_SPLITS)}


def _numeric_set(rows: list[dict[str, Any]], field: str) -> set[str]:
    values: set[str] = set()
    for row in rows:
        value = str(row.get(field, "")).strip()
        if value:
            try:
                values.add(f"{float(value):.8g}")
            except ValueError:
                values.add(value)
    return values


def _expected_numeric_values(requirement: str, label: str) -> set[str]:
    parts = [part.strip() for part in str(requirement).split(";") if part.strip()]
    selected: list[str] = []
    active = False
    for part in parts:
        if "=" in part:
            key, value = part.split("=", 1)
            active = key.strip().lower() == label.lower()
            if active:
                selected.append(value.strip())
        elif active:
            selected.append(part.strip())
    out: set[str] = set()
    for item in selected:
        if item.lower() == "not applicable":
            return {"not applicable"}
        try:
            out.add(f"{float(item):.8g}")
        except ValueError:
            out.add(item)
    return out


def _field_presence_pass(rows: list[dict[str, Any]], required_fields: list[str]) -> tuple[bool, str]:
    if not rows:
        return False, "missing_rows"
    missing_columns = [field for field in required_fields if field not in rows[0]]
    missing_values = sorted(
        {
            field
            for field in required_fields
            if field in rows[0] and any(str(row.get(field, "")).strip() == "" for row in rows)
        }
    )
    reasons: list[str] = []
    if missing_columns:
        reasons.append(f"missing_columns:{'|'.join(missing_columns)}")
    if missing_values:
        reasons.append(f"missing_values:{'|'.join(missing_values)}")
    return not reasons, ";".join(reasons)


def _units_pass(block: str, rows: list[dict[str, Any]]) -> tuple[bool, str]:
    if not rows:
        return False, "missing_rows"
    checks = {
        "acoustic_dose": {"pressure_unit": {"kPa"}},
        "mechanosensitive_channel": {
            "channel_density_unit": {"S/m2"},
            "membrane_area_unit": {"um2"},
            "reversal_potential_unit": {"mV"},
            "pressure_unit": {"kPa"},
            "tau_unit": {"ms"},
            "current_output_unit": {"pA"},
        },
    }
    required = checks.get(block)
    if required is None:
        return True, "unit_check_not_explicit_for_block"
    failures = []
    for field, allowed in required.items():
        observed = {str(row.get(field, "")).strip() for row in rows}
        if not observed or not observed <= allowed:
            failures.append(f"{field}:{'|'.join(sorted(observed))}")
    return not failures, ";".join(failures)


def _provenance_pass(block: str, rows: list[dict[str, Any]], accepted: str) -> tuple[bool, str]:
    if not rows:
        return False, "missing_rows"
    values = _source_values(block, rows)
    accepted_values = set(_split_semicolon(accepted))
    if not values:
        return False, "missing_provenance"
    if _has_synthetic_marker(values):
        return False, f"synthetic_or_software_path_provenance:{'|'.join(sorted(values))}"
    unexpected = values - accepted_values
    if unexpected:
        return False, f"unexpected_provenance:{'|'.join(sorted(unexpected))}"
    return True, ";".join(sorted(values))


def _coverage_pass(block: str, rows: list[dict[str, Any]], requirement: str) -> tuple[bool, str, str]:
    if not rows:
        return False, "missing_rows", requirement
    if "not applicable" in requirement.lower():
        return True, "not_applicable", requirement
    mapping = {
        "pressure": ["local_pressure_kpa", "dn_mean_pressure_kpa", "pressure_half_activation_kpa"],
        "PRF": ["prf_hz"],
        "duty": ["duty_cycle"],
        "duration": ["sonication_duration_ms", "exposure_duration_ms"],
    }
    failures: list[str] = []
    observed_parts: list[str] = []
    for label, fields in mapping.items():
        expected = _expected_numeric_values(requirement, label)
        if not expected or expected == {"not applicable"}:
            continue
        observed: set[str] = set()
        for field in fields:
            observed |= _numeric_set(rows, field)
        observed_parts.append(f"{label}={','.join(sorted(observed))}")
        if not expected <= observed:
            failures.append(f"missing_{label}:{','.join(sorted(expected - observed))}")
    return not failures, ";".join(observed_parts), ";".join(failures) or requirement


def _negative_controls_pass(block: str, rows: list[dict[str, Any]], expected_controls: list[str]) -> tuple[bool, str, str]:
    if not expected_controls:
        return True, "not_required", ""
    fields = ("control_name", "control_label", "condition", "negative_control", "evidence_note")
    observed_tokens: set[str] = set()
    for row in rows:
        for field in fields:
            value = str(row.get(field, "")).strip()
            if value:
                observed_tokens.add(value)
        for bool_field in ("sham_matched", "auditory_control_matched", "somatosensory_control_matched", "offtarget_stimulation_control"):
            if _truthy(row.get(bool_field, "")):
                observed_tokens.add(bool_field)
    observed_blob = " | ".join(sorted(observed_tokens)).lower()
    missing = []
    synonyms = {
        "sham": ("sham", "sham_matched"),
        "auditory matched": ("auditory", "auditory_control_matched"),
        "somatosensory matched": ("somatosensory", "somatosensory_control_matched"),
        "off-target": ("off-target", "offtarget", "offtarget_stimulation_control"),
        "Normal+TUS": ("normal+tus", "normal tus", "healthy-cost"),
    }
    for control in expected_controls:
        needles = synonyms.get(control, (control,))
        if not any(needle.lower() in observed_blob for needle in needles):
            missing.append(control)
    return not missing, ";".join(sorted(observed_tokens)), "missing_controls:" + "|".join(missing) if missing else ""


def _heldout_split_pass(block: str, rows: list[dict[str, Any]], split_spec: dict[str, Any]) -> tuple[bool, str]:
    if not rows:
        return False, "missing_rows"
    if not _truthy(split_spec.get("locked_before_model_fit", "false")):
        return False, "dn53_split_not_locked"
    values = {str(row.get("split", "")).strip().lower() for row in rows if str(row.get("split", "")).strip()}
    if values:
        if {"train", "heldout"} <= values:
            return True, "train_and_heldout_present"
        return False, f"split_values_incomplete:{'|'.join(sorted(values))}"
    dataset_values = {
        str(row.get("validation_status", "")).strip().lower()
        for row in rows
        if str(row.get("validation_status", "")).strip()
    }
    if any("heldout" in value or "split" in value for value in dataset_values):
        return True, "validation_status_mentions_split"
    return False, "missing_train_heldout_split"


def audit_data_pack(data_pack_dir: Path) -> tuple[list[BlockComplianceAudit], list[CriterionAudit]]:
    manifest = _manifest_rows()
    negative_by_block = _negative_controls_by_block()
    split_by_block = _splits_by_block()
    block_audits: list[BlockComplianceAudit] = []
    criteria: list[CriterionAudit] = []
    for row in manifest:
        block = row["block"]
        template_file = row["target_template"]
        template_path = Path(data_pack_dir) / template_file
        rows = read_csv(template_path)
        required_fields = _required_template_fields(DN50_DIR / template_file)
        row_count = len(rows)
        minimum = int(row["minimum_real_rows"])
        row_pass = row_count >= minimum
        field_pass, field_reason = _field_presence_pass(rows, required_fields)
        unit_pass, unit_reason = _units_pass(block, rows)
        prov_pass, prov_reason = _provenance_pass(block, rows, row["accepted_provenance"])
        coverage_pass, coverage_observed, coverage_reason = _coverage_pass(block, rows, row["required_parameter_coverage"])
        negative_pass, negative_observed, negative_reason = _negative_controls_pass(block, rows, negative_by_block.get(block, []))
        heldout_pass, heldout_reason = _heldout_split_pass(block, rows, split_by_block.get(block, {}))
        checks = {
            "row_count": (row_pass, str(row_count), f">={minimum}", "minimum_real_rows_not_met"),
            "required_fields": (field_pass, field_reason or "all_required_fields_present", "all template fields present and non-empty", field_reason),
            "units": (unit_pass, unit_reason, row["required_units"], unit_reason if not unit_pass else ""),
            "provenance": (prov_pass, prov_reason, row["accepted_provenance"], prov_reason if not prov_pass else ""),
            "parameter_coverage": (coverage_pass, coverage_observed, row["required_parameter_coverage"], coverage_reason if not coverage_pass else ""),
            "negative_controls": (negative_pass, negative_observed, row["required_control_coverage"], negative_reason),
            "heldout_split": (heldout_pass, heldout_reason, "train and heldout split locked before model fit", heldout_reason if not heldout_pass else ""),
        }
        for criterion, (passed, observed, expected, reason) in checks.items():
            criteria.append(
                CriterionAudit(
                    block=block,
                    criterion=criterion,
                    pass_status=bool(passed),
                    observed=observed,
                    expected=expected,
                    rejection_reason="" if passed else reason,
                )
            )
        pass_values = [value[0] for value in checks.values()]
        compliance_pass = all(pass_values)
        rejection_reasons = ";".join(
            f"{criterion}:{reason}"
            for criterion, (passed, _observed, _expected, reason) in checks.items()
            if not passed and reason
        )
        block_audits.append(
            BlockComplianceAudit(
                block=block,
                template_file=template_file,
                row_count=row_count,
                minimum_real_rows=minimum,
                row_count_pass=row_pass,
                required_fields_pass=field_pass,
                units_pass=unit_pass,
                provenance_pass=prov_pass,
                parameter_coverage_pass=coverage_pass,
                negative_controls_pass=negative_pass,
                heldout_split_pass=heldout_pass,
                compliance_pass=compliance_pass,
                status="pass" if compliance_pass else "blocked",
                rejection_reasons=rejection_reasons or "pass",
                downstream_gate_consumer=row["downstream_gate_consumer"],
            )
        )
    return block_audits, criteria


def build_summary(
    block_audits: list[BlockComplianceAudit],
    criteria: list[CriterionAudit],
    *,
    seed: int,
    data_pack_dir: Path,
) -> dict[str, Any]:
    compliance_pass_all = all(row.compliance_pass for row in block_audits)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "data_pack_dir": str(data_pack_dir),
        "claim_boundary": "real-data-pack compliance precheck only; no network rerun, no mechanism pass, no accepted windows",
        "block_count": len(block_audits),
        "criterion_count": len(criteria),
        "compliance_pass_count": sum(1 for row in block_audits if row.compliance_pass),
        "compliance_blocked_count": sum(1 for row in block_audits if not row.compliance_pass),
        "compliance_pass_all": compliance_pass_all,
        "blocked_blocks": [row.block for row in block_audits if not row.compliance_pass],
        "synthetic_or_software_path_detected": any(
            "synthetic_or_software_path" in row.rejection_reasons for row in block_audits
        ),
        "compliance_pass_counted_as_real_mechanism": False,
        "ready_for_real_biophysical_network_rerun": False,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "next_allowed_step": (
            "If all compliance blocks pass with an externally supplied real/validated data pack, rerun DN45/DN46, "
            "DN47, DN42/DN48, DN43, and DN49; DN54 itself must not invoke DN44 network rerun."
        ),
    }


def build_report(summary: dict[str, Any], block_audits: list[BlockComplianceAudit]) -> str:
    rows = "\n".join(
        f"| {row.block} | {row.row_count}/{row.minimum_real_rows} | {row.compliance_pass} | {row.status} | {row.downstream_gate_consumer} | {row.rejection_reasons} |"
        for row in block_audits
    )
    return f"""# DN54：真实数据包合规性预检

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN54 只检查外部数据包是否满足 DN53 的最小真实数据协议。它不运行网络、不生成数据、不产生 accepted window，也不把 compliance pass 写成真实机制 pass。

- compliance_pass_count: `{summary['compliance_pass_count']}/{summary['block_count']}`
- compliance_pass_all: `{summary['compliance_pass_all']}`
- ready_for_real_biophysical_network_rerun: `{summary['ready_for_real_biophysical_network_rerun']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`

## 2. Block 审计

| block | rows/minimum | compliance pass | status | downstream gate | rejection |
| --- | ---: | --- | --- | --- | --- |
{rows}

## 3. 解释边界

即使 `compliance_pass_all = true`，也只说明数据包可进入 DN45/DN46、DN47、DN42/DN48、DN43 和 DN49 的上游真实机制 gate；DN54 不得直接触发 DN44，也不得宣称 DN direct TUS 已实现真实生物物理双向调控。
"""


def build_boundary(summary: dict[str, Any]) -> str:
    return f"""# DN54 机制边界

Generated UTC: `{summary['generated_at_utc']}`

- DN54 是合规性预检器，不是机制校准器。
- DN54 不生成 synthetic/software/example rows。
- DN54 不运行 DN direct TUS 网络。
- DN54 不产生 accepted stimulation windows。
- 当前 `ready_for_real_biophysical_network_rerun = false`。
- 当前 `mechanism_calibrated_accepted_count = 0`。
- compliance pass 只允许进入上游 gate 复审，不能替代 DN_E/DN_I_local/DN_I_NO 真实响应、TRPC6/Piezo 真实通道拟合或声场/安全实证。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    data_pack_dir: Path = DN50_DIR,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data_pack_dir = Path(data_pack_dir)
    block_audits, criteria = audit_data_pack(data_pack_dir)
    summary = build_summary(block_audits, criteria, seed=seed, data_pack_dir=data_pack_dir)
    outputs = {
        "block_compliance": write_csv(output_dir / "dn54_block_compliance_audit.csv", [asdict(row) for row in block_audits]),
        "criterion_compliance": write_csv(output_dir / "dn54_criterion_compliance_audit.csv", [asdict(row) for row in criteria]),
        "summary": str(output_dir / "dn54_real_data_pack_compliance_summary.json"),
        "report": str(output_dir / "dn54_real_data_pack_compliance_report_zh.md"),
        "boundary": str(output_dir / "dn54_real_data_pack_compliance_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report(summary, block_audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_files": {
                "dn53_manifest": str(DN53_MANIFEST),
                "dn53_negative_controls": str(DN53_NEGATIVE_CONTROLS),
                "dn53_validation_splits": str(DN53_SPLITS),
                "data_pack_dir": str(data_pack_dir),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--data-pack-dir", type=Path, default=DN50_DIR)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed), data_pack_dir=args.data_pack_dir)
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
