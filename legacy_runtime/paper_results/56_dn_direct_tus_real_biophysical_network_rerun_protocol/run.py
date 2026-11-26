#!/usr/bin/env python3
"""DN56 real-biophysical DN-direct TUS network rerun protocol.

DN56 defines the minimum protocol for a future mechanism-calibrated network
rerun. It audits DN55, DN49, and DN44 readiness and writes the trajectory
schema, acceptance criteria, figure plan, and literature-supported evidence
boundary.  It does not invoke the DN network and it never creates accepted
stimulation windows in the default blocked state.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "56_dn_direct_tus_real_biophysical_network_rerun_protocol"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 560001

DEFAULT_DN55_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "55_dn_direct_tus_gate_rerun_orchestrator"
    / "dn55_gate_rerun_orchestrator_summary.json"
)
DEFAULT_DN49_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "49_dn_direct_tus_integrated_preflight_dashboard"
    / "dn49_integrated_preflight_summary.json"
)
DEFAULT_DN44_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "44_dn_direct_tus_integrated_true_mechanism_rerun_gate"
    / "dn44_integrated_true_mechanism_rerun_gate_summary.json"
)
DEFAULT_DN54_SUMMARY = (
    PROJECT_ROOT
    / "paper_results"
    / "54_dn_direct_tus_real_data_pack_compliance_checker"
    / "dn54_real_data_pack_compliance_summary.json"
)


@dataclass(frozen=True)
class ReadinessAuditRow:
    gate_id: str
    source_module: str
    source_summary: str
    required_key: str
    required_value: str
    observed_value: str
    gate_pass: bool
    blocking_level: str
    rejection_reason: str
    repair_action: str


@dataclass(frozen=True)
class TrajectorySchemaRow:
    field: str
    unit: str
    required: bool
    window: str
    population_or_layer: str
    provenance_requirement: str
    rationale: str


@dataclass(frozen=True)
class AcceptanceCriterionRow:
    criterion_id: str
    measured_field: str
    comparison: str
    pass_rule: str
    rejection_rule: str
    required_context: str
    evidence_boundary: str


@dataclass(frozen=True)
class FigurePlanRow:
    figure_id: str
    title_zh: str
    required_inputs: str
    primary_claim_allowed: str
    rejection_overlay: str


@dataclass(frozen=True)
class LiteratureSupportRow:
    mechanism_block: str
    citation: str
    year: int
    journal_or_source: str
    supported_protocol_use: str
    not_supported_as: str
    evidence_role: str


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


def read_summary(path: Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        return {"_available": False, "_path": str(path)}
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["_available"] = True
    payload["_path"] = str(path)
    return payload


def _stringify(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "missing"
    return str(value)


def _required_bool_gate(
    *,
    gate_id: str,
    source_module: str,
    summary: dict[str, Any],
    key: str,
    repair_action: str,
    blocking_level: str = "hard",
) -> ReadinessAuditRow:
    available = bool(summary.get("_available"))
    observed = summary.get(key)
    gate_pass = available and observed is True
    reasons: list[str] = []
    if not available:
        reasons.append("missing_summary")
    if observed is not True:
        reasons.append(f"{key}_not_true")
    return ReadinessAuditRow(
        gate_id=gate_id,
        source_module=source_module,
        source_summary=str(summary.get("_path", "")),
        required_key=key,
        required_value="true",
        observed_value=_stringify(observed),
        gate_pass=gate_pass,
        blocking_level=blocking_level,
        rejection_reason=";".join(reasons) if reasons else "pass",
        repair_action=repair_action,
    )


def _required_zero_gate(
    *,
    gate_id: str,
    source_module: str,
    summary: dict[str, Any],
    key: str,
    repair_action: str,
) -> ReadinessAuditRow:
    available = bool(summary.get("_available"))
    observed = summary.get(key)
    gate_pass = available and int(observed or 0) == 0
    reasons: list[str] = []
    if not available:
        reasons.append("missing_summary")
    if not gate_pass:
        reasons.append(f"{key}_not_zero")
    return ReadinessAuditRow(
        gate_id=gate_id,
        source_module=source_module,
        source_summary=str(summary.get("_path", "")),
        required_key=key,
        required_value="0",
        observed_value=_stringify(observed),
        gate_pass=gate_pass,
        blocking_level="boundary",
        rejection_reason=";".join(reasons) if reasons else "pass",
        repair_action=repair_action,
    )


def _required_no_synthetic_gate(summary: dict[str, Any]) -> ReadinessAuditRow:
    available = bool(summary.get("_available"))
    observed = bool(summary.get("synthetic_or_software_path_detected", True))
    gate_pass = available and observed is False
    reasons: list[str] = []
    if not available:
        reasons.append("missing_dn54_summary")
    if observed:
        reasons.append("synthetic_or_software_path_detected")
    return ReadinessAuditRow(
        gate_id="synthetic_proxy_exclusion",
        source_module="DN54",
        source_summary=str(summary.get("_path", "")),
        required_key="synthetic_or_software_path_detected",
        required_value="false",
        observed_value=_stringify(observed),
        gate_pass=gate_pass,
        blocking_level="hard",
        rejection_reason=";".join(reasons) if reasons else "pass",
        repair_action="Use externally supplied real or validated high-fidelity rows; proxy, demo, synthetic, and software-path rows cannot unlock rerun.",
    )


def build_readiness_audit(
    *,
    dn55: dict[str, Any],
    dn49: dict[str, Any],
    dn44: dict[str, Any],
    dn54: dict[str, Any],
) -> list[ReadinessAuditRow]:
    rows = [
        _required_bool_gate(
            gate_id="dn54_real_data_pack_compliance",
            source_module="DN55/DN54",
            summary=dn55,
            key="dn54_compliance_pass_all",
            repair_action="Complete all DN53 real-data-pack blocks, including acoustic, safety, channel, response, subtype/loop, and confound controls.",
        ),
        _required_bool_gate(
            gate_id="dn55_upstream_gate_rerun",
            source_module="DN55",
            summary=dn55,
            key="upstream_gate_rerun_performed",
            repair_action="After DN54 passes, rerun DN45-DN49 under DN55 shadow orchestration.",
        ),
        _required_bool_gate(
            gate_id="dn55_shadow_dn49_ready",
            source_module="DN55/DN49 shadow",
            summary=dn55,
            key="dn49_shadow_ready_for_network_rerun",
            repair_action="Repair every shadow upstream gate until the DN49 shadow preflight is ready.",
        ),
        _required_bool_gate(
            gate_id="dn49_integrated_preflight_ready",
            source_module="DN49",
            summary=dn49,
            key="ready_for_real_biophysical_network_rerun",
            repair_action="Pass acoustic/safety, real channel current, cell-type response bridge, subtype-loop, confound and DN44 gates.",
        ),
        _required_bool_gate(
            gate_id="dn44_integrated_rerun_ready",
            source_module="DN44",
            summary=dn44,
            key="ready_for_integrated_rerun",
            repair_action="Re-run DN44 only after DN40-DN43/DN45-DN49 evidence gates pass.",
        ),
        _required_no_synthetic_gate(dn54),
        _required_zero_gate(
            gate_id="pre_rerun_no_accepted_windows",
            source_module="DN55/DN49/DN44",
            summary=dn55,
            key="mechanism_calibrated_accepted_count",
            repair_action="Maintain zero accepted windows before the real-biophysical network rerun outputs are generated and gated.",
        ),
    ]
    return rows


def build_trajectory_schema() -> list[TrajectorySchemaRow]:
    return [
        TrajectorySchemaRow("run_id", "id", True, "all", "experiment", "real rerun identifier", "Paired comparison requires traceable run identity."),
        TrajectorySchemaRow("seed", "integer", True, "all", "experiment", "paired deterministic seed", "SCA+TUS, SCA+sham, Normal+TUS and Normal+sham must share seed design."),
        TrajectorySchemaRow("condition", "label", True, "all", "experiment", "SCA+TUS;SCA+sham;Normal+TUS;Normal+sham;sham;offtarget;auditory;somatosensory", "Every TUS effect must be contrasted against state and confound controls."),
        TrajectorySchemaRow("network_state", "label", True, "all", "network", "SCA or Normal", "Bidirectionality is defined relative to SCA baseline and Normal reference."),
        TrajectorySchemaRow(
            "cell_type",
            "label",
            True,
            "all",
            "DN_E;DN_I_local;DN_I_NO",
            "DN_E/DN_I_local/DN_I_NO separately labeled and provenance-tagged",
            "Aggregated DN_I is not allowed as the main mechanism field because local inhibition and feedback have different protocol roles.",
        ),
        TrajectorySchemaRow("local_pressure_kpa", "kPa", True, "stim", "acoustic dose", "skull-aware or measured local DN pressure", "Pressure must be local to DN target and within validated lookup range."),
        TrajectorySchemaRow("carrier_frequency_hz", "Hz", True, "stim", "acoustic dose", "transducer/acoustic record", "Carrier frequency affects focal geometry and mechanical drive."),
        TrajectorySchemaRow("prf_hz", "Hz", True, "stim", "TUS protocol", "experiment or validated high-fidelity model", "PRF is a required axis for cell-type response surfaces."),
        TrajectorySchemaRow("duty_cycle", "fraction", True, "stim", "TUS protocol", "experiment or validated high-fidelity model", "Duty controls exposure burden, adaptation and rebound risk."),
        TrajectorySchemaRow("sonication_duration_ms", "ms", True, "stim", "TUS protocol", "experiment or validated high-fidelity model", "Duration separates transient response from post-stim rebound."),
        TrajectorySchemaRow("temperature_rise_c", "degC", True, "stim/post", "safety", "thermal simulation or measurement", "Thermal cost must not explain DN response."),
        TrajectorySchemaRow("mechanical_index", "unitless", True, "stim", "safety", "reported safety metric", "Mechanical/cavitation risk must remain bounded."),
        TrajectorySchemaRow("trpc6_current_pA", "pA", True, "stim/post", "channel", "DN cell-type-specific experimental_fit or validated_high_fidelity_model", "TRPC6 must be a calibrated current, not a label."),
        TrajectorySchemaRow("piezo_current_pA", "pA", True, "stim/post", "channel", "DN cell-type-specific experimental_fit or validated_high_fidelity_model", "Piezo must be a calibrated current, not a surrogate scalar."),
        TrajectorySchemaRow("ca_proxy_or_concentration", "declared", True, "stim/post", "channel/cell", "unit and provenance declared per row", "Ca must drive KCa/adaptation consistently and cannot be negative."),
        TrajectorySchemaRow("kca_ahp_current_pA", "pA", True, "stim/post", "cell dynamics", "calibrated equation or validated model", "KCa/AHP is needed to distinguish suppression from rebound-prone overdrive."),
        TrajectorySchemaRow("t_type_ca_current_pA", "pA", True, "post", "cell dynamics", "calibrated equation or validated model", "T-type Ca contribution is evaluated only in post-stimulation rebound windows."),
        TrajectorySchemaRow("dn_e_firing_rate_hz", "Hz", True, "pre/stim/post", "DN_E", "spike-derived", "Mean rate is necessary but insufficient."),
        TrajectorySchemaRow("dn_i_local_firing_rate_hz", "Hz", True, "pre/stim/post", "DN_I_local", "spike-derived", "Local inhibitory guardrail must not collapse."),
        TrajectorySchemaRow("dn_i_no_firing_rate_hz", "Hz", True, "pre/stim/post", "DN_I_NO", "spike-derived", "Nucleo-olivary feedback risk must be separated from local inhibition."),
        TrajectorySchemaRow("dn_e_burstiness", "index", True, "pre/stim/post", "DN_E", "ISI or burst detector", "Rate reduction with higher burstiness is rejected."),
        TrajectorySchemaRow("dn_e_rebound_peak_hz", "Hz", True, "post", "DN_E", "post-stim window", "Post-stim rebound cannot be counted as successful inhibition."),
        TrajectorySchemaRow("dn_e_dn_i_local_balance", "ratio_or_difference", True, "pre/stim/post", "network", "paired trajectory", "E/I balance must move toward Normal without suppressing DN_I_local below guardrail."),
        TrajectorySchemaRow("dn_i_no_feedback_risk", "index", True, "post", "DN_I_NO/IO_proxy", "loop model or measured proxy", "DN_I_NO risk is evaluated as feedback/rebound, not local DN_E inhibition."),
        TrajectorySchemaRow("normal_tus_healthy_cost_score", "index", True, "stim/post", "Normal+TUS", "paired control", "A parameter window that damages Normal dynamics is not accepted."),
        TrajectorySchemaRow("offtarget_score", "index", True, "stim/post", "PC/offtarget/auditory/somatosensory", "matched controls", "Main effect cannot be explained by off-target or sensory confounds."),
    ]


def build_acceptance_criteria() -> list[AcceptanceCriterionRow]:
    return [
        AcceptanceCriterionRow(
            "rate_toward_normal",
            "dn_e_firing_rate_hz",
            "|SCA+TUS - Normal+sham| < |SCA+sham - Normal+sham|",
            "DN_E moves toward the paired Normal reference.",
            "DN_E moves away from Normal, overshoots below healthy range, or only improves under unmatched seed.",
            "paired SCA+TUS/SCA+sham/Normal+TUS/Normal+sham",
            "Rate improvement is required but not sufficient.",
        ),
        AcceptanceCriterionRow(
            "burstiness_guard",
            "dn_e_burstiness",
            "SCA+TUS <= SCA+sham plus predefined uncertainty",
            "Burstiness is unchanged or reduced.",
            "DN_E mean rate falls but burstiness increases.",
            "pre/stim/post windows",
            "Prevents mistaking pathological burst redistribution for inhibition.",
        ),
        AcceptanceCriterionRow(
            "rebound_guard",
            "dn_e_rebound_peak_hz",
            "post-stim SCA+TUS <= post-stim SCA+sham plus uncertainty",
            "Post-stim rebound is not elevated.",
            "Delayed DN_E rebound or T-type Ca overshoot increases.",
            "post-stimulation window locked before fit",
            "Suppression is rejected if it trades acute inhibition for rebound.",
        ),
        AcceptanceCriterionRow(
            "dn_i_local_guardrail",
            "dn_i_local_firing_rate_hz",
            "DN_I_local remains above empirical lower guardrail and near Normal range",
            "Local inhibitory gate is preserved.",
            "DN_I_local is suppressed enough to disinhibit DN_E or destabilize E/I balance.",
            "DN_I_local separately measured or validated",
            "Aggregated DN_I cannot satisfy this criterion.",
        ),
        AcceptanceCriterionRow(
            "dn_i_no_feedback_guard",
            "dn_i_no_feedback_risk",
            "risk does not increase relative to SCA+sham",
            "Nucleo-olivary feedback risk is not elevated.",
            "DN_I_NO/IO feedback predicts rebound, tremor-like oscillation, or delayed worsening.",
            "DN_I_NO and IO_proxy separated from DN_I_local",
            "DN_I_NO is a feedback node, not the local inhibitory mechanism.",
        ),
        AcceptanceCriterionRow(
            "healthy_cost_guard",
            "normal_tus_healthy_cost_score",
            "Normal+TUS remains within predefined healthy-cost bound",
            "Healthy dynamics are not substantially perturbed.",
            "The same parameter disrupts Normal DN_E, burstiness, rebound or E/I balance.",
            "paired Normal+TUS and Normal+sham",
            "A window cannot be accepted if it only works by globally suppressing healthy dynamics.",
        ),
        AcceptanceCriterionRow(
            "offtarget_confound_guard",
            "offtarget_score",
            "offtarget, auditory and somatosensory controls cannot explain main DN effect",
            "DN-local effect remains after confound controls.",
            "PC/off-target exposure, auditory, or somatosensory response explains the direction.",
            "sham/auditory/somatosensory/off-target controls",
            "Supports DN targeting specificity but does not prove clinical efficacy.",
        ),
        AcceptanceCriterionRow(
            "acoustic_safety_guard",
            "temperature_rise_c;mechanical_index",
            "thermal and mechanical metrics remain within protocol thresholds",
            "Parameter is interpretable as neuromodulation under safety constraints.",
            "Heating, cavitation risk, or out-of-range pressure dominates.",
            "DN-local acoustic and safety rows",
            "Safety pass is necessary but not a mechanism pass.",
        ),
        AcceptanceCriterionRow(
            "real_mechanism_provenance_guard",
            "trpc6_current_pA;piezo_current_pA;cell_type_response",
            "all mechanism rows are experimental_fit or validated_high_fidelity_model and within range",
            "Channel-response bridge is real-input compatible.",
            "surrogate/proxy/software-path rows, missing uncertainty, or out-of-range interpolation are used.",
            "DN47/DN48/DN49/DN44 readiness",
            "No proxy row can unlock real-biophysical acceptance.",
        ),
    ]


def build_figure_plan() -> list[FigurePlanRow]:
    return [
        FigurePlanRow(
            "F1",
            "DN局部声剂量与off-target暴露图",
            "local_pressure_kpa;DN mask;PC/offtarget mask;thermal/mechanical safety",
            "DN focus and safety context are documented.",
            "mark out-of-range pressure, off-target explanatory exposure, and safety failures",
        ),
        FigurePlanRow(
            "F2",
            "DN_E / DN_I_local / DN_I_NO 细胞类型响应曲面",
            "cell-type response rows across pressure x PRF x duty",
            "Cell-type-specific response polarity is measured or high-fidelity validated.",
            "show missing cells, heldout failures, and proxy-excluded regions",
        ),
        FigurePlanRow(
            "F3",
            "TRPC6/Piezo/Ca/KCa/T-type 通道电流轨迹",
            "trpc6_current_pA;piezo_current_pA;Ca;KCa/AHP;T-type Ca",
            "Mechanistic currents are linked to stimulation and post-stimulation windows.",
            "mark surrogate, uncalibrated, or out-of-range terms as rejected",
        ),
        FigurePlanRow(
            "F4",
            "SCA+TUS 与 Normal+TUS 成对轨迹对照",
            "DN_E;DN_I_local;DN_I_NO spike-derived rates and burst/rebound metrics",
            "A candidate window moves SCA DN_E toward Normal without healthy-cost failure.",
            "overlay SCA sham, Normal sham, and rejected rebound/burst windows",
        ),
        FigurePlanRow(
            "F5",
            "Full gate accepted/rejected matrix",
            "all acceptance criteria by parameter condition",
            "Accepted windows pass every gate simultaneously.",
            "display negative high-duty/high-PRF or rebound examples explicitly",
        ),
        FigurePlanRow(
            "F6",
            "Confound and specificity controls",
            "sham;auditory;somatosensory;offtarget;PC comparator",
            "DN effect is not explained by sensory or PC/off-target exposure.",
            "reject if control direction matches or exceeds DN-local effect",
        ),
    ]


def build_literature_support() -> list[LiteratureSupportRow]:
    return [
        LiteratureSupportRow("PRF/cell-type response", "Yu et al.", 2021, "Nature Communications", "Require PRF-resolved excitatory/inhibitory response surfaces.", "DN-specific parameter values", "protocol anchor"),
        LiteratureSupportRow("Mechanosensitive Ca/channel amplification", "Yoo et al.", 2022, "Nature Communications", "Require Ca/channel readouts rather than rate-only claims.", "DN TRPC6/Piezo calibration", "mechanism anchor"),
        LiteratureSupportRow("TRPC6 mechanotransduction", "Matsushita et al.", 2024, "PNAS", "Include TRPC6 as a candidate pressure-to-current mechanism.", "proof that DN TRPC6 is calibrated", "mechanism anchor"),
        LiteratureSupportRow("Piezo mechanotransduction", "Piezo-family mechanotransduction literature", 2010, "Science/Nature-family anchors", "Include Piezo current as a separately fitted candidate mechanism.", "proof of DN Piezo dominance", "mechanism anchor"),
        LiteratureSupportRow("Human PRF-dependent response", "Zadeh et al.", 2024, "Brain Stimulation", "Treat PRF as an independent response axis and report inhibitory outcomes cautiously.", "DN or SCA therapeutic parameter", "parameter anchor"),
        LiteratureSupportRow("Auditory confound", "Braun et al.", 2024, "review/experimental confound literature", "Require auditory and somatosensory matched controls.", "evidence against all confounds by itself", "confound anchor"),
        LiteratureSupportRow("Human subthreshold specificity caution", "Kosnoff et al.", 2026, "Nature Communications", "Require location-specific and subthreshold-modulation caution.", "direct DN activation proof", "interpretation boundary"),
        LiteratureSupportRow("Reversible suppression", "Darrow et al.", 2019, "Brain Stimulation", "Allow suppression as a testable hypothesis window.", "DN/SCA efficacy", "hypothesis anchor"),
        LiteratureSupportRow("Skull-aware planning/reporting", "BabelBrain/k-Wave/OpenLIFU/ITRUSST", 2021, "toolkits and consensus guidance", "Require local dose, skull/tissue provenance, and safety reporting.", "completed project-specific propagation", "acoustic/safety anchor"),
        LiteratureSupportRow("DN target plausibility", "DN DBS / ataxia literature", 2021, "neurosurgical/ataxia literature", "Support DN as a network-relevant target.", "TUS efficacy or TUS mechanism", "target rationale"),
    ]


def build_summary(
    readiness: list[ReadinessAuditRow],
    *,
    seed: int,
    source_paths: dict[str, str],
) -> dict[str, Any]:
    network_rerun_allowed = all(row.gate_pass for row in readiness if row.blocking_level == "hard")
    blocked = [row.gate_id for row in readiness if not row.gate_pass]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "real-biophysical network rerun protocol only; does not run network, does not create accepted windows, does not claim therapy",
        "source_paths": source_paths,
        "readiness_gate_count": len(readiness),
        "readiness_pass_count": sum(1 for row in readiness if row.gate_pass),
        "readiness_blocked_count": sum(1 for row in readiness if not row.gate_pass),
        "blocked_readiness_gates": blocked,
        "network_rerun_allowed": network_rerun_allowed,
        "network_rerun_invoked": False,
        "mechanism_calibrated_accepted_count": 0,
        "trajectory_schema_required_field_count": len(build_trajectory_schema()),
        "acceptance_criterion_count": len(build_acceptance_criteria()),
        "figure_plan_count": len(build_figure_plan()),
        "literature_support_count": len(build_literature_support()),
        "synthetic_proxy_can_satisfy_readiness": False,
        "next_required_action": [
            "Supply or repair a real/validated data pack until DN54, DN55, DN49 and DN44 are all ready.",
            "Only after readiness passes, run the real-biophysical DN network under the DN56 trajectory schema.",
            "After rerun, apply every DN56 acceptance criterion before reporting any mechanism-calibrated window.",
        ],
    }


def build_protocol_zh(
    summary: dict[str, Any],
    readiness: list[ReadinessAuditRow],
    criteria: list[AcceptanceCriterionRow],
    literature: list[LiteratureSupportRow],
) -> str:
    readiness_table = "\n".join(
        f"| {row.gate_id} | {row.source_module} | {row.gate_pass} | {row.observed_value} | {row.rejection_reason} |"
        for row in readiness
    )
    criteria_table = "\n".join(
        f"| {row.criterion_id} | {row.measured_field} | {row.pass_rule} | {row.rejection_rule} |"
        for row in criteria
    )
    lit_table = "\n".join(
        f"| {row.mechanism_block} | {row.citation} | {row.year} | {row.supported_protocol_use} | {row.not_supported_as} |"
        for row in literature
    )
    return f"""# DN56：DN direct TUS 真实生物物理网络重跑协议

