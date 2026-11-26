from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "legacy_runtime" / "paper_results"

PALETTE = {
    "normal": "#4C78A8",
    "sca": "#E07A5F",
    "tus": "#59A14F",
    "candidate": "#76B7B2",
    "proxy": "#F2B134",
    "blocked": "#B9BDC6",
    "negative": "#D65F5F",
    "neutral": "#7F8792",
    "ink": "#263238",
    "grid": "#E6E8EB",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"],
            "font.size": 7,
            "axes.titlesize": 8,
            "axes.labelsize": 7,
            "xtick.labelsize": 6.5,
            "ytick.labelsize": 6.5,
            "legend.fontsize": 6.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.8,
            "axes.axisbelow": True,
            "axes.grid": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
        }
    )


def mm_to_inches(value: float) -> float:
    return value / 25.4


def panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(-0.12, 1.08, label, transform=ax.transAxes, fontweight="bold", fontsize=9, va="top")


def save_figure(fig: plt.Figure, output_dir: Path, stem: str) -> dict[str, str]:
    paths = {
        "png": output_dir / f"{stem}.png",
        "svg": output_dir / f"{stem}.svg",
        "pdf": output_dir / f"{stem}.pdf",
        "tiff": output_dir / f"{stem}.tiff",
    }
    fig.savefig(paths["png"], dpi=300, bbox_inches="tight")
    fig.savefig(paths["svg"], bbox_inches="tight")
    fig.savefig(paths["pdf"], bbox_inches="tight")
    fig.savefig(paths["tiff"], dpi=600, bbox_inches="tight")
    plt.close(fig)
    return {key: str(path) for key, path in paths.items()}


def read_json(relative: str) -> dict:
    return json.loads((RESULTS / relative).read_text(encoding="utf-8"))


def plot_registry_overview(output_dir: Path, source_dir: Path) -> tuple[dict[str, str], pd.DataFrame]:
    registry = yaml.safe_load((ROOT / "model_registry.yaml").read_text(encoding="utf-8"))["models"]
    rows = []
    for model_id, payload in registry.items():
        rows.append(
            {
                "model_id": model_id,
                "title": payload["title"],
                "evidence_level": payload["evidence_level"],
                "biological_object": payload["biological_object"],
            }
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(source_dir / "fig00_model_registry_overview.csv", index=False)

    evidence_order = ["validated", "candidate", "proxy", "blocked"]
    colors = {
        "validated": PALETTE["normal"],
        "candidate": PALETTE["candidate"],
        "proxy": PALETTE["proxy"],
        "blocked": PALETTE["blocked"],
    }
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(mm_to_inches(183), mm_to_inches(92)),
        gridspec_kw={"width_ratios": [1.65, 1]},
    )
    ax = axes[0]
    y = np.arange(len(frame))[::-1]
    ax.barh(y, np.ones(len(frame)), color=[colors[v] for v in frame["evidence_level"]], height=0.68)
    ax.set_yticks(y, frame["model_id"])
    ax.set_xlim(0, 1)
    ax.set_xticks([])
    ax.set_title("Registered model branches and evidence levels", loc="left", fontweight="bold")
    for yi, (_, row) in zip(y, frame.iterrows()):
        ax.text(0.03, yi, row["title"], va="center", color="white" if row["evidence_level"] != "blocked" else PALETTE["ink"], fontsize=6.5)
    panel_label(ax, "a")

    ax = axes[1]
    counts = frame["evidence_level"].value_counts().reindex(evidence_order, fill_value=0)
    ax.bar(evidence_order, counts.values, color=[colors[level] for level in evidence_order], width=0.68)
    ax.set_ylabel("Registered branches")
    ax.set_title("Evidence distribution", loc="left", fontweight="bold")
    ax.set_ylim(0, max(counts.max() + 1, 3))
    ax.tick_params(axis="x", rotation=28)
    for index, value in enumerate(counts.values):
        ax.text(index, value + 0.08, str(value), ha="center", va="bottom", fontweight="bold")
    ax.text(
        0.02,
        0.96,
        "Validated = software/current abstraction\nnot clinical efficacy",
        transform=ax.transAxes,
        va="top",
        color=PALETTE["ink"],
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "#F5F6F7", "edgecolor": "none"},
    )
    panel_label(ax, "b")
    fig.suptitle("DN–SCA–TUS result landscape", x=0.02, ha="left", fontsize=11, fontweight="bold")
    fig.subplots_adjust(left=0.18, right=0.98, top=0.82, bottom=0.2, wspace=0.35)
    return save_figure(fig, output_dir, "fig00_result_landscape"), frame


