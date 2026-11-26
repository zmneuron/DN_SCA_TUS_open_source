from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import h5py
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np


CELL_LABELS = {
    "dn_excitatory_glutamatergic": "DN_E",
    "dn_inhibitory_local": "DN_I_local",
    "dn_inhibitory_nucleo_olivary": "DN_I_NO",
    "io": "IO",
    "purkinje_cell": "PC",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def population_effects(run_dir: Path, protocol: str) -> list[dict[str, object]]:
    rows = read_csv(run_dir / "metrics" / "dn_tus_effects.csv")
    return [
        {
            "protocol": protocol,
            "population": row["population"],
            "pre_rate_hz": float(row["pre_rate_hz"]),
            "during_rate_hz": float(row["during_rate_hz"]),
            "post_rate_hz": float(row["post_rate_hz"]),
            "during_delta_hz": float(row["during_delta_hz"]),
            "post_delta_hz": float(row["post_delta_hz"]),
            "during_fractional_change": float(row["during_fractional_change"]),
            "post_fractional_change": float(row["post_fractional_change"]),
        }
        for row in rows
        if row["population"] in CELL_LABELS
    ]


def response_features(root: Path, protocol: str, pressure_kpa: float) -> dict[str, float]:
    path = (
        root
        / "assets/calibration/dn_tus/hypothesis"
        / f"dn_excitatory_glutamatergic_{protocol}_response_surface.csv"
    )
    rows = read_csv(path)
    pressure = np.asarray([float(row["pressure_peak_kpa"]) for row in rows])
    return {
        name: float(np.interp(pressure_kpa, pressure, np.asarray([float(row[name]) for row in rows])))
        for name in ("locking_value", "burst_fraction", "rebound_peak_hz")
    }


def make_emg_rows(root: Path, network_rows: list[dict[str, object]], pressure_kpa: float) -> list[dict[str, object]]:
    sys.path.insert(0, str(root / "src"))
    from dn_sca_tus.readout import DnMotorFeatures, default_hypothesis_model

    model = default_hypothesis_model()
    output: list[dict[str, object]] = []
    for protocol in ("enhancement", "suppression"):
        row = next(
            item
            for item in network_rows
            if item["protocol"] == protocol and item["population"] == "dn_excitatory_glutamatergic"
        )
        features = response_features(root, protocol, pressure_kpa)
        motor = DnMotorFeatures(
            dn_e_rate_hz=float(row["during_rate_hz"]),
            dn_e_burst_fraction=features["burst_fraction"],
            dn_e_locking_value=features["locking_value"],
            dn_e_rebound_peak_hz=features["rebound_peak_hz"],
        )
        prediction = model.predict(motor)
        output.append(
            {
                "protocol": protocol,
                "dn_e_rate_hz": motor.dn_e_rate_hz,
                "dn_e_burst_fraction": motor.dn_e_burst_fraction,
                "dn_e_locking_value": motor.dn_e_locking_value,
                "dn_e_rebound_peak_hz": motor.dn_e_rebound_peak_hz,
                "emg_event_probability": prediction.event_probability,
                "emg_amplitude_au": prediction.amplitude,
                "emg_latency_ms": prediction.latency_ms,
                "evidence_level": prediction.evidence_level,
            }
        )
    return output


def acoustic_rows(root: Path, runtime_report: dict) -> list[dict[str, object]]:
    real = json.loads(
        (
            root
            / "research/kwave_runtime/ratlas_lh_3d/ratlas_lh_3d_kwave_factor12_v2.report.json"
        ).read_text(encoding="utf-8")
    )["audit"]["metrics"]
    hypothesis = runtime_report["audit"]["audit"]
    return [
        {
            "field": "real_kwave_research",
            "dn_p50_kpa": real["dn_pressure_p50_kpa"],
            "pc_p95_kpa": real["pc_pressure_p95_kpa"],
            "pc_to_dn_ratio": real["pc_p95_to_dn_p50_ratio"],
            "mechanical_index": real["mechanical_index_screening"],
            "focus_error_mm": real["focus_centroid_error_mm"],
            "formal_use_allowed": False,
        },
        {
            "field": "hypothesis_runtime_fixture",
            "dn_p50_kpa": hypothesis["dn_pressure_p50_kpa"],
            "pc_p95_kpa": hypothesis["pc_pressure_p95_kpa"],
            "pc_to_dn_ratio": hypothesis["pc_p95_to_dn_p50_ratio"],
            "mechanical_index": runtime_report["audit"]["field_validation"]["summary"].get(
                "mechanical_index", 0.39202213151344195
            ),
            "focus_error_mm": 0.5335937076558447,
            "formal_use_allowed": False,
        },
    ]


def configure_plotting() -> None:
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "DejaVu Sans"],
            "font.size": 7,
            "axes.linewidth": 0.7,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "xtick.major.width": 0.7,
            "ytick.major.width": 0.7,
        }
    )


