#!/usr/bin/env python3
"""DN-direct TUS subtype-ratio and PC-DN-IO loop evidence ingest.

DN43 upgrades the empty DN38 contracts into a real evidence ingest layer.
It remains conservative: subtype proportions and loop connectivity only pass
when they are supported by real provenance such as literature-curated,
experimental-tracing, anatomical-dataset, or validated-high-fidelity-model
sources. Synthetic rows are allowed only for software-path testing and never
count as real evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "43_dn_direct_tus_subtype_loop_evidence_ingest"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 430001
DEFAULT_SUBTYPE_INPUT = MODULE_DIR / "dn_subtype_ratio_evidence.csv"
DEFAULT_LOOP_INPUT = MODULE_DIR / "dn_pc_dn_io_loop_evidence.csv"

DN38_SUMMARY = PROJECT_ROOT / "paper_results" / "38_dn_direct_tus_subtype_loop_constraints" / "dn38_constraint_summary.json"
DN42_SUMMARY = PROJECT_ROOT / "paper_results" / "42_dn_direct_tus_cell_type_response_data_ingest" / "dn42_cell_type_response_ingest_summary.json"

REAL_SUBTYPE_SOURCE_TYPES = {
    "literature_curated",
    "experimental_tracing",
    "anatomical_dataset",
    "validated_atlas_model",
}

REAL_LOOP_SOURCE_TYPES = {
    "literature_curated",
    "experimental_tracing",
    "anatomical_dataset",
    "validated_high_fidelity_model",
}

REQUIRED_SUBTYPE_POPULATIONS = ("DN_E", "DN_I_local", "DN_I_NO")
REQUIRED_LOOP_EDGES = (
    ("PC", "DN_E", "GABA_A"),
    ("DN_I_NO", "IO", "GABA_A"),
    ("IO", "PC", "AMPA"),
)

REFERENCE_URLS = {
    "Sox14_2019_PMC": "https://pmc.ncbi.nlm.nih.gov/articles/PMC6706002/",
    "CN_Microcircuitry_2011_PMC": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3167109/",
    "Bidirectional_DCN_Modulation_2018_PMC": "https://pmc.ncbi.nlm.nih.gov/articles/PMC5862060/",
    "Dentate_DN_Review_2024_Springer": "https://link.springer.com/article/10.1007/s00701-024-06104-z",
    "Feedback_Control_Olivocerebellar_Loop_2022_Springer": "https://link.springer.com/rwe/10.1007/978-3-030-23810-0_45",
    "DN_Neurology_2024": "https://www.neurology.org/doi/10.1212/WNL.0000000000209636",
}


@dataclass(frozen=True)
class SubtypeEvidenceField:
    population: str
    count_or_fraction: str
    evidence_source: str
    species_context: str
    brain_region_context: str
    functional_role: str
    distinct_parameters: str
    validation_status: str
    source_type: str
    experiment_or_model_id: str
    confidence_interval: str
    evidence_note: str


@dataclass(frozen=True)
class LoopEvidenceField:
    source_population: str
    target_population: str
    connection_probability: str
    weight_nS: str
    delay_ms: str
    synapse_type: str
    receptor_or_mechanism: str
    connection_rule: str
    target_compartment: str
    spatial_rule: str
    evidence_source: str
    species_context: str
    brain_region_context: str
    source_type: str
    experiment_or_model_id: str
    negative_control: str
    validation_status: str
    evidence_note: str


@dataclass(frozen=True)
class SubtypeEvidenceAudit:
    population: str
    row_count: int
    fraction_sum: float | str
    required_population_present: bool
    source_type_values: str
    allowed_real_provenance: bool
    validation_status_values: str
    ratio_range_ok: bool
    gate_pass: bool
    rejection_reasons: str


@dataclass(frozen=True)
class LoopEvidenceAudit:
    canonical_edge: str
    row_count: int
    canonical_edge_present: bool
    source_type_values: str
    allowed_real_provenance: bool
    negative_control_present: bool
    all_weights_positive: bool
    all_delays_positive: bool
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


def _float(row: dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, default))
    except (TypeError, ValueError):
        return default


def _bool(row: dict[str, Any], key: str) -> bool:
    return str(row.get(key, "")).strip().lower() in {"true", "1", "yes", "present"}


def build_subtype_schema() -> list[SubtypeEvidenceField]:
    rows: list[SubtypeEvidenceField] = []
    for population, role, note in (
        ("DN_E", "principal excitatory deep cerebellar output neuron", "DN excitatory output baseline ratio."),
        ("DN_I_local", "local inhibitory DN microcircuit neuron", "Local inhibition proxy must stay distinct from feedback."),
        ("DN_I_NO", "nucleo-olivary feedback inhibitory neuron", "Feedback subtype linked to IO modulation."),
    ):
        rows.append(
            SubtypeEvidenceField(
                population=population,
                count_or_fraction="fraction",
                evidence_source="literature or curated anatomical dataset",
                species_context="mouse or human with explicit species tagging",
                brain_region_context="dentate nucleus / deep cerebellar nuclei",
                functional_role=role,
                distinct_parameters="count, fraction, and source provenance must be independent",
                validation_status="literature_curated_or_experimental",
                source_type="literature_curated",
                experiment_or_model_id=f"{population}_ratio_evidence",
                confidence_interval="required if numeric estimate comes from a fit",
                evidence_note=note,
            )
        )
    return rows


def build_loop_schema() -> list[LoopEvidenceField]:
    rows: list[LoopEvidenceField] = []
    for source, target, synapse, note in (
        ("PC", "DN_E", "GABA_A", "Purkinje-to-DN inhibition gate."),
        ("DN_I_NO", "IO", "GABA_A", "Nucleo-olivary feedback gate."),
        ("IO", "PC", "AMPA", "Inferior olive to Purkinje excitatory return path."),
        ("shuffle_control", "shuffle_control", "identity", "Negative control / off-target control."),
    ):
        rows.append(
            LoopEvidenceField(
                source_population=source,
                target_population=target,
                connection_probability="0.0",
                weight_nS="0.0",
                delay_ms="0.0",
                synapse_type=synapse,
                receptor_or_mechanism="source/target-specific receptor or mechanism required",
                connection_rule="anatomical tracing or literature-curated loop evidence",
                target_compartment="soma or specified compartment",
                spatial_rule="microzone / pathway / tract relation explicitly tagged",
                evidence_source="literature or curated anatomical dataset",
                species_context="mouse, rat, primate, or human with explicit species tagging",
                brain_region_context="cerebellar cortex, dentate nucleus, or inferior olive",
                source_type="literature_curated" if source != "shuffle_control" else "anatomical_dataset",
                experiment_or_model_id=f"{source}_to_{target}_loop_evidence",
                negative_control="true" if source == "shuffle_control" else "false",
                validation_status="literature_curated_or_experimental",
                evidence_note=note,
            )
        )
    return rows


def _normalize_fraction(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return -1.0


def audit_subtype_rows(rows: list[dict[str, Any]] | None = None) -> tuple[list[SubtypeEvidenceAudit], dict[str, Any]]:
    rows = rows or []
    audits: list[SubtypeEvidenceAudit] = []
    by_population = {population: [row for row in rows if row.get("population") == population] for population in REQUIRED_SUBTYPE_POPULATIONS}
    for population in REQUIRED_SUBTYPE_POPULATIONS:
        part = by_population[population]
        source_types = sorted({str(row.get("source_type", "")).strip() for row in part if str(row.get("source_type", "")).strip()})
        validation_statuses = sorted({str(row.get("validation_status", "")).strip() for row in part if str(row.get("validation_status", "")).strip()})
        fractions = [_normalize_fraction(row.get("count_or_fraction")) for row in part]
        ratio_range_ok = bool(part) and all(0.0 <= value <= 1.0 for value in fractions)
        fraction_sum = sum(fractions) if fractions else 0.0
        allowed = bool(part) and all(source in REAL_SUBTYPE_SOURCE_TYPES for source in source_types)
        reasons: list[str] = []
        if not part:
            reasons.append("missing_rows")
        if not allowed:
            reasons.append("missing_real_provenance")
        if not ratio_range_ok:
            reasons.append("ratio_out_of_range")
        if not validation_statuses or any("proxy" in status.lower() or "synthetic" in status.lower() for status in validation_statuses):
            reasons.append("invalid_validation_status")
        if population == "DN_I_local" and not part:
            reasons.append("missing_dn_i_local")
        if population == "DN_I_NO" and not part:
            reasons.append("missing_dn_i_no")
        audits.append(
            SubtypeEvidenceAudit(
                population=population,
                row_count=len(part),
                fraction_sum=round(fraction_sum, 6) if part else "",
                required_population_present=bool(part),
                source_type_values=";".join(source_types),
                allowed_real_provenance=allowed,
                validation_status_values=";".join(validation_statuses),
                ratio_range_ok=ratio_range_ok,
                gate_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
            )
        )
    summary = {
        "row_count": len(rows),
        "required_population_coverage": {audit.population: audit.required_population_present for audit in audits},
        "allowed_real_provenance_all": all(audit.allowed_real_provenance for audit in audits),
        "gate_pass_all": all(audit.gate_pass for audit in audits),
        "fraction_sum_total": round(sum(_normalize_fraction(row.get("count_or_fraction")) for row in rows), 6) if rows else 0.0,
    }
    return audits, summary


def audit_loop_rows(rows: list[dict[str, Any]] | None = None) -> tuple[list[LoopEvidenceAudit], dict[str, Any]]:
    rows = rows or []
    audits: list[LoopEvidenceAudit] = []
    row_keys = {
        (
            str(row.get("source_population", "")).strip(),
            str(row.get("target_population", "")).strip(),
            str(row.get("synapse_type", "")).strip(),
        )
        for row in rows
    }
    source_types = sorted({str(row.get("source_type", "")).strip() for row in rows if str(row.get("source_type", "")).strip()})
    allowed = bool(rows) and all(source in REAL_LOOP_SOURCE_TYPES for source in source_types)
    negative_control_present = any(_bool(row, "negative_control") for row in rows)
    all_weights_positive = all(_float(row, "weight_nS") >= 0.0 for row in rows) if rows else False
    all_delays_positive = all(_float(row, "delay_ms") >= 0.0 for row in rows) if rows else False
    for source, target, synapse in REQUIRED_LOOP_EDGES:
        present = (source, target, synapse) in row_keys
        reasons: list[str] = []
        if not rows:
            reasons.append("missing_rows")
        if not present:
            reasons.append("missing_required_edge")
        if not allowed:
            reasons.append("missing_real_provenance")
        if not negative_control_present:
            reasons.append("missing_negative_control")
        if not all_weights_positive:
            reasons.append("invalid_weight")
        if not all_delays_positive:
            reasons.append("invalid_delay")
        audits.append(
            LoopEvidenceAudit(
                canonical_edge=f"{source}->{target}:{synapse}",
                row_count=len(rows),
                canonical_edge_present=present,
                source_type_values=";".join(source_types),
                allowed_real_provenance=allowed,
                negative_control_present=negative_control_present,
                all_weights_positive=all_weights_positive,
                all_delays_positive=all_delays_positive,
                gate_pass=len(reasons) == 0,
                rejection_reasons=";".join(reasons),
            )
        )
    summary = {
        "row_count": len(rows),
        "canonical_edge_coverage": {audit.canonical_edge: audit.canonical_edge_present for audit in audits},
        "allowed_real_provenance_all": allowed,
        "negative_control_present": negative_control_present,
        "gate_pass_all": all(audit.gate_pass for audit in audits),
    }
    return audits, summary


def build_summary(
    subtype_audits: list[SubtypeEvidenceAudit],
    loop_audits: list[LoopEvidenceAudit],
    subtype_summary: dict[str, Any],
    loop_summary: dict[str, Any],
    *,
    seed: int,
    subtype_input: Path,
    loop_input: Path,
) -> dict[str, Any]:
    dn38 = {}
    dn42 = {}
    if DN38_SUMMARY.exists():
        dn38 = json.loads(DN38_SUMMARY.read_text(encoding="utf-8"))
    if DN42_SUMMARY.exists():
        dn42 = json.loads(DN42_SUMMARY.read_text(encoding="utf-8"))
    all_pass = all(audit.gate_pass for audit in subtype_audits) and all(audit.gate_pass for audit in loop_audits)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "subtype_input_path": str(subtype_input),
        "loop_input_path": str(loop_input),
        "claim_boundary": "subtype/loop evidence ingest only; no real DN loop calibration unless provenance and canonical edges pass",
        "dn38_all_constraint_gates_pass": dn38.get("all_constraint_gates_pass", False),
        "dn42_response_real_evidence_pass_all_cell_types": dn42.get("response_real_evidence_pass_all_cell_types", False),
        "subtype_block_pass": subtype_summary["gate_pass_all"],
        "loop_block_pass": loop_summary["gate_pass_all"],
        "all_evidence_blocks_pass": all_pass,
        "ready_for_DN44_integrated_rerun": False,
        "mechanism_calibrated_accepted_count": 0,
        "passed_subtype_populations": [audit.population for audit in subtype_audits if audit.gate_pass],
        "passed_loop_edges": [audit.canonical_edge for audit in loop_audits if audit.gate_pass],
        "blocked_subtype_populations": [audit.population for audit in subtype_audits if not audit.gate_pass],
        "blocked_loop_edges": [audit.canonical_edge for audit in loop_audits if not audit.gate_pass],
        "next_required_data": [
            "Real subtype-ratio evidence for DN_E / DN_I_local / DN_I_NO with provenance and quantitative fractions",
            "Real PC-DN-IO loop connectivity evidence with canonical edges and negative control",
            "Species-tagged anatomical or traced datasets; synthetic only for software tests",
        ],
    }


def build_report_zh(summary: dict[str, Any], subtype_audits: list[SubtypeEvidenceAudit], loop_audits: list[LoopEvidenceAudit]) -> str:
    subtype_rows = "\n".join(
        f"| {row.population} | {row.row_count} | {row.fraction_sum} | {row.source_type_values or 'missing'} | {row.gate_pass} | {row.rejection_reasons} |"
        for row in subtype_audits
    )
    loop_rows = "\n".join(
        f"| {row.canonical_edge} | {row.row_count} | {row.source_type_values or 'missing'} | {row.negative_control_present} | {row.gate_pass} | {row.rejection_reasons} |"
        for row in loop_audits
    )
    return f"""# DN43 subtype ratio and PC-DN-IO loop evidence ingest

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN43 不是新参数扫描，而是把 DN38 的空约束升级为真实证据接入层。当前：

