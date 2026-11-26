#!/usr/bin/env python3
"""DN57 real-trajectory gate scorer for DN-direct TUS.

DN57 is the first result-adjacent layer after DN56. It may score externally
generated real-biophysical trajectories against the DN56 schema and acceptance
criteria, but it does not run the network itself. If DN56 readiness is blocked
or if real trajectories are absent, DN57 remains blocked and produces zero
mechanism-calibrated accepted windows.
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


MODULE_NAME = "57_dn_direct_tus_real_trajectory_gate_scorer"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 570001

DN56_RUN = PROJECT_ROOT / "paper_results" / "56_dn_direct_tus_real_biophysical_network_rerun_protocol" / "run.py"
DEFAULT_DN56_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "56_dn_direct_tus_real_biophysical_network_rerun_protocol"
    / "dn56_real_biophysical_network_rerun_protocol_summary.json"
)
DEFAULT_DN56_SCHEMA = (
    PROJECT_ROOT
    / "paper_results"
    / "56_dn_direct_tus_real_biophysical_network_rerun_protocol"
    / "dn56_required_trajectory_schema.csv"
)
DEFAULT_DN56_CRITERIA = (
    PROJECT_ROOT
    / "paper_results"
    / "56_dn_direct_tus_real_biophysical_network_rerun_protocol"
    / "dn56_acceptance_criteria.csv"
)
DEFAULT_TRAJECTORIES = MODULE_DIR / "real_trajectory_input.csv"

REAL_PROVENANCE_VALUES = {"experimental_fit", "validated_high_fidelity_model", "real_biophysical_network_rerun"}
PROXY_MARKERS = ("synthetic", "demo", "proxy", "surrogate", "software_path")
REQUIRED_CONDITIONS = {"SCA+TUS", "SCA+sham", "Normal+TUS", "Normal+sham"}
REQUIRED_CELL_TYPES = {"DN_E", "DN_I_local", "DN_I_NO"}
DEFAULT_HEALTHY_COST_LIMIT = 0.15
DEFAULT_OFFTARGET_LIMIT = 0.20


@dataclass(frozen=True)
class TrajectoryInputAuditRow:
    audit_id: str
    pass_status: bool
    observed: str
    expected: str
    rejection_reason: str
    repair_action: str


@dataclass(frozen=True)
class GateScoreRow:
    condition_id: str
    criterion_id: str
    pass_status: bool
    observed_value: str
    pass_rule: str
    rejection_reason: str


@dataclass(frozen=True)
class CandidateWindowRow:
    condition_id: str
    pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    gate_pass_count: int
    gate_count: int
    accepted: bool
    rejection_reasons: str
    interpretation_boundary: str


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


def read_json(path: Path) -> dict[str, Any]:
    if not Path(path).exists():
        return {"_available": False, "_path": str(path)}
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    payload["_available"] = True
    payload["_path"] = str(path)
    return payload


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


def _float(value: Any, default: float = math.nan) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _has_proxy_marker(values: Iterable[str]) -> bool:
    blob = ";".join(str(value).lower() for value in values)
    return any(marker in blob for marker in PROXY_MARKERS)


def _condition_id(row: dict[str, Any]) -> str:
    return "|".join(
        [
            f"pressure={_float(row.get('local_pressure_kpa')):.8g}",
            f"prf={_float(row.get('prf_hz')):.8g}",
            f"duty={_float(row.get('duty_cycle')):.8g}",
            f"duration={_float(row.get('sonication_duration_ms')):.8g}",
        ]
    )


def required_schema_fields(schema_rows: list[dict[str, Any]]) -> list[str]:
    return [row["field"] for row in schema_rows if str(row.get("required", "")).lower() == "true"]


def build_input_audit(
    *,
    dn56_summary: dict[str, Any],
    schema_rows: list[dict[str, Any]],
    trajectory_rows: list[dict[str, Any]],
) -> list[TrajectoryInputAuditRow]:
    required_fields = required_schema_fields(schema_rows)
    observed_fields = set(trajectory_rows[0]) if trajectory_rows else set()
    missing_fields = sorted(field for field in required_fields if field not in observed_fields)
    conditions = {row.get("condition", "") for row in trajectory_rows}
    cell_types = {row.get("cell_type", "") for row in trajectory_rows}
    provenance_values = {
        str(row.get("provenance_type", row.get("source_type", ""))).strip()
        for row in trajectory_rows
        if str(row.get("provenance_type", row.get("source_type", ""))).strip()
    }
    source_values = {
        str(row.get("source_type", "")).strip()
        for row in trajectory_rows
        if str(row.get("source_type", "")).strip()
    }
    all_provenance_values = provenance_values | source_values
    real_provenance_pass = bool(trajectory_rows) and bool(provenance_values) and provenance_values <= REAL_PROVENANCE_VALUES
    rows = [
        TrajectoryInputAuditRow(
            "dn56_readiness",
            bool(dn56_summary.get("network_rerun_allowed", False)),
            str(dn56_summary.get("network_rerun_allowed", "missing")),
            "true",
            "" if dn56_summary.get("network_rerun_allowed", False) else "dn56_network_rerun_not_allowed",
            "Resolve DN54/DN55/DN49/DN44 readiness before trajectory scoring can produce accepted windows.",
        ),
        TrajectoryInputAuditRow(
            "trajectory_file_present",
            bool(trajectory_rows),
            str(len(trajectory_rows)),
            ">0 rows",
            "" if trajectory_rows else "missing_or_empty_trajectory_file",
            "Provide externally generated real-biophysical trajectory rows.",
        ),
        TrajectoryInputAuditRow(
            "trajectory_schema_fields",
            not missing_fields and bool(trajectory_rows),
            ";".join(sorted(observed_fields)),
            ";".join(required_fields),
            "" if not missing_fields and trajectory_rows else "missing_fields:" + "|".join(missing_fields),
            "Export trajectories with every DN56-required field.",
        ),
        TrajectoryInputAuditRow(
            "paired_conditions_present",
            REQUIRED_CONDITIONS <= conditions,
            ";".join(sorted(conditions)),
            ";".join(sorted(REQUIRED_CONDITIONS)),
            "" if REQUIRED_CONDITIONS <= conditions else "missing_conditions:" + "|".join(sorted(REQUIRED_CONDITIONS - conditions)),
            "Provide SCA+TUS, SCA+sham, Normal+TUS, and Normal+sham under paired seeds.",
        ),
        TrajectoryInputAuditRow(
            "dn_cell_types_separated",
            REQUIRED_CELL_TYPES <= cell_types,
            ";".join(sorted(cell_types)),
            ";".join(sorted(REQUIRED_CELL_TYPES)),
            "" if REQUIRED_CELL_TYPES <= cell_types else "missing_cell_types:" + "|".join(sorted(REQUIRED_CELL_TYPES - cell_types)),
            "Separate DN_E, DN_I_local, and DN_I_NO; aggregated DN_I is not accepted.",
        ),
        TrajectoryInputAuditRow(
            "real_trajectory_provenance",
            real_provenance_pass,
            ";".join(sorted(provenance_values)) or "missing",
            ";".join(sorted(REAL_PROVENANCE_VALUES)),
            "" if real_provenance_pass else "trajectory_provenance_not_real_or_validated",
            "Use experimental_fit, validated_high_fidelity_model, or real_biophysical_network_rerun provenance.",
        ),
        TrajectoryInputAuditRow(
            "proxy_marker_exclusion",
            not _has_proxy_marker(all_provenance_values),
            ";".join(sorted(all_provenance_values)) or "missing",
            "no synthetic/demo/proxy/surrogate/software_path markers",
            "" if not _has_proxy_marker(all_provenance_values) else "proxy_marker_detected",
            "Remove synthetic, demo, proxy, surrogate, and software-path rows from real scoring.",
        ),
    ]
    return rows


def _pick(rows: list[dict[str, Any]], condition: str, cell_type: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("condition") == condition and row.get("cell_type") == cell_type:
            return row
    return None


def _all_same_parameter(rows: list[dict[str, Any]]) -> bool:
    keys = ("local_pressure_kpa", "prf_hz", "duty_cycle", "sonication_duration_ms")
    values = {tuple(str(row.get(key, "")) for key in keys) for row in rows}
    return len(values) == 1


def score_candidate_group(condition_id: str, rows: list[dict[str, Any]]) -> tuple[list[GateScoreRow], CandidateWindowRow]:
    sca_tus_e = _pick(rows, "SCA+TUS", "DN_E")
    sca_sham_e = _pick(rows, "SCA+sham", "DN_E")
    normal_tus_e = _pick(rows, "Normal+TUS", "DN_E")
    normal_sham_e = _pick(rows, "Normal+sham", "DN_E")
    sca_tus_local = _pick(rows, "SCA+TUS", "DN_I_local")
    sca_sham_local = _pick(rows, "SCA+sham", "DN_I_local")
    normal_sham_local = _pick(rows, "Normal+sham", "DN_I_local")
    sca_tus_no = _pick(rows, "SCA+TUS", "DN_I_NO")
    sca_sham_no = _pick(rows, "SCA+sham", "DN_I_NO")

    gate_rows: list[GateScoreRow] = []

    def add(criterion: str, passed: bool, observed: str, rule: str, rejection: str) -> None:
        gate_rows.append(GateScoreRow(condition_id, criterion, passed, observed, rule, "" if passed else rejection))

    required_present = all(
        row is not None
        for row in (
            sca_tus_e,
            sca_sham_e,
            normal_tus_e,
            normal_sham_e,
            sca_tus_local,
            sca_sham_local,
            normal_sham_local,
            sca_tus_no,
            sca_sham_no,
        )
    )
    add("paired_minimum_rows", required_present, f"rows={len(rows)}", "all paired DN_E/DN_I_local/DN_I_NO rows present", "missing paired rows")
    add("parameter_pairing", _all_same_parameter(rows), "parameter_set_count=1" if _all_same_parameter(rows) else "parameter_set_count>1", "same pressure/PRF/duty/duration across paired rows", "unpaired parameter rows")

    if required_present:
        assert sca_tus_e is not None
        assert sca_sham_e is not None
        assert normal_tus_e is not None
        assert normal_sham_e is not None
        assert sca_tus_local is not None
        assert sca_sham_local is not None
        assert normal_sham_local is not None
        assert sca_tus_no is not None
        assert sca_sham_no is not None
        sca_tus_rate = _float(sca_tus_e.get("dn_e_firing_rate_hz"))
        sca_sham_rate = _float(sca_sham_e.get("dn_e_firing_rate_hz"))
        normal_sham_rate = _float(normal_sham_e.get("dn_e_firing_rate_hz"))
        rate_toward = abs(sca_tus_rate - normal_sham_rate) < abs(sca_sham_rate - normal_sham_rate)
        healthy_overshoot = sca_tus_rate < min(sca_sham_rate, normal_sham_rate) - 5.0
        add(
            "rate_toward_normal",
            rate_toward and not healthy_overshoot,
            f"SCA+TUS={sca_tus_rate:.3g};SCA+sham={sca_sham_rate:.3g};Normal+sham={normal_sham_rate:.3g}",
            "DN_E SCA+TUS closer to Normal+sham than SCA+sham",
            "DN_E not toward-normal or oversuppressed",
        )
        add(
            "burstiness_guard",
            _float(sca_tus_e.get("dn_e_burstiness")) <= _float(sca_sham_e.get("dn_e_burstiness")) + 1e-9,
            f"SCA+TUS={_float(sca_tus_e.get('dn_e_burstiness')):.3g};SCA+sham={_float(sca_sham_e.get('dn_e_burstiness')):.3g}",
            "DN_E burstiness not increased",
            "DN_E burstiness increased",
        )
        add(
            "rebound_guard",
            _float(sca_tus_e.get("dn_e_rebound_peak_hz")) <= _float(sca_sham_e.get("dn_e_rebound_peak_hz")) + 1e-9,
            f"SCA+TUS={_float(sca_tus_e.get('dn_e_rebound_peak_hz')):.3g};SCA+sham={_float(sca_sham_e.get('dn_e_rebound_peak_hz')):.3g}",
            "DN_E rebound not increased",
            "DN_E rebound increased",
        )
        local_guard = _float(sca_tus_local.get("dn_i_local_firing_rate_hz")) >= 0.8 * _float(normal_sham_local.get("dn_i_local_firing_rate_hz"))
        add(
            "dn_i_local_guardrail",
            local_guard,
            f"SCA+TUS={_float(sca_tus_local.get('dn_i_local_firing_rate_hz')):.3g};Normal+sham={_float(normal_sham_local.get('dn_i_local_firing_rate_hz')):.3g}",
            "DN_I_local not below 80% of Normal+sham",
            "DN_I_local guardrail failed",
        )
        add(
            "dn_i_no_feedback_guard",
            _float(sca_tus_no.get("dn_i_no_feedback_risk")) <= _float(sca_sham_no.get("dn_i_no_feedback_risk")) + 1e-9,
            f"SCA+TUS={_float(sca_tus_no.get('dn_i_no_feedback_risk')):.3g};SCA+sham={_float(sca_sham_no.get('dn_i_no_feedback_risk')):.3g}",
            "DN_I_NO feedback risk not increased",
            "DN_I_NO feedback risk increased",
        )
        add(
            "healthy_cost_guard",
            _float(normal_tus_e.get("normal_tus_healthy_cost_score")) <= DEFAULT_HEALTHY_COST_LIMIT,
            f"Normal+TUS={_float(normal_tus_e.get('normal_tus_healthy_cost_score')):.3g}",
            f"Normal+TUS healthy-cost <= {DEFAULT_HEALTHY_COST_LIMIT}",
            "Normal+TUS healthy-cost failed",
        )
        add(
            "offtarget_confound_guard",
            _float(sca_tus_e.get("offtarget_score")) <= DEFAULT_OFFTARGET_LIMIT,
            f"SCA+TUS={_float(sca_tus_e.get('offtarget_score')):.3g}",
            f"offtarget/confound score <= {DEFAULT_OFFTARGET_LIMIT}",
            "offtarget or sensory confound score too high",
        )
        add(
            "acoustic_safety_guard",
            _float(sca_tus_e.get("temperature_rise_c")) <= 1.0 and _float(sca_tus_e.get("mechanical_index")) <= 1.9,
            f"dT={_float(sca_tus_e.get('temperature_rise_c')):.3g};MI={_float(sca_tus_e.get('mechanical_index')):.3g}",
            "temperature rise <= 1 C and MI <= 1.9",
            "acoustic safety guard failed",
        )
        real_terms = all(
            not math.isnan(_float(sca_tus_e.get(field)))
            for field in ("trpc6_current_pA", "piezo_current_pA", "kca_ahp_current_pA", "t_type_ca_current_pA")
        )
        add(
            "real_mechanism_provenance_guard",
            real_terms,
            "TRPC6/Piezo/KCa/T-type numeric",
            "required mechanism current terms are present and numeric",
            "missing numeric mechanism current terms",
        )

    pass_count = sum(1 for row in gate_rows if row.pass_status)
    rejected = [row.criterion_id + ":" + row.rejection_reason for row in gate_rows if not row.pass_status]
    base = rows[0] if rows else {}
    candidate = CandidateWindowRow(
        condition_id=condition_id,
        pressure_kpa=_float(base.get("local_pressure_kpa")),
        prf_hz=_float(base.get("prf_hz")),
        duty_cycle=_float(base.get("duty_cycle")),
        sonication_duration_ms=_float(base.get("sonication_duration_ms")),
        gate_pass_count=pass_count,
        gate_count=len(gate_rows),
        accepted=bool(gate_rows) and pass_count == len(gate_rows),
        rejection_reasons=";".join(rejected),
        interpretation_boundary="mechanism-calibrated model window only if DN56 readiness and real trajectory provenance pass; no treatment claim",
    )
    return gate_rows, candidate


def score_trajectories(trajectory_rows: list[dict[str, Any]]) -> tuple[list[GateScoreRow], list[CandidateWindowRow]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in trajectory_rows:
        groups.setdefault(_condition_id(row), []).append(row)
    score_rows: list[GateScoreRow] = []
    candidate_rows: list[CandidateWindowRow] = []
    for condition_id, rows in sorted(groups.items()):
        gate_rows, candidate = score_candidate_group(condition_id, rows)
        score_rows.extend(gate_rows)
        candidate_rows.append(candidate)
    return score_rows, candidate_rows


def build_summary(
    input_audits: list[TrajectoryInputAuditRow],
    gate_scores: list[GateScoreRow],
    candidates: list[CandidateWindowRow],
    *,
    seed: int,
    source_paths: dict[str, str],
) -> dict[str, Any]:
    input_ready = all(row.pass_status for row in input_audits)
    accepted = [row for row in candidates if row.accepted] if input_ready else []
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real trajectory gate scorer only; no network generation, no therapy claim",
        "source_paths": source_paths,
        "input_audit_count": len(input_audits),
        "input_audit_pass_count": sum(1 for row in input_audits if row.pass_status),
        "input_audit_blocked_count": sum(1 for row in input_audits if not row.pass_status),
        "blocked_input_audits": [row.audit_id for row in input_audits if not row.pass_status],
        "trajectory_gate_scoring_performed": input_ready,
        "network_rerun_invoked": False,
        "candidate_window_count": len(candidates) if input_ready else 0,
        "mechanism_calibrated_accepted_count": len(accepted),
        "accepted_condition_ids": [row.condition_id for row in accepted],
        "rejected_condition_ids": [row.condition_id for row in candidates if not row.accepted] if input_ready else [],
        "synthetic_proxy_can_satisfy_scoring": False,
        "next_required_action": (
            "Provide DN56-ready real trajectory rows before scoring."
            if not input_ready
            else "Inspect accepted and rejected gate rows; accepted windows remain model-mechanism candidates, not treatment conclusions."
        ),
    }


def build_report_zh(
    summary: dict[str, Any],
    input_audits: list[TrajectoryInputAuditRow],
    candidates: list[CandidateWindowRow],
) -> str:
    audit_table = "\n".join(
        f"| {row.audit_id} | {row.pass_status} | {row.observed} | {row.rejection_reason or 'pass'} |"
        for row in input_audits
    )
    candidate_table = "\n".join(
        f"| {row.condition_id} | {row.gate_pass_count}/{row.gate_count} | {row.accepted} | {row.rejection_reasons or 'pass'} |"
        for row in candidates
    )
    if not candidate_table:
        candidate_table = "| no-scoring | 0/0 | False | input blocked |"
    return f"""# DN57：真实轨迹 full-gate 评分器