def plot_dn26_candidate(output_dir: Path, source_dir: Path) -> tuple[dict[str, str], pd.DataFrame]:
    per_run = pd.read_csv(RESULTS / "26_dn_i_biophysical_reconstruction/n10_candidate_per_run_endpoint_summary.csv")
    endpoint = pd.read_csv(RESULTS / "26_dn_i_biophysical_reconstruction/n10_candidate_endpoint_summary.csv")
    gate25 = read_json("25_sca_tus_stim_only_construction_gate/smoke_gate_summary.json")
    gate26_n6 = read_json("26_dn_i_biophysical_reconstruction/n6_gate_summary.json")
    gate26_n10 = read_json("26_dn_i_biophysical_reconstruction/n10_candidate_gate_summary.json")
    per_run.to_csv(source_dir / "fig01_dn26_n10_per_run.csv", index=False)
    endpoint.to_csv(source_dir / "fig01_dn26_n10_endpoint_summary.csv", index=False)

    condition_order = ["normal_reconstruction_reference", "sca_paired_baseline", "sca_tus_stim_only"]
    condition_labels = ["Normal", "SCA", "SCA + stim-only"]
    condition_colors = [PALETTE["normal"], PALETTE["sca"], PALETTE["tus"]]
    cell_types = ["Purkinje Cell", "DN Excitatory", "DN Inhibitory"]
    fig = plt.figure(figsize=(mm_to_inches(183), mm_to_inches(125)))
    grid = fig.add_gridspec(2, 3, height_ratios=[3.0, 1.15], hspace=0.55, wspace=0.35)
    rng = np.random.default_rng(26063000)
    for index, cell_type in enumerate(cell_types):
        ax = fig.add_subplot(grid[0, index])
        subset = per_run[per_run["cell_type"] == cell_type]
        values = [subset.loc[subset["condition"] == condition, "population_mean_hz"].to_numpy() for condition in condition_order]
        box = ax.boxplot(values, positions=np.arange(3), widths=0.55, patch_artist=True, showfliers=False, medianprops={"color": PALETTE["ink"], "linewidth": 1.2})
        for patch, color in zip(box["boxes"], condition_colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.30)
            patch.set_edgecolor(color)
        for position, (array, color) in enumerate(zip(values, condition_colors)):
            jitter = rng.normal(0, 0.045, size=len(array))
            ax.scatter(np.full(len(array), position) + jitter, array, s=14, color=color, edgecolor="white", linewidth=0.35, zorder=3)
        ax.set_xticks(np.arange(3), condition_labels, rotation=28, ha="right")
        ax.set_ylabel("Population mean firing rate (Hz)")
        ax.set_title(cell_type.replace("Purkinje Cell", "Purkinje"), loc="left", fontweight="bold")
        ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.6)
        panel_label(ax, chr(ord("a") + index))

    ax = fig.add_subplot(grid[1, :2])
    active = endpoint.set_index("cell_type").loc[cell_types]
    x = np.arange(len(cell_types))
    width = 0.23
    for offset, column, label, color in zip(
        [-width, 0, width],
        ["normal_active_fraction", "sca_active_fraction", "tus_active_fraction"],
        condition_labels,
        condition_colors,
    ):
        ax.bar(x + offset, active[column], width=width, label=label, color=color)
    ax.set_xticks(x, ["Purkinje", "DN_E", "DN_I"])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Active-neuron fraction")
    ax.set_title("Cell participation remains a distinct endpoint", loc="left", fontweight="bold")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.24))
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.6)
    panel_label(ax, "d")

    ax = fig.add_subplot(grid[1, 2])
    gate_rows = [
        ("DN25 smoke", bool(gate25["stage_pass"]), "candidate fail"),
        ("DN26 n=6", bool(gate26_n6["stage_pass"]), "5/5 replicate rule"),
        ("DN26 n=10", bool(gate26_n10["stage_pass"]), "10/9 replicate rule"),
    ]
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.5, len(gate_rows) - 0.5)
    ax.axis("off")
    for row_index, (label, passed, note) in enumerate(gate_rows[::-1]):
        color = PALETTE["tus"] if passed else PALETTE["negative"]
        ax.scatter(0.08, row_index, s=85, color=color, marker="o")
        ax.text(0.17, row_index + 0.08, label, va="center", fontweight="bold")
        ax.text(0.17, row_index - 0.18, note, va="center", color=PALETTE["neutral"], fontsize=6)
    ax.set_title("Candidate gate progression", loc="left", fontweight="bold")
    panel_label(ax, "e")
    fig.suptitle("DN26 reconstruction stabilizes the candidate endpoint pattern", x=0.02, ha="left", fontsize=11, fontweight="bold")
    fig.text(0.02, 0.015, "Candidate-level evidence only; DN-specific mechanotransduction is not validated.", color=PALETTE["neutral"], fontsize=6.5)
    fig.subplots_adjust(left=0.07, right=0.98, top=0.86, bottom=0.13)
    return save_figure(fig, output_dir, "fig01_dn26_candidate_reconstruction"), per_run