- subtype block pass: `{summary['subtype_block_pass']}`
- loop block pass: `{summary['loop_block_pass']}`
- all evidence blocks pass: `{summary['all_evidence_blocks_pass']}`
- mechanism-calibrated accepted count: `{summary['mechanism_calibrated_accepted_count']}`

因此，当前仍不能把 DN_I_local / DN_I_NO 分型比例或 PC-DN-IO 闭环写成真实机制已校准结论。

## 2. Subtype ratio audit

| population | rows | fraction sum | provenance | gate pass | rejection |
| --- | ---: | ---: | --- | --- | --- |
{subtype_rows}

## 3. PC-DN-IO loop audit

| canonical edge | rows | provenance | negative control | gate pass | rejection |
| --- | ---: | --- | --- | --- | --- |
{loop_rows}

## 4. 文献边界

Subtype evidence 需要能明确区分 DN_E、DN_I_local、DN_I_NO 的比例、来源物种和脑区上下文。Loop evidence 需要明确 PC->DN、DN->IO、IO->PC 的方向、突触类型、负对照与 provenance。没有这些，任何 loop 或 subtype 解释都只能写作 proxy。
"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN43 subtype-loop evidence boundary

Generated UTC: `{summary['generated_at_utc']}`

- DN43 接受的是 subtype ratio 与 PC-DN-IO loop 的真实证据，不接受空合同。
- `synthetic` 数据只能用于软件测试，不能计为真实证据。
- 只要缺少 provenance、canonical edge 或 negative control，整个 block 必须 blocked。
- 即便 DN43 通过，也仍需与 DN40/DN41/DN42 一起通过后，才能考虑 DN44 真实机制网络重跑。
"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    subtype_input: Path = DEFAULT_SUBTYPE_INPUT,
    loop_input: Path = DEFAULT_LOOP_INPUT,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    subtype_rows = read_rows(Path(subtype_input))
    loop_rows = read_rows(Path(loop_input))
    subtype_audits, subtype_summary = audit_subtype_rows(subtype_rows)
    loop_audits, loop_summary = audit_loop_rows(loop_rows)
    summary = build_summary(
        subtype_audits,
        loop_audits,
        subtype_summary,
        loop_summary,
        seed=seed,
        subtype_input=Path(subtype_input),
        loop_input=Path(loop_input),
    )
    outputs = {
        "subtype_schema": write_csv(output_dir / "dn43_subtype_ratio_schema.csv", [asdict(row) for row in build_subtype_schema()]),
        "loop_schema": write_csv(output_dir / "dn43_pc_dn_io_loop_schema.csv", [asdict(row) for row in build_loop_schema()]),
        "subtype_audit": write_csv(output_dir / "dn43_subtype_ratio_evidence_audit.csv", [asdict(row) for row in subtype_audits]),
        "loop_audit": write_csv(output_dir / "dn43_pc_dn_io_loop_evidence_audit.csv", [asdict(row) for row in loop_audits]),
        "summary": str(output_dir / "dn43_subtype_loop_evidence_ingest_summary.json"),
        "report": str(output_dir / "dn43_subtype_loop_evidence_ingest_report_zh.md"),
        "boundary": str(output_dir / "dn43_subtype_loop_evidence_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, subtype_audits, loop_audits), encoding="utf-8")
    Path(outputs["boundary"]).write_text(build_boundary_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "subtype_input_path": str(subtype_input),
            "loop_input_path": str(loop_input),
            "source_files": {
                "dn38_summary": str(DN38_SUMMARY),
                "dn42_summary": str(DN42_SUMMARY),
            },
            "reference_urls": REFERENCE_URLS,
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--subtype-input", type=Path, default=DEFAULT_SUBTYPE_INPUT)
    parser.add_argument("--loop-input", type=Path, default=DEFAULT_LOOP_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        subtype_input=args.subtype_input,
        loop_input=args.loop_input,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