Generated UTC: `{summary['generated_at_utc']}`

## 1. 当前结论

DN56 的作用不是继续调参，而是定义何时才允许把 DN direct TUS 网络重跑解释为真实生物物理机制结果。当前默认状态下：

- network_rerun_allowed: `{summary['network_rerun_allowed']}`
- network_rerun_invoked: `{summary['network_rerun_invoked']}`
- mechanism_calibrated_accepted_count: `{summary['mechanism_calibrated_accepted_count']}`
- readiness pass count: `{summary['readiness_pass_count']}/{summary['readiness_gate_count']}`
- blocked readiness gates: `{';'.join(summary['blocked_readiness_gates'])}`

因此，当前仍只能说 DN direct TUS 具备 construction-level 双向候选与真实机制门控框架；不能宣称已经实现真实生物物理双向调控，也不能宣称治疗有效。

## 2. 真实机制重跑入口

| gate | source | pass | observed | rejection |
| --- | --- | --- | --- | --- |
{readiness_table}

只有 DN54 真实数据包合规、DN55 受控复审完成、DN49 preflight ready、DN44 integrated rerun ready、并且没有 synthetic/proxy 行进入机制证据时，才允许进入真实机制网络重跑。

## 3. 重跑条件设计

真实重跑必须采用同 seed 成对比较：

