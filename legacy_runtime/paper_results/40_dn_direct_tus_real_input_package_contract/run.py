#!/usr/bin/env python3
"""DN-direct TUS real-input package contract.

DN39 identified the highest-value next step: do not run another proxy scan
until the upstream real inputs are packaged and audited.  DN40 defines that
package.  By default it is blocked because the current workspace does not yet
contain skull-aware acoustic maps, thermal/cavitation metrics, DN cell-type
response data, or matched confound controls.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "40_dn_direct_tus_real_input_package_contract"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 400001

DN39_SUMMARY = PROJECT_ROOT / "paper_results" / "39_dn_direct_tus_gate_level_evidence_matrix" / "dn39_gate_level_summary.json"


@dataclass(frozen=True)
class PackageField:
    block: str
    field_name: str
    unit: str
    required: bool
    biological_role: str
    acceptance_criterion: str
    literature_anchor: str


@dataclass(frozen=True)
class PackageAudit:
    block: str
    required_field_count: int
    present_required_field_count: int
    row_count_or_status: str
    gate_pass: bool
    rejection_reasons: str
    next_required_action: str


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


def build_package_schema() -> list[PackageField]:
    rows: list[PackageField] = []

    def add(block: str, name: str, unit: str, role: str, criterion: str, anchor: str, required: bool = True) -> None:
        rows.append(PackageField(block, name, unit, required, role, criterion, anchor))

    for name, unit, role, criterion in (
        ("acoustic_solver", "category", "solver provenance", "BabelBrain/k-Wave/OpenLIFU or equivalent recorded"),
        ("subject_or_atlas_id", "text", "anatomical context", "non-empty and traceable"),
        ("voxel_spacing_mm", "mm", "dose-map geometry", "three positive values"),
        ("carrier_frequency_hz", "Hz", "ultrasound carrier frequency", "positive"),
        ("pressure_map_path", "path", "local pressure field", "exists and unit declared"),
        ("pressure_unit", "category", "pressure unit", "Pa or kPa explicitly recorded"),
        ("dn_mask_path", "path", "DN target mask", "exists and aligns with pressure map"),
        ("pc_offtarget_mask_path", "path", "PC/off-target mask", "exists and aligns with pressure map"),
        ("dn_mean_pressure_kpa", "kPa", "DN local dose summary", "finite"),
        ("dn_p95_pressure_kpa", "kPa", "DN high-dose summary", "finite"),
        ("pc_offtarget_ratio", "fraction", "off-target exposure", "finite and below frozen threshold"),
        ("skull_model_present", "boolean", "skull-aware propagation", "true"),
        ("tissue_property_source", "citation/path", "acoustic medium parameters", "non-empty"),
    ):
        add("acoustic_dose", name, unit, role, criterion, "BabelBrain; k-Wave; OpenLIFU")

    for name, unit, role, criterion in (
        ("temperature_rise_c", "degC", "thermal safety", "finite and below threshold"),
        ("mechanical_index", "MI", "mechanical safety", "finite and below threshold"),
        ("thermal_index", "TI", "thermal index", "finite and below threshold"),
        ("derated_intensity_w_cm2", "W/cm2", "derated exposure", "finite"),
        ("cavitation_risk", "category/probability", "cavitation boundary", "low or quantified"),
        ("exposure_duration_ms", "ms", "sonication duration", "positive"),
        ("safety_threshold_source", "citation/path", "threshold provenance", "non-empty"),
    ):
        add("safety", name, unit, role, criterion, "k-Wave heating; BabelBrain thermal modeling")

    for name, unit, role, criterion in (
        ("cell_type", "category", "DN_E/DN_I_local/DN_I_NO identity", "all three cell types present"),
        ("network_state", "category", "Normal/SCA baseline", "explicitly recorded"),
        ("local_pressure_kpa", "kPa", "matched acoustic dose", "from acoustic_dose block"),
        ("prf_hz", "Hz", "pulse repetition frequency", "positive"),
        ("duty_cycle", "fraction", "duty cycle", "0 < duty <= 1"),
        ("baseline_rate_hz", "Hz", "pre-TUS firing", "measured"),
        ("stim_rate_hz", "Hz", "during-stim firing", "measured"),
        ("post_rate_hz", "Hz", "post-stim firing", "measured"),
        ("delta_rate_hz", "Hz", "cell response target", "present"),
        ("ca_response", "DeltaF/F or concentration", "Ca bridge", "present and unit declared"),
        ("rebound_index", "unitless", "post-stim rebound", "present"),
        ("burstiness", "unitless", "pattern risk", "present"),
        ("split", "train/heldout", "validation split", "heldout rows present"),
    ):
        add("cell_type_response", name, unit, role, criterion, "Yu 2021; Yoo 2022; Zadeh 2024")

    for name, unit, role, criterion in (
        ("sham_matched", "boolean", "zero-dose control", "true"),
        ("auditory_control_matched", "boolean", "auditory confound control", "true"),
        ("sound_masking_or_recording", "text", "auditory control provenance", "non-empty"),
        ("offtarget_stimulation_control", "boolean", "target specificity", "true or justified"),
        ("control_session_id", "text", "paired control traceability", "non-empty"),
    ):
        add("confound_controls", name, unit, role, criterion, "Braun 2024; Kosnoff 2026")

    return rows


def _required_by_block(schema: list[PackageField]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for field in schema:
        if field.required:
            out.setdefault(field.block, []).append(field.field_name)
    return out


def _present_required_count(required: list[str], rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    return sum(
        1
        for field in required
        if all(str(row.get(field, "")).strip() not in {"", "None", "nan"} for row in rows)
    )


def _has_true(rows: list[dict[str, Any]], field: str) -> bool:
    return any(str(row.get(field, "")).strip().lower() == "true" for row in rows)


def audit_package(
    schema: list[PackageField],
    *,
    acoustic_rows: list[dict[str, Any]] | None = None,
    safety_rows: list[dict[str, Any]] | None = None,
    response_rows: list[dict[str, Any]] | None = None,
    control_rows: list[dict[str, Any]] | None = None,
) -> list[PackageAudit]:
    acoustic_rows = acoustic_rows or []
    safety_rows = safety_rows or []
    response_rows = response_rows or []
    control_rows = control_rows or []
    required = _required_by_block(schema)
    blocks = {
        "acoustic_dose": acoustic_rows,
        "safety": safety_rows,
        "cell_type_response": response_rows,
        "confound_controls": control_rows,
    }
    audits: list[PackageAudit] = []
    for block, rows in blocks.items():
        req = required[block]
        present_count = _present_required_count(req, rows)
        reasons: list[str] = []
        if not rows:
            reasons.append("missing_rows")
        if present_count < len(req):
            reasons.append("missing_required_fields")
        if block == "acoustic_dose" and rows:
            if not _has_true(rows, "skull_model_present"):
                reasons.append("skull_model_missing")
            if not _has_true(rows, "dn_mask_path_exists") and "dn_mask_path_exists" in rows[0]:
                reasons.append("dn_mask_not_confirmed")
        if block == "safety" and rows:
            required_metrics = {"temperature_rise_c", "mechanical_index", "thermal_index", "cavitation_risk"}
            if any(all(str(row.get(metric, "")).strip() == "" for row in rows) for metric in required_metrics):
                reasons.append("safety_metrics_incomplete")
        if block == "cell_type_response" and rows:
            cell_types = {row.get("cell_type") for row in rows}
            if not {"DN_E", "DN_I_local", "DN_I_NO"} <= cell_types:
                reasons.append("missing_dn_cell_types")
            if not any(str(row.get("split", "")).lower() == "heldout" for row in rows):
                reasons.append("missing_heldout_split")
        if block == "confound_controls" and rows:
            if not _has_true(rows, "sham_matched"):
                reasons.append("missing_sham_control")
            if not _has_true(rows, "auditory_control_matched"):
                reasons.append("missing_auditory_control")
        audits.append(
            PackageAudit(
                block=block,
                required_field_count=len(req),
                present_required_field_count=present_count,
                row_count_or_status=str(len(rows)),
                gate_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
                next_required_action={
                    "acoustic_dose": "Provide skull-aware acoustic map with DN and PC/off-target masks.",
                    "safety": "Provide temperature rise, MI/TI, derated intensity, and cavitation risk.",
                    "cell_type_response": "Provide DN36-compatible DN_E/DN_I_local/DN_I_NO calcium/ephys rows.",
                    "confound_controls": "Provide matched sham plus auditory/somatosensory controls.",
                }[block],
            )
        )
    return audits


def build_summary(audits: list[PackageAudit], schema: list[PackageField], *, seed: int) -> dict[str, Any]:
    dn39 = {}
    if DN39_SUMMARY.exists():
        dn39 = json.loads(DN39_SUMMARY.read_text(encoding="utf-8"))
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real-input contract only; no real biophysical DN direct TUS run without package pass",
        "schema_field_count": len(schema),
        "block_gate_status": {audit.block: audit.gate_pass for audit in audits},
        "all_real_input_blocks_pass": all(audit.gate_pass for audit in audits),
        "blocked_blocks": [audit.block for audit in audits if not audit.gate_pass],
        "rejection_by_block": {audit.block: audit.rejection_reasons for audit in audits},
        "dn39_full_mechanism_ready": dn39.get("full_mechanism_calibration_ready", False),
        "mechanism_calibrated_accepted_count": 0,
        "next_step_after_pass": "DN41_channel_parameter_fit_interface and DN42_cell_type_response_data_ingest",
        "interpretation": (
            "DN40 freezes the real-input boundary. If any required block is missing, downstream DN network "
            "runs remain proxy/construction-level only."
        ),
    }


def build_report_zh(summary: dict[str, Any], audits: list[PackageAudit]) -> str:
    audit_rows = "\n".join(
        f"| {row.block} | {row.gate_pass} | {row.present_required_field_count}/{row.required_field_count} | {row.rejection_reasons} | {row.next_required_action} |"
        for row in audits
    )
    return f"""# DN40 real-input package contract

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN40 定义真实生物物理运行前必须具备的输入包。当前：