Generated UTC: `{summary['generated_at_utc']}`

## 1. 当前结论

DN57 只对外部生成的真实生物物理轨迹做 DN56 full-gate scoring，不运行网络，也不生成轨迹。当前状态：

- trajectory_gate_scoring_performed: `{summary['trajectory_gate_scoring_performed']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`
- blocked input audits: `{';'.join(summary['blocked_input_audits'])}`

因此，若 DN56 readiness 或真实轨迹缺失，DN57 只能给出 blocked audit，不能写成真实机制调控结果。

## 2. 输入审计

| audit | pass | observed | rejection |
| --- | --- | --- | --- |
{audit_table}

## 3. 候选窗口评分

| condition | gate pass | accepted | rejection |
| --- | ---: | --- | --- |
{candidate_table}

## 4. 边界

即使未来某个 condition 被 DN57 标记为 accepted，它也只能表示“通过 DN56 轨迹门控的机制校准建模候选窗口”；仍不能直接外推为治疗有效、临床有效或真实 DN 机制已被实验完全证明。"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN57 边界

Generated UTC: `{summary['generated_at_utc']}`

- DN57 是真实轨迹 gate scorer，不是网络 runner。
- 当前 `trajectory_gate_scoring_performed = {summary['trajectory_gate_scoring_performed']}`。
- 当前 `network_rerun_invoked = {summary['network_rerun_invoked']}`。
- 当前 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`。
- DN56 readiness 未通过时，DN57 不允许产生 accepted window。
- 缺少真实轨迹、缺少 DN_E/DN_I_local/DN_I_NO 分型、或存在 synthetic/proxy/surrogate/software-path provenance 时，DN57 必须 blocked。
- 即使未来 DN57 accepted，也只能是机制校准建模候选结果，不是治疗结论。"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    dn56_summary: Path = DEFAULT_DN56_SUMMARY,
    dn56_schema: Path = DEFAULT_DN56_SCHEMA,
    dn56_criteria: Path = DEFAULT_DN56_CRITERIA,
    trajectory_input: Path = DEFAULT_TRAJECTORIES,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dn56_payload = read_json(Path(dn56_summary))
    schema_rows = read_csv(Path(dn56_schema))
    criteria_rows = read_csv(Path(dn56_criteria))
    trajectory_rows = read_csv(Path(trajectory_input))
    if not schema_rows:
        dn56 = _load_module(DN56_RUN, "dn56_for_dn57")
        schema_rows = [asdict(row) for row in dn56.build_trajectory_schema()]
    if not criteria_rows:
        dn56 = _load_module(DN56_RUN, "dn56_for_dn57_criteria")
        criteria_rows = [asdict(row) for row in dn56.build_acceptance_criteria()]
    input_audits = build_input_audit(dn56_summary=dn56_payload, schema_rows=schema_rows, trajectory_rows=trajectory_rows)
    input_ready = all(row.pass_status for row in input_audits)
    if input_ready:
        gate_scores, candidates = score_trajectories(trajectory_rows)
    else:
        gate_scores, candidates = [], []
    source_paths = {
        "dn56_summary": str(dn56_summary),
        "dn56_schema": str(dn56_schema),
        "dn56_criteria": str(dn56_criteria),
        "trajectory_input": str(trajectory_input),
    }
    summary = build_summary(input_audits, gate_scores, candidates, seed=seed, source_paths=source_paths)
    outputs = {
        "input_audit": write_csv(output_dir / "dn57_trajectory_input_audit.csv", [asdict(row) for row in input_audits]),
        "gate_scores": write_csv(output_dir / "dn57_gate_scores.csv", [asdict(row) for row in gate_scores]),
        "candidate_windows": write_csv(output_dir / "dn57_candidate_windows.csv", [asdict(row) for row in candidates]),
        "summary": str(output_dir / "dn57_real_trajectory_gate_scorer_summary.json"),
        "report": str(output_dir / "dn57_real_trajectory_gate_scorer_report_zh.md"),
        "boundary": str(output_dir / "dn57_real_trajectory_gate_scorer_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary, input_audits, candidates), encoding="utf-8")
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
    parser.add_argument("--dn56-summary", type=Path, default=DEFAULT_DN56_SUMMARY)
    parser.add_argument("--dn56-schema", type=Path, default=DEFAULT_DN56_SCHEMA)
    parser.add_argument("--dn56-criteria", type=Path, default=DEFAULT_DN56_CRITERIA)
    parser.add_argument("--trajectory-input", type=Path, default=DEFAULT_TRAJECTORIES)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        dn56_summary=args.dn56_summary,
        dn56_schema=args.dn56_schema,
        dn56_criteria=args.dn56_criteria,
        trajectory_input=args.trajectory_input,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
