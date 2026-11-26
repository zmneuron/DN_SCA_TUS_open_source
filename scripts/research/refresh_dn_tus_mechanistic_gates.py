from __future__ import annotations

import json
from pathlib import Path

from dn_sca_tus.validation.dn_tus_mechanistic import evaluate_mechanistic_dn_tus_readiness


ROOT = Path(__file__).resolve().parents[2]
VALIDATION = ROOT / "research/dn_tus_mechanistic_validation"
RESULTS = ROOT / "research/dn_tus_mechanistic_results_20260717"


def load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_gate(name: str, payload: dict) -> None:
    path = VALIDATION / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    acoustic = load_json(VALIDATION / "actual_scaffold_acoustic_gate.json")
    paired = load_json(RESULTS / "paired_n10_report.json")
    ablations = load_json(RESULTS / "mechanism_ablation_report.json")
    evidence = load_json(ROOT / "research/dn_tus_real_evidence_20260717/audit_report.json")
    counts = evidence.get("counts", {})
    tier_a_zero = all(
        int(counts.get(key, 0)) == 0
        for key in (
            "qualifying_dn_e_points",
            "qualifying_dn_i_local_points",
            "qualifying_dn_i_no_points",
        )
    )
    acoustic_pass = bool(acoustic.get("candidate_gate_passed") is True)

    research_conditions = {row["condition"]: row for row in paired.get("conditions", [])}
    enhancement_research = bool(
        paired.get("passed")
        and research_conditions.get("enhancement_direct", {}).get("direction_gate_pass")
        and research_conditions.get("enhancement_direct", {}).get("ci_gate_pass")
    )
    suppression_research = bool(
        paired.get("passed")
        and research_conditions.get("suppression_tonic_gaba_direct", {}).get("direction_gate_pass")
        and research_conditions.get("suppression_tonic_gaba_direct", {}).get("ci_gate_pass")
    )
    ablation_pass = bool(ablations.get("passed") is True)

    common_blockers = []
    if not acoustic_pass:
        common_blockers.append("blocked_acoustic_targeting")
    if tier_a_zero:
        common_blockers.append("blocked_missing_dn_subtype_ultrasound_data")

    write_gate(
        "enhancement_gate.json",
        {
            "schema_version": 1,
            "status": "blocked_formal_evidence",
            "passed": False,
            "research_hypothesis_passed": enhancement_research and ablation_pass,
            "formal_passed": False,
            "blockers": common_blockers,
            "source_reports": [
                str(RESULTS / "paired_n10_report.json"),
                str(RESULTS / "mechanism_ablation_report.json"),
            ],
        },
    )
    write_gate(
        "suppression_gate.json",
        {
            "schema_version": 1,
            "status": "blocked_formal_evidence",
            "passed": False,
            "research_hypothesis_passed": suppression_research and ablation_pass,
            "formal_passed": False,
            "blockers": common_blockers,
            "source_reports": [
                str(RESULTS / "paired_n10_report.json"),
                str(RESULTS / "mechanism_ablation_report.json"),
            ],
        },
    )

    sensory = research_conditions.get("sensory_only", {})
    direct = research_conditions.get("enhancement_direct", {})
    sensory_effect = float(sensory.get("mean_effect_hz", 0.0))
    direct_effect = float(direct.get("mean_effect_hz", 0.0))
    write_gate(
        "sensory_confound_gate.json",
        {
            "schema_version": 1,
            "status": "failed_sensory_exceeds_direct",
            "passed": False,
            "sensory_only_mean_effect_hz": sensory_effect,
            "direct_only_mean_effect_hz": direct_effect,
            "sensory_to_direct_ratio": (
                sensory_effect / direct_effect if direct_effect != 0.0 else None
            ),
            "reason": "sensory-only currently exceeds direct-only and cannot be excluded as the dominant effect",
            "source_report": str(RESULTS / "paired_n10_report.json"),
        },
    )
    write_gate(
        "off_focus_gate.json",
        {
            "schema_version": 1,
            "status": "blocked_upstream_acoustic_targeting",
            "passed": False,
            "run_allowed": False,
            "reason": (
                "The current DN-focus field fails actual-scaffold DN/PC selectivity and is not "
                "real-imaging k-Wave; shifted off-focus fields cannot validate formal targeting."
            ),
            "source_report": str(VALIDATION / "actual_scaffold_acoustic_gate.json"),
        },
    )
    write_gate(
        "dn54_dn59_gate.json",
        {
            "schema_version": 1,
            "status": "blocked_missing_real_trajectory_pack",
            "passed": False,
            "synthetic_proxy_allowed": False,
            "required_input": "externally measured or independently validated DN subtype trajectories",
            "source_summaries": [
                "legacy_runtime/paper_results/54_dn_direct_tus_real_data_pack_compliance_checker/dn54_real_data_pack_compliance_summary.json",
                "legacy_runtime/paper_results/58_dn_direct_tus_real_trajectory_pack_contract/dn58_real_trajectory_pack_contract_summary.json",
                "legacy_runtime/paper_results/59_dn_direct_tus_real_runner_output_adapter/dn59_real_runner_output_adapter_summary.json",
            ],
        },
    )
    write_gate(
        "independent_validation_gate.json",
        {
            "schema_version": 1,
            "status": "blocked_upstream_formal_gates",
            "passed": False,
            "software_regression_allowed": True,
            "formal_independent_validation_allowed": False,
            "blockers": [
                "blocked_acoustic_targeting",
                "blocked_missing_dn_subtype_ultrasound_data",
                "failed_sensory_exceeds_direct",
                "blocked_off_focus_validation",
                "blocked_dn54_dn59_gate",
            ],
        },
    )
    readiness_path = RESULTS / "readiness_report.json"
    report = evaluate_mechanistic_dn_tus_readiness(ROOT, output_path=readiness_path)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