def plot_dn30_proxy(output_dir: Path, source_dir: Path) -> tuple[dict[str, str], pd.DataFrame]:
    frame = pd.read_csv(RESULTS / "30_dn_direct_tus_spiking_microzone/dn_spiking_summary.csv")
    frame.to_csv(source_dir / "fig02_dn30_proxy_landscape.csv", index=False)
    status = np.where(frame["full_gate_pass"], "Proxy accepted", np.where(frame["negative_or_stress_window"] if "negative_or_stress_window" in frame else frame["rejection_reasons"].fillna("").str.contains("negative_or_stress"), "Negative/stress", "Other rejected"))
    frame = frame.assign(plot_status=status)

    fig = plt.figure(figsize=(mm_to_inches(183), mm_to_inches(132)))
    grid = fig.add_gridspec(2, 2, height_ratios=[1.2, 1], width_ratios=[1.35, 1], hspace=0.42, wspace=0.32)
    ax = fig.add_subplot(grid[0, 0])
    draw_order = ["Other rejected", "Negative/stress", "Proxy accepted"]
    status_colors = {"Other rejected": "#C8CDD3", "Negative/stress": PALETTE["negative"], "Proxy accepted": PALETTE["proxy"]}
    sizes = {"Other rejected": 8, "Negative/stress": 13, "Proxy accepted": 18}
    for label in draw_order:
        subset = frame[frame["plot_status"] == label]
        ax.scatter(subset["toward_normal_score"], subset["worsening_score"], s=sizes[label], color=status_colors[label], alpha=0.72, label=f"{label} (n={len(subset)})", edgecolor="none")
    ax.axhline(0, color=PALETTE["grid"], linewidth=0.8)
    ax.axvline(0, color=PALETTE["grid"], linewidth=0.8)
    ax.set_xlabel("Toward-normal score")
    ax.set_ylabel("Worsening score")
    ax.set_title("Construction-level parameter landscape", loc="left", fontweight="bold")
    ax.legend(loc="upper right")
    panel_label(ax, "a")

    ax = fig.add_subplot(grid[0, 1])
    grouped = frame.groupby("condition")["full_gate_pass"].agg(["sum", "count"]).sort_values("sum")
    grouped["fraction"] = grouped["sum"] / grouped["count"]
    y = np.arange(len(grouped))
    ax.barh(y, grouped["fraction"], color=PALETTE["proxy"])
    ax.set_yticks(y, [label.replace(" direct", "") for label in grouped.index])
    ax.set_xlim(0, max(0.25, grouped["fraction"].max() * 1.25))
    ax.set_xlabel("Full-gate pass fraction")
    ax.set_title("Proxy acceptance by stimulation branch", loc="left", fontweight="bold")
    for yi, (_, row) in zip(y, grouped.iterrows()):
        ax.text(row["fraction"] + 0.004, yi, f"{int(row['sum'])}/{int(row['count'])}", va="center", fontsize=6)
    panel_label(ax, "b")

    ax = fig.add_subplot(grid[1, 0])
    mixed = frame[frame["condition"] == "DN_E/DN_I mixed"]
    heat = mixed.pivot_table(index="duty_cycle", columns="nominal_pressure_kpa", values="full_gate_pass", aggfunc="mean")
    image = ax.imshow(heat.values, origin="lower", aspect="auto", cmap=mpl.colors.LinearSegmentedColormap.from_list("proxy", ["#F3F4F5", PALETTE["proxy"]]), vmin=0, vmax=max(heat.to_numpy().max(), 0.01))
    ax.set_xticks(np.arange(len(heat.columns)), [str(value) for value in heat.columns])
    ax.set_yticks(np.arange(len(heat.index)), [f"{value:.1f}" for value in heat.index])
    ax.set_xlabel("Nominal pressure (kPa)")
    ax.set_ylabel("Duty cycle")
    ax.set_title("Mixed DN_E/DN_I proxy pass fraction", loc="left", fontweight="bold")
    colorbar = fig.colorbar(image, ax=ax, fraction=0.035, pad=0.03)
    colorbar.set_label("Pass fraction")
    panel_label(ax, "c")

    ax = fig.add_subplot(grid[1, 1])
    dn30 = read_json("30_dn_direct_tus_spiking_microzone/dn_full_gate_summary.json")
    dn31 = read_json("31_dn_direct_tus_mechanism_gated_microzone/dn31_mechanism_gate_summary.json")
    labels = ["DN30 proxy\naccepted", "DN30 negative/\nstress", "DN31 mechanism-\ncalibrated"]
    values = [dn30["full_gate_accepted_count"], dn30["negative_or_stress_count"], dn31["mechanism_calibrated_accepted_count"]]
    colors = [PALETTE["proxy"], PALETTE["negative"], PALETTE["blocked"]]
    bars = ax.bar(np.arange(3), values, color=colors, width=0.68)
    ax.set_xticks(np.arange(3), labels)
    ax.set_ylabel("Candidate windows")
    ax.set_title("Proxy candidates do not cross the mechanism gate", loc="left", fontweight="bold")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 3, str(value), ha="center", fontweight="bold")
    ax.set_ylim(0, max(values) * 1.22)
    panel_label(ax, "d")

    fig.suptitle("DN30 identifies exploratory bidirectional windows, not treatment windows", x=0.02, ha="left", fontsize=11, fontweight="bold")
    fig.text(0.02, 0.015, "All panels show construction/proxy evidence. Real DN channel, acoustic propagation and safety evidence remain missing.", color=PALETTE["neutral"], fontsize=6.5)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.87, bottom=0.12)
    return save_figure(fig, output_dir, "fig02_dn30_proxy_landscape"), frame