- all_real_input_blocks_pass: `{summary['all_real_input_blocks_pass']}`
- blocked_blocks: `{';'.join(summary['blocked_blocks'])}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，现在不能运行或宣称真实机制校准后的 DN direct TUS 双向调控；只能继续保留为 construction-level/proxy 结果。

## 2. Block audit

| block | gate pass | required fields present | rejection | next action |
| --- | --- | ---: | --- | --- |
{audit_rows}

## 3. 解释边界

DN40 的作用不是产生新图或新参数窗口，而是把“真实机制输入”冻结成合同。缺少 skull-aware 声场、安全指标、DN 细胞响应或 sham/auditory controls 时，后续网络不得产生 mechanism-calibrated accepted window。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN40 真实输入包边界

Generated UTC: `{summary['generated_at_utc']}`

- acoustic dose、safety、cell-type response、confound controls 四个 block 必须全部通过。
- 缺任何一个 block，DN direct TUS 结果只能写作 construction-level。
- 不允许用 DN34 demo pressure 或 DN30 proxy polarity 替代真实输入包。
- 通过 DN40 后，才进入 DN41 channel parameter fit 与 DN42 response data ingest。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = build_package_schema()
    audits = audit_package(schema)
    summary = build_summary(audits, schema, seed=seed)
    outputs = {
        "package_schema": write_csv(output_dir / "dn40_real_input_package_schema.csv", [asdict(row) for row in schema]),
        "package_audit": write_csv(output_dir / "dn40_real_input_package_audit.csv", [asdict(row) for row in audits]),
        "summary": str(output_dir / "dn40_real_input_package_summary.json"),
        "report": str(output_dir / "dn40_real_input_package_contract_report_zh.md"),
        "boundary": str(output_dir / "dn40_real_input_package_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_dn39_summary": str(DN39_SUMMARY),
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
