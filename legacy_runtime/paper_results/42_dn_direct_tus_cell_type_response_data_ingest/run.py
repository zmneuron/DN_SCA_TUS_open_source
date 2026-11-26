#!/usr/bin/env python3
"""DN-direct TUS cell-type response data ingest.

DN42 joins the DN36 data contract with the DN37 response-surface fitter and
adds provenance gates.  A table can be schema-compatible but still not count as
real biophysical evidence unless its source is experimental or independently
validated high-fidelity model data with sham, auditory control, and heldout
validation.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "42_dn_direct_tus_cell_type_response_data_ingest"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 420001
DEFAULT_INPUT = MODULE_DIR / "dn_cell_type_response_data.csv"

DN36_RUN = PROJECT_ROOT / "paper_results" / "36_dn_direct_tus_cell_type_response_contract" / "run.py"
DN37_RUN = PROJECT_ROOT / "paper_results" / "37_dn_direct_tus_response_surface_fit_engine" / "run.py"
DN40_SUMMARY = PROJECT_ROOT / "paper_results" / "40_dn_direct_tus_real_input_package_contract" / "dn40_real_input_package_summary.json"
DN41_SUMMARY = PROJECT_ROOT / "paper_results" / "41_dn_direct_tus_channel_parameter_fit_interface" / "dn41_channel_fit_summary.json"

CELL_TYPES = ("DN_E", "DN_I_local", "DN_I_NO")
VALID_REAL_PROVENANCE = {"experimental_fit", "validated_high_fidelity_model"}


@dataclass(frozen=True)
class IngestAuditRow:
    cell_type: str
    data_rows: int
    unique_parameter_points: int
    provenance_status: str
    dn36_contract_pass: bool
    dn37_fit_status: str
    heldout_polarity_accuracy: float | str
    ca_rmse: float | str
    real_evidence_gate_pass: bool
    rejection_reasons: str


@dataclass(frozen=True)
class DatasetProvenanceRow:
    cell_type: str
    row_count: int
    source_type_values: str
    experiment_or_model_ids: str
    sham_matched_any: bool
    auditory_control_any: bool
    heldout_any: bool
    allowed_real_provenance: bool
    boundary_note: str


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


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def read_response_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _bool_value(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def build_dataset_provenance(rows: list[dict[str, Any]]) -> list[DatasetProvenanceRow]:
    out: list[DatasetProvenanceRow] = []
    for cell_type in CELL_TYPES:
        part = [row for row in rows if row.get("cell_type") == cell_type]
        source_values = sorted({str(row.get("source_type", "")).strip() for row in part if str(row.get("source_type", "")).strip()})
        ids = sorted({str(row.get("experiment_or_model_id", "")).strip() for row in part if str(row.get("experiment_or_model_id", "")).strip()})
        allowed = bool(part) and bool(source_values) and all(value in VALID_REAL_PROVENANCE for value in source_values)
        out.append(
            DatasetProvenanceRow(
                cell_type=cell_type,
                row_count=len(part),
                source_type_values=";".join(source_values),
                experiment_or_model_ids=";".join(ids),
                sham_matched_any=any(_bool_value(row.get("sham_matched")) for row in part),
                auditory_control_any=any(_bool_value(row.get("auditory_control_matched")) for row in part),
                heldout_any=any(str(row.get("split", "")).lower() == "heldout" for row in part),
                allowed_real_provenance=allowed,
                boundary_note=(
                    "Accepted real provenance."
                    if allowed
                    else "Missing experimental_fit or validated_high_fidelity_model provenance."
                ),
            )
        )
    return out


def _fit_float(value: Any) -> float | str:
    try:
        return float(value)
    except (TypeError, ValueError):
        return ""


def build_ingest_audit(rows: list[dict[str, Any]]) -> tuple[list[IngestAuditRow], list[DatasetProvenanceRow], dict[str, Any]]:
    dn36 = load_module(DN36_RUN, "dn36_for_dn42")
    dn37 = load_module(DN37_RUN, "dn37_for_dn42")
    dn36_audits = {audit.cell_type: audit for audit in dn36.audit_response_dataset(rows)}
    fit_rows, predictions, coeffs = dn37.fit_response_surfaces(rows)
    fit_by_cell = {row.cell_type: row for row in fit_rows}
    provenance = {row.cell_type: row for row in build_dataset_provenance(rows)}
    audits: list[IngestAuditRow] = []
    for cell_type in CELL_TYPES:
        contract = dn36_audits[cell_type]
        fit = fit_by_cell[cell_type]
        prov = provenance[cell_type]
        reasons: list[str] = []
        if not contract.fit_gate_pass:
            reasons.append(f"dn36_contract_failed:{contract.rejection_reasons}")
        if fit.fit_status != "pass_heldout_polarity":
            reasons.append(f"dn37_fit_failed:{fit.fit_status}")
        if not prov.allowed_real_provenance:
            reasons.append("missing_real_or_validated_provenance")
        if not prov.sham_matched_any:
            reasons.append("missing_sham_control")
        if not prov.auditory_control_any:
            reasons.append("missing_auditory_control")
        if not prov.heldout_any:
            reasons.append("missing_heldout_split")
        audits.append(
            IngestAuditRow(
                cell_type=cell_type,
                data_rows=contract.data_rows,
                unique_parameter_points=contract.unique_parameter_points,
                provenance_status=prov.source_type_values or "missing",
                dn36_contract_pass=contract.fit_gate_pass,
                dn37_fit_status=fit.fit_status,
                heldout_polarity_accuracy=_fit_float(fit.polarity_accuracy),
                ca_rmse=_fit_float(fit.ca_rmse),
                real_evidence_gate_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
            )
        )
    fit_payload = {
        "fit_rows": fit_rows,
        "predictions": predictions,
        "coefficients": coeffs,
    }
    return audits, list(provenance.values()), fit_payload


def build_summary(audits: list[IngestAuditRow], rows: list[dict[str, Any]], *, seed: int, input_path: Path) -> dict[str, Any]:
    dn40 = {}
    dn41 = {}
    if DN40_SUMMARY.exists():
        dn40 = json.loads(DN40_SUMMARY.read_text(encoding="utf-8"))
    if DN41_SUMMARY.exists():
        dn41 = json.loads(DN41_SUMMARY.read_text(encoding="utf-8"))
    all_pass = all(row.real_evidence_gate_pass for row in audits)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "input_path": str(input_path),
        "input_rows": len(rows),
        "claim_boundary": "cell-type response ingest only; no real DN response surface unless provenance and controls pass",
        "dn40_all_real_input_blocks_pass": dn40.get("all_real_input_blocks_pass", False),
        "dn41_all_default_currents_zero": dn41.get("all_default_currents_zero", True),
        "response_real_evidence_pass_all_cell_types": all_pass,
        "passed_cell_types": [row.cell_type for row in audits if row.real_evidence_gate_pass],
        "blocked_cell_types": [row.cell_type for row in audits if not row.real_evidence_gate_pass],
        "rejection_by_cell_type": {row.cell_type: row.rejection_reasons for row in audits},
        "may_generate_real_response_surface": all_pass,
        "may_run_mechanism_calibrated_network": False,
        "mechanism_calibrated_accepted_count": 0,
        "next_required_data": (
            "DN_E/DN_I_local/DN_I_NO response rows with source_type experimental_fit or "
            "validated_high_fidelity_model, sham, auditory control, and heldout split."
        ),
    }


def build_report_zh(summary: dict[str, Any], audits: list[IngestAuditRow]) -> str:
    rows = "\n".join(
        f"| {row.cell_type} | {row.data_rows} | {row.provenance_status} | {row.dn36_contract_pass} | {row.dn37_fit_status} | {row.real_evidence_gate_pass} | {row.rejection_reasons} |"
        for row in audits
    )
    return f"""# DN42 cell-type response data ingest

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN42 将 DN36 response schema 与 DN37 response-surface fitter 合并为真实/高保真数据接入层。当前：