def plot_mechanism_admission(output_dir: Path, source_dir: Path) -> tuple[dict[str, str], pd.DataFrame]:
    summaries = {
        "DN56 readiness": read_json("56_dn_direct_tus_real_biophysical_network_rerun_protocol/dn56_real_biophysical_network_rerun_protocol_summary.json"),
        "DN57 trajectory": read_json("57_dn_direct_tus_real_trajectory_gate_scorer/dn57_real_trajectory_gate_scorer_summary.json"),
        "DN58 contract": read_json("58_dn_direct_tus_real_trajectory_pack_contract/dn58_real_trajectory_pack_contract_summary.json"),
        "DN59 adapter": read_json("59_dn_direct_tus_real_runner_output_adapter/dn59_real_runner_output_adapter_summary.json"),
    }
    audit_keys = {
        "DN56 readiness": ("readiness_pass_count", "readiness_blocked_count"),
        "DN57 trajectory": ("input_audit_pass_count", "input_audit_blocked_count"),
        "DN58 contract": ("compliance_pass_count", "compliance_blocked_count"),
        "DN59 adapter": ("adapter_audit_pass_count", "adapter_audit_blocked_count"),
    }
    rows = []
    for stage, summary in summaries.items():
        pass_key, block_key = audit_keys[stage]
        rows.append(
            {
                "stage": stage,
                "passed": int(summary[pass_key]),
                "blocked": int(summary[block_key]),
                "mechanism_calibrated_accepted_count": int(summary["mechanism_calibrated_accepted_count"]),
            }
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(source_dir / "fig03_mechanism_admission_summary.csv", index=False)

    fig = plt.figure(figsize=(mm_to_inches(183), mm_to_inches(112)))
    grid = fig.add_gridspec(1, 2, width_ratios=[1.25, 1], wspace=0.38)
    ax = fig.add_subplot(grid[0, 0])
    y = np.arange(len(frame))[::-1]
    total = frame["passed"] + frame["blocked"]
    ax.barh(y, frame["passed"], color=PALETTE["tus"], label="Passed audit")
    ax.barh(y, frame["blocked"], left=frame["passed"], color=PALETTE["blocked"], label="Blocked audit")
    ax.set_yticks(y, frame["stage"])
    ax.set_xlabel("Audit criteria")
    ax.set_title("Real-mechanism readiness remains incomplete", loc="left", fontweight="bold")
    ax.legend(loc="lower right")
    for yi, passed, blocked, count in zip(y, frame["passed"], frame["blocked"], total):
        ax.text(passed / 2, yi, str(passed), ha="center", va="center", color="white", fontweight="bold")
        ax.text(passed + blocked / 2, yi, str(blocked), ha="center", va="center", color=PALETTE["ink"], fontweight="bold")
        ax.text(count + 0.25, yi, f"{passed}/{count} pass", va="center", fontsize=6)
    ax.set_xlim(0, max(total) + 2.2)
    panel_label(ax, "a")

    ax = fig.add_subplot(grid[0, 1])
    pipeline = [
        ("DN30", "61 proxy candidates", PALETTE["proxy"]),
        ("DN31", "0 mechanism-calibrated", PALETTE["blocked"]),
        ("DN56", "network rerun blocked", PALETTE["blocked"]),
        ("DN57", "trajectory scoring blocked", PALETTE["blocked"]),
        ("DN58", "real input rows = 0", PALETTE["blocked"]),
        ("DN59", "adapter input missing", PALETTE["blocked"]),
    ]
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.5, len(pipeline) - 0.5)
    ax.axis("off")
    for index, (stage, message, color) in enumerate(pipeline[::-1]):
        ax.scatter(0.12, index, s=125, color=color, edgecolor="white", linewidth=0.8, zorder=3)
        ax.text(0.12, index, stage.replace("DN", ""), ha="center", va="center", fontsize=6, fontweight="bold", color="white" if color != PALETTE["blocked"] else PALETTE["ink"])
        ax.text(0.25, index + 0.08, stage, va="center", fontweight="bold")
        ax.text(0.25, index - 0.17, message, va="center", color=PALETTE["neutral"], fontsize=6)
        if index < len(pipeline) - 1:
            ax.plot([0.12, 0.12], [index + 0.2, index + 0.8], color=PALETTE["grid"], linewidth=1.5, zorder=1)
    ax.set_title("Fail-closed evidence admission chain", loc="left", fontweight="bold")
    panel_label(ax, "b")
    fig.suptitle("The true-mechanism chain correctly remains blocked without real inputs", x=0.02, ha="left", fontsize=11, fontweight="bold")
    fig.text(0.02, 0.025, "Mechanism-calibrated accepted count = 0. This is an integrity result, not a negative treatment result.", color=PALETTE["neutral"], fontsize=6.5)
    fig.subplots_adjust(left=0.13, right=0.98, top=0.84, bottom=0.13)
    return save_figure(fig, output_dir, "fig03_true_mechanism_admission"), frame