- `SCA+TUS`
- `SCA+sham`
- `Normal+TUS`
- `Normal+sham`
- `sham / auditory / somatosensory / off-target / PC comparator`

主要读出必须同时包含 DN_E rate、DN_E burstiness、DN_E rebound、DN_I_local guardrail、DN_I_NO feedback risk、Normal+TUS healthy-cost、off-target/confound score、TRPC6/Piezo/Ca/KCa/T-type 的 stimulation 与 post-stimulation 轨迹。

## 4. Accepted / rejected 判定

| criterion | field | pass rule | rejection rule |
| --- | --- | --- | --- |
{criteria_table}

特别强调：平均 DN_E firing rate 下降不是充分条件。如果 burstiness 或 rebound 升高、DN_I_local 被压垮、DN_I_NO 反馈风险升高、Normal+TUS healthy-cost 失败，或 off-target/听觉/体感控制可以解释主效应，该参数必须被拒绝。

## 5. 文献支撑与边界

| mechanism block | citation | year | supported use | not supported as |
| --- | --- | ---: | --- | --- |
{lit_table}

这些文献用于支撑协议结构、采集字段和拒绝边界；不能替代 DN_E、DN_I_local、DN_I_NO 的真实响应校准，也不能替代本项目的 skull-cerebellum-DN 声场与安全数据。

