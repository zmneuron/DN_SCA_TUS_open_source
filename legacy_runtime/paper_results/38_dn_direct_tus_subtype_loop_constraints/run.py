#!/usr/bin/env python3
"""DN inhibitory subtype and PC-DN-IO loop constraint contract."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "38_dn_direct_tus_subtype_loop_constraints"
MODULE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 380001


@dataclass(frozen=True)
class ConstraintField:
    constraint_table: str
    field_name: str
    unit: str
    required: bool
    role: str
    acceptance_criterion: str


@dataclass(frozen=True)
class ConstraintAudit:
    constraint_table: str
    row_count: int
    required_fields_present: bool
    provenance_present: bool
    heldout_or_negative_control_present: bool
    gate_pass: bool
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
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def build_constraint_schema() -> list[ConstraintField]:
    fields = []
    for name, unit, role in (
        ("population", "category", "DN_E/DN_I_local/DN_I_NO/PC/IO identity"),
        ("count_or_fraction", "count or fraction", "cell-type proportion"),
        ("evidence_source", "citation/path", "provenance for cell fraction"),
        ("species_context", "text", "species and anatomical context"),
        ("validation_status", "category", "fixed/literature/calibrated/proxy"),
    ):
        fields.append(ConstraintField("dn_subtype_ratio_constraints", name, unit, True, role, "non-empty and source-traceable"))
    for name, unit, role in (
        ("source_population", "category", "presynaptic population"),
        ("target_population", "category", "postsynaptic population"),
        ("connection_probability", "fraction", "connection density"),
        ("weight_nS", "nS", "synaptic strength"),
        ("delay_ms", "ms", "loop timing"),
        ("synapse_type", "category", "AMPA/NMDA/GABA/etc."),
        ("evidence_source", "citation/path", "provenance for connection"),
        ("negative_control", "text/boolean", "shuffle/off-target/control evidence"),
    ):
        fields.append(ConstraintField("pc_dn_io_loop_constraints", name, unit, True, role, "non-empty and source-traceable"))
    return fields


def audit_table(rows: list[dict[str, Any]], table: str, required_fields: list[str]) -> ConstraintAudit:
    present = bool(rows) and all(field in rows[0] for field in required_fields)
    provenance = bool(rows) and any(row.get("evidence_source") for row in rows)
    negative = bool(rows) and any(str(row.get("negative_control", "")).lower() in {"true", "yes", "present"} for row in rows)
    reasons = []
    if not rows:
        reasons.append("missing_rows")
    if not present:
        reasons.append("missing_required_fields")
    if not provenance:
        reasons.append("missing_provenance")
    if table == "pc_dn_io_loop_constraints" and not negative:
        reasons.append("missing_negative_control")
    return ConstraintAudit(table, len(rows), present, provenance, negative, len(reasons) == 0, ";".join(reasons))


def audit_constraints(
    subtype_rows: list[dict[str, Any]] | None = None,
    loop_rows: list[dict[str, Any]] | None = None,
) -> list[ConstraintAudit]:
    subtype_rows = subtype_rows or []
    loop_rows = loop_rows or []
    return [
        audit_table(
            subtype_rows,
            "dn_subtype_ratio_constraints",
            ["population", "count_or_fraction", "evidence_source", "species_context", "validation_status"],
        ),
        audit_table(
            loop_rows,
            "pc_dn_io_loop_constraints",
            ["source_population", "target_population", "connection_probability", "weight_nS", "delay_ms", "synapse_type", "evidence_source", "negative_control"],
        ),
    ]


def build_summary(audits: list[ConstraintAudit], *, seed: int) -> dict[str, Any]:
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "constraint contract only; DN_I_local/DN_I_NO and PC-DN-IO remain proxy until evidence tables pass",
        "all_constraint_gates_pass": all(row.gate_pass for row in audits),
        "gate_status": {row.constraint_table: row.gate_pass for row in audits},
        "rejection_by_table": {row.constraint_table: row.rejection_reasons for row in audits},
        "next_required_data": [
            "DN inhibitory subtype proportion evidence",
            "PC-DN and DN-IO/IO-DN connectivity with weights/delays",
            "negative controls for loop contribution to rebound",
        ],
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    return f"""# DN38 DN_I_local / DN_I_NO 与 PC-DN-IO 约束合同

Generated UTC: `{summary['generated_at_utc']}`

## 结论

DN38 把 DN_I_local / DN_I_NO 分型比例和 PC-DN-IO 闭环从功能 proxy 升级为证据守门项。当前 all_constraint_gates_pass = `{summary['all_constraint_gates_pass']}`。

在 subtype ratio 和 loop constraints 表未通过前，DN_I_local / DN_I_NO 仍只能写为功能 proxy，PC-DN-IO rebound 仍不能写作真实闭环预测。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = build_constraint_schema()
    audits = audit_constraints()
    summary = build_summary(audits, seed=seed)
    outputs = {
        "constraint_schema": write_csv(output_dir / "dn38_constraint_schema.csv", [asdict(row) for row in schema]),
        "constraint_audit": write_csv(output_dir / "dn38_constraint_audit.csv", [asdict(row) for row in audits]),
        "constraint_summary": str(output_dir / "dn38_constraint_summary.json"),
        "report": str(output_dir / "dn38_subtype_loop_constraints_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["constraint_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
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