- input rows: `{summary['input_rows']}`
- response_real_evidence_pass_all_cell_types: `{summary['response_real_evidence_pass_all_cell_types']}`
- blocked cell types: `{';'.join(summary['blocked_cell_types'])}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能把 DN30 proxy polarity 替换为真实 DN_E/DN_I_local/DN_I_NO TUS response surface。

## 2. Cell-type ingest audit

| cell type | rows | provenance | DN36 pass | DN37 fit | real evidence pass | rejection |
| --- | ---: | --- | --- | --- | --- | --- |
{rows}

## 3. 边界

只有 `source_type = experimental_fit` 或 `validated_high_fidelity_model`，并且 sham、auditory control、heldout split、delta_rate、Ca response、rebound 和 burstiness 均通过时，DN42 才允许生成真实响应面。合成数据只能用于软件测试，不能作为真实生物物理证据。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN42 细胞类型响应数据边界

Generated UTC: `{summary['generated_at_utc']}`

- DN42 是真实/高保真 DN 细胞响应数据接入层，不是新参数扫描。
- 缺数据时 response surface 仍 blocked。
- synthetic 数据只能验证软件路径，不能作为真实机制证据。
- 即便 DN42 通过，也仍需 DN40/DN41 和安全声场门控一起通过后才能进入真实机制网络运行。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED, input_path: Path = DEFAULT_INPUT) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = read_response_rows(Path(input_path))
    audits, provenance, fit_payload = build_ingest_audit(rows)
    summary = build_summary(audits, rows, seed=seed, input_path=Path(input_path))
    outputs = {
        "ingest_audit": write_csv(output_dir / "dn42_cell_type_response_ingest_audit.csv", [asdict(row) for row in audits]),
        "dataset_provenance": write_csv(output_dir / "dn42_dataset_provenance_audit.csv", [asdict(row) for row in provenance]),
        "fit_summary": write_csv(output_dir / "dn42_response_surface_fit_summary.csv", [asdict(row) for row in fit_payload["fit_rows"]]),
        "heldout_predictions": write_csv(output_dir / "dn42_heldout_predictions.csv", [asdict(row) for row in fit_payload["predictions"]]),
        "model_coefficients": write_csv(output_dir / "dn42_model_coefficients.csv", [asdict(row) for row in fit_payload["coefficients"]]),
        "summary": str(output_dir / "dn42_cell_type_response_ingest_summary.json"),
        "report": str(output_dir / "dn42_cell_type_response_data_ingest_report_zh.md"),
        "boundary": str(output_dir / "dn42_cell_type_response_data_boundary_zh.md"),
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
            "input_path": str(input_path),
            "source_modules": {
                "dn36": str(DN36_RUN),
                "dn37": str(DN37_RUN),
                "dn40_summary": str(DN40_SUMMARY),
                "dn41_summary": str(DN41_SUMMARY),
            },
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed), input_path=args.input)
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