## 6. 下一步

下一轮应进入 DN57：将 DN56 的协议转换成一个只在 readiness pass 时才可执行的 real-biophysical network runner stub，并加入“缺真实轨迹时自动阻断、存在真实轨迹时只做 gate scoring”的验证层。"""


def build_boundary_zh(summary: dict[str, Any]) -> str:
    return f"""# DN56 网络重跑边界

Generated UTC: `{summary['generated_at_utc']}`

- DN56 是重跑协议门，不是网络仿真结果。
- 当前 `network_rerun_allowed = {summary['network_rerun_allowed']}`。
- 当前 `network_rerun_invoked = {summary['network_rerun_invoked']}`。
- 当前 `mechanism_calibrated_accepted_count = {summary['mechanism_calibrated_accepted_count']}`。
- synthetic、demo、software-path、proxy、surrogate 行不能满足 readiness。
- DN30 proxy accepted windows 不能被写成真实机制窗口。
- DN_E 平均 firing rate 下降不能单独证明有效抑制。
- 真实机制结论必须等待 DN54/DN55/DN49/DN44 readiness 全部通过，并在 DN56 schema 下完成成对轨迹重跑与 full gate scoring。"""


def run_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    seed: int = DEFAULT_SEED,
    dn55_summary: Path = DEFAULT_DN55_SUMMARY,
    dn49_summary: Path = DEFAULT_DN49_SUMMARY,
    dn44_summary: Path = DEFAULT_DN44_SUMMARY,
    dn54_summary: Path = DEFAULT_DN54_SUMMARY,
) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    source_paths = {
        "dn55_summary": str(dn55_summary),
        "dn49_summary": str(dn49_summary),
        "dn44_summary": str(dn44_summary),
        "dn54_summary": str(dn54_summary),
    }
    dn55 = read_summary(Path(dn55_summary))
    dn49 = read_summary(Path(dn49_summary))
    dn44 = read_summary(Path(dn44_summary))
    dn54 = read_summary(Path(dn54_summary))
    readiness = build_readiness_audit(dn55=dn55, dn49=dn49, dn44=dn44, dn54=dn54)
    schema = build_trajectory_schema()
    criteria = build_acceptance_criteria()
    figures = build_figure_plan()
    literature = build_literature_support()
    summary = build_summary(readiness, seed=seed, source_paths=source_paths)
    outputs = {
        "readiness_audit": write_csv(output_dir / "dn56_rerun_readiness_audit.csv", [asdict(row) for row in readiness]),
        "trajectory_schema": write_csv(output_dir / "dn56_required_trajectory_schema.csv", [asdict(row) for row in schema]),
        "acceptance_criteria": write_csv(output_dir / "dn56_acceptance_criteria.csv", [asdict(row) for row in criteria]),
        "figure_plan": write_csv(output_dir / "dn56_figure_plan.csv", [asdict(row) for row in figures]),
        "literature_support": write_csv(output_dir / "dn56_literature_support_matrix.csv", [asdict(row) for row in literature]),
        "summary": str(output_dir / "dn56_real_biophysical_network_rerun_protocol_summary.json"),
        "protocol": str(output_dir / "dn56_real_biophysical_network_rerun_protocol_zh.md"),
        "boundary": str(output_dir / "dn56_network_rerun_boundary_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["summary"]), summary)
    Path(outputs["protocol"]).write_text(build_protocol_zh(summary, readiness, criteria, literature), encoding="utf-8")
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
    parser.add_argument("--dn55-summary", type=Path, default=DEFAULT_DN55_SUMMARY)
    parser.add_argument("--dn49-summary", type=Path, default=DEFAULT_DN49_SUMMARY)
    parser.add_argument("--dn44-summary", type=Path, default=DEFAULT_DN44_SUMMARY)
    parser.add_argument("--dn54-summary", type=Path, default=DEFAULT_DN54_SUMMARY)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(
        args.output_dir,
        seed=int(args.seed),
        dn55_summary=args.dn55_summary,
        dn49_summary=args.dn49_summary,
        dn44_summary=args.dn44_summary,
        dn54_summary=args.dn54_summary,
    )
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