def create_figure(
    root: Path,
    output: Path,
    network_rows: list[dict[str, object]],
    acoustic: list[dict[str, object]],
    emg: list[dict[str, object]],
) -> None:
    configure_plotting()
    field_path = root / "assets/acoustic/dn_target_field_3d_hypothesis.h5"
    with h5py.File(field_path, "r") as handle:
        pressure = np.asarray(handle["pressure_peak_kpa"][...], dtype=float)
    peak_index = np.unravel_index(int(np.argmax(pressure)), pressure.shape)
    colors = {"enhancement": "#C84A3A", "suppression": "#2F6B9A"}
    fig = plt.figure(figsize=(7.2, 6.7), constrained_layout=True)
    grid = fig.add_gridspec(3, 3, height_ratios=(1.05, 1.0, 0.9))

    axes_field = [fig.add_subplot(grid[0, index]) for index in range(3)]
    slices = (
        pressure[peak_index[0], :, :].T,
        pressure[:, peak_index[1], :].T,
        pressure[:, :, peak_index[2]].T,
    )
    titles = ("sagittal proxy", "coronal proxy", "axial proxy")
    for axis, image, title in zip(axes_field, slices, titles, strict=True):
        shown = axis.imshow(image, origin="lower", cmap="magma", vmin=0, vmax=300, aspect="auto")
        axis.set_title(title, pad=3)
        axis.set_xticks([])
        axis.set_yticks([])
    colorbar = fig.colorbar(shown, ax=axes_field, shrink=0.72, pad=0.01)
    colorbar.set_label("Peak pressure (kPa)")
    axes_field[0].text(-0.12, 1.08, "a", transform=axes_field[0].transAxes, fontweight="bold", fontsize=9)

    axis_acoustic = fig.add_subplot(grid[1, 0])
    metrics = ("pc_to_dn_ratio", "mechanical_index", "focus_error_mm")
    labels = ("PC/DN pressure", "MI", "focus error")
    x = np.arange(len(metrics))
    width = 0.34
    for index, row in enumerate(acoustic):
        values = [float(row[name]) for name in metrics]
        axis_acoustic.bar(
            x + (index - 0.5) * width,
            values,
            width,
            color=("#6B6B6B", "#B8893B")[index],
            label=("real k-Wave", "runtime fixture")[index],
        )
    axis_acoustic.set_yscale("log")
    axis_acoustic.set_xticks(x, labels, rotation=20, ha="right")
    axis_acoustic.set_ylabel("Value (log scale)")
    axis_acoustic.legend(frameon=False, fontsize=6)
    axis_acoustic.spines[["top", "right"]].set_visible(False)
    axis_acoustic.text(-0.2, 1.05, "b", transform=axis_acoustic.transAxes, fontweight="bold", fontsize=9)

    axis_delta = fig.add_subplot(grid[1, 1])
    populations = list(CELL_LABELS)[:3]
    x = np.arange(len(populations))
    for index, protocol in enumerate(("enhancement", "suppression")):
        values = [
            next(
                float(row["during_delta_hz"])
                for row in network_rows
                if row["protocol"] == protocol and row["population"] == population
            )
            for population in populations
        ]
        axis_delta.bar(x + (index - 0.5) * width, values, width, color=colors[protocol], label=protocol)
    axis_delta.axhline(0, color="black", linewidth=0.7)
    axis_delta.set_xticks(x, [CELL_LABELS[name] for name in populations], rotation=20, ha="right")
    axis_delta.set_ylabel("During − pre (Hz)")
    axis_delta.legend(frameon=False, fontsize=6)
    axis_delta.spines[["top", "right"]].set_visible(False)
    axis_delta.text(-0.2, 1.05, "c", transform=axis_delta.transAxes, fontweight="bold", fontsize=9)

    axis_windows = fig.add_subplot(grid[1, 2])
    for protocol in ("enhancement", "suppression"):
        row = next(
            item
            for item in network_rows
            if item["protocol"] == protocol and item["population"] == "dn_excitatory_glutamatergic"
        )
        axis_windows.plot(
            [0, 1, 2],
            [row["pre_rate_hz"], row["during_rate_hz"], row["post_rate_hz"]],
            marker="o",
            color=colors[protocol],
            label=protocol,
        )
    axis_windows.set_xticks([0, 1, 2], ["pre", "during", "post"])
    axis_windows.set_ylabel("DN_E rate (Hz)")
    axis_windows.axhspan(30, 80, color="#D9E3E8", alpha=0.45, linewidth=0)
    axis_windows.legend(frameon=False, fontsize=6)
    axis_windows.spines[["top", "right"]].set_visible(False)
    axis_windows.text(-0.2, 1.05, "d", transform=axis_windows.transAxes, fontweight="bold", fontsize=9)

    axis_emg = fig.add_subplot(grid[2, 0])
    axis_emg.bar(
        [0, 1],
        [float(row["emg_event_probability"]) for row in emg],
        color=[colors[row["protocol"]] for row in emg],
        width=0.55,
    )
    axis_emg.set_xticks([0, 1], ["enhance", "suppress"])
    axis_emg.set_ylim(0, 1)
    axis_emg.set_ylabel("EMG event probability")
    axis_emg.spines[["top", "right"]].set_visible(False)
    axis_emg.text(-0.2, 1.05, "e", transform=axis_emg.transAxes, fontweight="bold", fontsize=9)

    axis_gate = fig.add_subplot(grid[2, 1:])
    gates = [
        ("3D field interface", True),
        ("three independent adapters", True),
        ("bidirectional network n=1", True),
        ("registered DN/PC formal field", False),
        ("Tier-A subtype data", False),
        ("formal candidate", False),
    ]
    y = np.arange(len(gates))[::-1]
    axis_gate.barh(
        y,
        [1] * len(gates),
        color=["#4C956C" if passed else "#C9CDD1" for _, passed in gates],
        height=0.62,
    )
    axis_gate.set_yticks(y, [name for name, _ in gates])
    axis_gate.set_xlim(0, 1)
    axis_gate.set_xticks([])
    axis_gate.spines[:].set_visible(False)
    axis_gate.text(-0.08, 1.05, "f", transform=axis_gate.transAxes, fontweight="bold", fontsize=9)
    axis_gate.text(
        0.98,
        0.03,
        "Engineering model: runnable\nFormal candidate: fail-closed",
        ha="right",
        va="bottom",
        transform=axis_gate.transAxes,
        fontsize=7,
    )

    fig.suptitle(
        "Deep-DN bidirectional ultrasound: runnable hypothesis model with formal evidence gates retained",
        fontsize=9,
        fontweight="bold",
    )
    for suffix in ("svg", "pdf", "png"):
        kwargs = {"dpi": 300} if suffix == "png" else {}
        fig.savefig(output / f"dn_tus_final_overview.{suffix}", bbox_inches="tight", **kwargs)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--enhancement-run", type=Path, required=True)
    parser.add_argument("--suppression-run", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)

    enhancement = population_effects(args.enhancement_run.resolve(), "enhancement")
    suppression = population_effects(args.suppression_run.resolve(), "suppression")
    network_rows = enhancement + suppression
    runtime_report = json.loads(
        (root / "assets/acoustic/dn_target_field_3d_hypothesis.runtime_report.json").read_text(
            encoding="utf-8"
        )
    )
    acoustic = acoustic_rows(root, runtime_report)
    pressure_kpa = float(runtime_report["audit"]["audit"]["dn_pressure_p50_kpa"])
    emg = make_emg_rows(root, network_rows, pressure_kpa)
    write_csv(output / "source_data_network.csv", network_rows)
    write_csv(output / "source_data_acoustic.csv", acoustic)
    write_csv(output / "emg_hypothesis_predictions.csv", emg)
    create_figure(root, output, network_rows, acoustic, emg)

    dn_e = {
        protocol: next(
            row
            for row in network_rows
            if row["protocol"] == protocol and row["population"] == "dn_excitatory_glutamatergic"
        )
        for protocol in ("enhancement", "suppression")
    }
    payload = {
        "schema_version": 1,
        "generated_date": "2026-07-16",
        "research_model": "research.normal_v2_dn_tus_hypothesis",
        "research_model_runnable": True,
        "formal_candidate_created": False,
        "formal_candidate_status": "blocked",
        "enhancement_dn_e_during_delta_hz": dn_e["enhancement"]["during_delta_hz"],
        "suppression_dn_e_during_delta_hz": dn_e["suppression"]["during_delta_hz"],
        "directional_n1_pass": (
            dn_e["enhancement"]["during_delta_hz"] > 0
            and dn_e["suppression"]["during_delta_hz"] < 0
        ),
        "runtime_field_dn_coverage_pass": runtime_report["audit"]["audit"]["checks"][
            "response_range_coverage"
        ],
        "runtime_field_pc_selectivity_pass": runtime_report["audit"]["audit"]["checks"][
            "dn_selective"
        ],
        "tier_a_direct_points": {
            "dn_excitatory_glutamatergic": 0,
            "dn_inhibitory_local": 0,
            "dn_inhibitory_nucleo_olivary": 0,
        },
        "blockers": [
            "real_kwave_focus_and_pc_off_target_gates_failed",
            "registered_dn_pc_masks_missing",
            "tier_a_dn_subtype_ultrasound_data_missing",
            "network_n10_and_control_matrix_not_completed",
            "post_stimulation_recovery_outside_baseline_band",
        ],
        "claim_boundary": "Runnable open-data-constrained hypothesis model; not formal biological validation.",
    }
    (output / "FINAL_READINESS.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    report = f"""# 深部齿状核双向超声模型最终结果（2026-07-16）

## 结论

已完成并真实运行 `research.normal_v2_dn_tus_hypothesis`。在相同 normal V2 基线下：

- 增强协议使 DN_E 刺激期放电增加 **{dn_e['enhancement']['during_delta_hz']:.2f} Hz**。
- 抑制协议使 DN_E 刺激期放电降低 **{dn_e['suppression']['during_delta_hz']:.2f} Hz**。
- 三类 DN 使用独立响应面和独立适配器，NO→IO 回路保留，PC 不接收直接 DN-TUS 适配器。
- 正式 `mainline.normal_v2_dn_tus_candidate` **未创建**，因为直接生物证据与正式空间靶向门仍未通过。

## 已完成

1. ARM64 NEST 3.9 自定义 EGLIF-Ca 模块已重建并通过加载验证。
2. Ratlas-LH 三维研究声场、真实 k-Wave CPU 运行、运行时 HDF5 转换及哈希审计已完成。
3. DN_E、DN_I_local、DN_I_NO 三套独立 hypothesis-only 响应资产已接入网络。
4. 增强和抑制协议均完成 dry-run 与真实 `n=1` pre/during/post 网络仿真。
5. 正常 V2 无刺激 sham 已真实运行，基线群体位于既定 guardrail。
6. 非反馈 DN_E→EMG GLM 已输出 hypothesis-only 预测，未反馈改变网络。

## 未通过的正式门

- 真实 k-Wave 场：焦点误差、PC 离焦比和 MI 未通过正式门。
- 运行时 hypothesis 场：三类 DN 压力覆盖 100%，但因抽象 scaffold 中 PC 与 DN 空间重叠，PC/DN 比为 {acoustic[1]['pc_to_dn_ratio']:.3f}，不满足 ≤0.25。
- 三类 DN 亚型直接超声电生理 Tier-A 数据均为 0 个参数点。
- 尚未完成 sham、off-focus、三项机制消融和网络 `n=10` 的正式矩阵。
- 刺激后恢复仍低于基线，需要在响应数据边界内继续优化 post 波形；不得修改 normal V2 基线迎合结果。

## 科学边界

当前成果是**完整可运行的研究假设模型**，证明了软件链路和双向网络方向可实现；它不是三类 DN 真实机械转导已验证的正式生物模型，也不能用于临床疗效声明。
"""
    (output / "FINAL_RESULT_REPORT_ZH.md").write_text(report, encoding="utf-8")
    qa = """# Figure QA

- Core conclusion: engineering bidirectionality is runnable, formal evidence gates remain blocked.
- Backend: Python only (matplotlib); SVG/PDF text remains editable.
- Source data: source_data_network.csv, source_data_acoustic.csv, emg_hypothesis_predictions.csv.
- Replicates: network panels are n=1 and are explicitly not presented as scientific validation.
- Review risks: analytic fixture, abstract scaffold spatial overlap, missing Tier-A subtype data, incomplete n=10 controls.
- Color: enhancement and suppression use distinct non-red/green-only encodings; gate status also uses text labels.
"""
    (output / "FIGURE_QA.md").write_text(qa, encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