def write_index(output_dir: Path, figures: list[dict[str, str]], manifest_rows: list[dict[str, str]]) -> None:
    with (output_dir / "figure_manifest.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest_rows[0]))
        writer.writeheader()
        writer.writerows(manifest_rows)
    lines = [
        "# 当前结果图整理",
        "",
        "## 总体结论",
        "",
        "现有结果支持主线软件闭包、DN26 候选重建和 DN30 proxy 假说生成；DN31–DN59 在缺少真实声学、通道、细胞响应和轨迹输入时保持阻断，真实机制 accepted 数为 0。",
        "",
        "## 图件",
        "",
    ]
    descriptions = {
        "fig00_result_landscape": "项目模型分支和证据等级总览。validated 仅表示当前软件/抽象层级通过验证。",
        "fig01_dn26_candidate_reconstruction": "DN25 到 DN26 的候选重建结果；展示 n=10 逐次运行分布、细胞活跃比例和 gate progression。",
        "fig02_dn30_proxy_landscape": "DN30 construction-level 参数景观；61 个窗口只能称为 proxy candidates，不能称为治疗窗口。",
        "fig03_true_mechanism_admission": "DN56–DN59 的真实机制准入状态；所有阶段均因真实输入不足而 fail-closed。",
    }
    for paths in figures:
        stem = Path(paths["png"]).stem
        lines.extend([f"### {stem}", "", descriptions[stem], "", f"![{stem}]({Path(paths['png']).name})", ""])
    lines.extend(
        [
            "## 当前缺失",
            "",
            "- 发布包未保留四状态主线运行的 H5 或群体统计表，因此尚不能重建 Normal、SCA、Healthy+TUS、SCA+TUS 的正式定量对照图。",
            "- 当前公开 `analyze` 仅生成 H5 结构摘要，不等价于论文级放电率、变异性或恢复评分分析。",
            "- 如需主线四状态正式图，需要重新运行或导入对应 run-level source data。",
            "",
            "## 输出说明",
            "",
            "每张图同时导出 PNG、SVG、PDF 和 600 dpi TIFF；`source_data/` 保存绘图所用表格，`figure_manifest.csv` 记录证据边界。",
        ]
    )
    (output_dir / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs" / "organized_result_figures_20260715")
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    source_dir = output_dir / "source_data"
    output_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)
    configure_style()

    figures = []
    manifest_rows = []
    jobs = [
        (plot_registry_overview, "fig00_result_landscape", "overview", "registered evidence levels; not efficacy"),
        (plot_dn26_candidate, "fig01_dn26_candidate_reconstruction", "candidate", "candidate reconstruction; not canonical replacement"),
        (plot_dn30_proxy, "fig02_dn30_proxy_landscape", "proxy", "construction-level proxy; not treatment window"),
        (plot_mechanism_admission, "fig03_true_mechanism_admission", "blocked", "fail-closed admission chain; accepted count remains zero"),
    ]
    for function, figure_id, evidence_level, boundary in jobs:
        paths, frame = function(output_dir, source_dir)
        figures.append(paths)
        manifest_rows.append(
            {
                "figure_id": figure_id,
                "evidence_level": evidence_level,
                "claim_boundary": boundary,
                "source_rows": str(len(frame)),
                "png": Path(paths["png"]).name,
                "svg": Path(paths["svg"]).name,
                "pdf": Path(paths["pdf"]).name,
                "tiff": Path(paths["tiff"]).name,
            }
        )
    shutil.copy2(ROOT / "model_registry.yaml", source_dir / "model_registry.yaml")
    write_index(output_dir, figures, manifest_rows)
    print(json.dumps({"output_dir": str(output_dir), "figures": figures}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
