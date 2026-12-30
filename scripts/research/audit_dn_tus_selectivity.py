from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from dn_sca_tus.benchmark.dn_tus_schema import CELL_TYPES
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan


PROTOCOL_FILES = (
    "enhancement_direct_gain.json",
    "suppression_local_inhibitory_recruitment.json",
    "suppression_slow_tonic_gaba.json",
    "biphasic_enhancement_post_suppression.json",
)


def _effect_rows(run_root: Path) -> dict[str, dict[str, float]]:
    path = next(run_root.glob("*/metrics/dn_tus_effects.csv"), None)
    if path is None:
        raise FileNotFoundError(f"missing dn_tus_effects.csv under {run_root}")
    rows = {}
    for row in csv.DictReader(path.open(encoding="utf-8")):
        rows[row["population"]] = {
            key: float(row[key])
            for key in ("pre_rate_hz", "during_rate_hz", "post_rate_hz")
        }
    return rows


def _missing_result_assets(run_map: dict[str, tuple[Path, Path]]) -> list[str]:
    """Return absent historical result roots without treating them as zero effects."""

    return sorted({
        str(path)
        for pair in run_map.values()
        for path in pair
        if not any(path.glob("*/metrics/dn_tus_effects.csv"))
    })


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    protocol_dir = root / "assets/protocols/dn_tus/mechanistic"

    selectivity_rows = []
    for filename in PROTOCOL_FILES:
        protocol = load_mechanistic_protocol(protocol_dir / filename)
        plan = build_mechanistic_runtime_plan(protocol, mode="direct_only")
        for cell_type in CELL_TYPES:
            waveform = plan.waveforms[cell_type]
            peaks = {
                "fast": float(np.max(waveform.g_fast_ns)),
                "potassium": float(np.max(waveform.g_k_us_ns)),
                "tonic_gaba": float(np.max(waveform.g_gaba_tonic_ns)),
            }
            selectivity_rows.append(
                {
                    "protocol_id": protocol.protocol_id,
                    "cell_type": cell_type,
                    "pressure_peak_kpa": protocol.stimulation.pressure_peak_kpa,
                    "prf_hz": protocol.stimulation.prf_hz,
                    "duty_cycle": protocol.stimulation.duty_cycle,
                    "train_duration_ms": protocol.stimulation.train_duration_ms,
                    "suppression_mechanism": protocol.suppression_mechanism,
                    "peak_g_fast_ns": peaks["fast"],
                    "peak_g_k_us_ns": peaks["potassium"],
                    "peak_g_gaba_tonic_ns": peaks["tonic_gaba"],
                    "dominant_channel": max(peaks, key=peaks.get),
                }
            )
    selectivity_path = output_dir / "cell_and_parameter_selectivity.csv"
    with selectivity_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(selectivity_rows[0]))
        writer.writeheader()
        writer.writerows(selectivity_rows)

    run_map = {
        "enhancement_direct": (
            root / "results/mechanistic_enhancement_low_direct_n1_20260717",
            root / "results/mechanistic_all_off_low_n1_20260717",
        ),
        "sensory_only": (
            root / "results/mechanistic_sensory_low_n1_20260717",
            root / "results/mechanistic_all_off_low_n1_20260717",
        ),
        "enhancement_combined": (
            root / "results/mechanistic_combined_low_n1_20260717",
            root / "results/mechanistic_all_off_low_n1_20260717",
        ),
        "suppression_local_direct": (
            root / "results/mechanistic_local_direct_n1_20260717",
            root / "results/mechanistic_all_off_long_n1_20260717",
        ),
        "suppression_tonic_gaba_direct": (
            root / "results/mechanistic_tonic_gaba_direct_n1_20260717",
            root / "results/mechanistic_all_off_long_n1_20260717",
        ),
        "suppression_tonic_gaba_combined": (
            root / "results/mechanistic_tonic_gaba_n1_20260717",
            root / "results/mechanistic_all_off_long_n1_20260717",
        ),
        "biphasic_direct": (
            root / "results/mechanistic_biphasic_direct_n1_20260717",
            root / "results/mechanistic_all_off_n1_20260717",
        ),
    }
    missing_result_assets = _missing_result_assets(run_map)
    if missing_result_assets:
        report = {
            "status": "blocked_missing_historical_results",
            "same_field_cell_type_selectivity": True,
            "same_cell_parameter_dependent_mechanism_switch": True,
            "shared_gain_forbidden": True,
            "paired_control_required": True,
            "selectivity_table": str(selectivity_path),
            "paired_effect_table": None,
            "figure": None,
            "missing_result_assets": missing_result_assets,
            "formal_claim_allowed": False,
            "claim_boundary": (
                "Protocol assets were parsed and cell-type selectivity was computed, but the historical "
                "network effect CSVs required for paired all-off comparison are absent. This is a closed "
                "audit state, not evidence of a neural effect or a failed biological experiment."
            ),
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        }
        (output_dir / "selectivity_audit_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (output_dir / "REPORT_zh.md").write_text(
            "# DN-TUS 选择性审计\n\n"
            "协议资产已成功解析，并生成细胞类型与机制通道选择性表。历史 paired all-off 网络结果缺失，"
            "因此 paired effect 和图表保持 blocked。缺失结果不能被解释为零效应，也不能作为正式验证。\n\n"
            f"缺失结果目录数：{len(missing_result_assets)}。\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    paired_rows = []
    for condition, (run_root, control_root) in run_map.items():
        run = _effect_rows(run_root)
        control = _effect_rows(control_root)
        for population in sorted(set(run) & set(control)):
            paired_rows.append(
                {
                    "condition": condition,
                    "population": population,
                    "paired_during_effect_hz": run[population]["during_rate_hz"]
                    - control[population]["during_rate_hz"],
                    "paired_post_effect_hz": run[population]["post_rate_hz"]
                    - control[population]["post_rate_hz"],
                    "run_during_rate_hz": run[population]["during_rate_hz"],
                    "control_during_rate_hz": control[population]["during_rate_hz"],
                }
            )
    paired_path = output_dir / "paired_all_off_network_effects.csv"
    with paired_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(paired_rows[0]))
        writer.writeheader()
        writer.writerows(paired_rows)

    dn_e = [row for row in paired_rows if row["population"] == "dn_excitatory_glutamatergic"]
    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    labels = [row["condition"].replace("_", "\n") for row in dn_e]
    values = [row["paired_during_effect_hz"] for row in dn_e]
    colors = ["#D55E00" if value > 0 else "#0072B2" for value in values]
    axes[0].bar(range(len(values)), values, color=colors)
    axes[0].axhline(0, color="black", linewidth=0.8)
    axes[0].set_xticks(range(len(values)), labels, fontsize=7)
    axes[0].set_ylabel("DN_E paired during effect (Hz)")
    protocol_names = []
    subtype_spreads = []
    for protocol_id in dict.fromkeys(row["protocol_id"] for row in selectivity_rows):
        rows = [row for row in selectivity_rows if row["protocol_id"] == protocol_id]
        protocol_names.append(protocol_id.replace("dn_tus_mechanistic_", "").replace("_v2", ""))
        subtype_spreads.append(max(row["peak_g_fast_ns"] for row in rows) - min(row["peak_g_fast_ns"] for row in rows))
    axes[1].bar(range(len(subtype_spreads)), subtype_spreads, color="#009E73")
    axes[1].set_xticks(range(len(subtype_spreads)), [name.replace("_", "\n") for name in protocol_names], fontsize=7)
    axes[1].set_ylabel("Across-subtype fast-conductance spread (nS)")
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("DN-TUS cell-type and acoustic-parameter selectivity audit")
    figure.tight_layout()
    figure_path = output_dir / "dn_tus_selectivity_and_paired_effects.png"
    figure.savefig(figure_path, dpi=220, bbox_inches="tight")
    plt.close(figure)

    report = {
        "status": "research_model_executed_formal_validation_blocked",
        "same_field_cell_type_selectivity": True,
        "same_cell_parameter_dependent_mechanism_switch": True,
        "shared_gain_forbidden": True,
        "paired_control_required": True,
        "selectivity_table": str(selectivity_path),
        "paired_effect_table": str(paired_path),
        "figure": str(figure_path),
        "formal_claim_allowed": False,
    }
    (output_dir / "selectivity_audit_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
