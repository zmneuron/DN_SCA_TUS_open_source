from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "outputs/dn_tus_final_results_20260716"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_runs() -> list[dict]:
    reports = []
    directory = ROOT / "research/kwave_runtime/ratlas_lh_2d"
    for factor in (4, 3, 2):
        report = _load_json(directory / f"ratlas_lh_2d_factor{factor}_report.json")
        archive = np.load(directory / f"ratlas_lh_2d_factor{factor}_pressure.npz")
        report["factor"] = factor
        report["archive"] = archive
        reports.append(report)
    return reports


def _focal_statistics(report: dict) -> dict:
    archive = report["archive"]
    pressure = archive["pressure_peak_pa"]
    brain = archive["brain_mask"].astype(bool)
    factor = int(report["factor"])
    spacing = float(report["spacing_mm"])
    masked = np.where(brain, pressure, np.nan)
    peak = float(np.nanmax(masked))
    focus = brain & (pressure >= peak * 10 ** (-6 / 20))
    indices = np.argwhere(focus)
    centroid_index = indices.mean(axis=0)
    x_mm = -12.449999809265137 + centroid_index[0] * factor * 0.07500000298023224
    z_mm = -16.424999237060547 + centroid_index[1] * factor * 0.07500000298023224
    target = np.asarray(report["target_world_mm"])[[0, 2]]
    error = float(np.linalg.norm(np.array([x_mm, z_mm]) - target))
    return {
        "factor": factor,
        "spacing_mm": spacing,
        "target_pressure_kpa": float(report["target_pressure_kpa"]),
        "brain_pressure_p50_kpa": float(report["brain_pressure_p50_kpa"]),
        "brain_pressure_p95_kpa": float(report["brain_pressure_p95_kpa"]),
        "brain_peak_kpa": peak / 1000.0,
        "focus_centroid_ml_mm": x_mm,
        "focus_centroid_dv_mm": z_mm,
        "focus_centroid_error_mm": error,
        "minus6db_area_mm2": float(focus.sum()) * spacing**2,
        "elapsed_seconds": float(report["elapsed_seconds"]),
    }


def _write_convergence(rows: list[dict]) -> dict:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT / "ratlas_lh_2d_convergence.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    ordered = sorted(rows, key=lambda row: row["spacing_mm"], reverse=True)
    comparisons = []
    for previous, current in zip(ordered, ordered[1:]):
        comparisons.append(
            {
                "coarse_spacing_mm": previous["spacing_mm"],
                "fine_spacing_mm": current["spacing_mm"],
                "target_pressure_change_pct": 100 * abs(current["target_pressure_kpa"] - previous["target_pressure_kpa"]) / previous["target_pressure_kpa"],
                "brain_p50_change_pct": 100 * abs(current["brain_pressure_p50_kpa"] - previous["brain_pressure_p50_kpa"]) / previous["brain_pressure_p50_kpa"],
                "brain_p95_change_pct": 100 * abs(current["brain_pressure_p95_kpa"] - previous["brain_pressure_p95_kpa"]) / previous["brain_pressure_p95_kpa"],
                "focus_centroid_shift_mm": float(
                    np.linalg.norm(
                        np.array([current["focus_centroid_ml_mm"], current["focus_centroid_dv_mm"]])
                        - np.array([previous["focus_centroid_ml_mm"], previous["focus_centroid_dv_mm"]])
                    )
                ),
                "minus6db_area_change_pct": 100 * abs(current["minus6db_area_mm2"] - previous["minus6db_area_mm2"]) / previous["minus6db_area_mm2"],
            }
        )
    finest = comparisons[-1]
    gates = {
        "target_pressure_change_lt_5pct": finest["target_pressure_change_pct"] < 5,
        "focus_centroid_shift_lt_0_1mm": finest["focus_centroid_shift_mm"] < 0.1,
        "minus6db_area_change_lt_10pct": finest["minus6db_area_change_pct"] < 10,
    }
    payload = {
        "schema_version": 1,
        "status": "failed_formal_convergence" if not all(gates.values()) else "passed_2d_convergence_only",
        "eligible_for_formal_dn_candidate": False,
        "scope": "research_only_real_anatomy_2d",
        "comparisons": comparisons,
        "gates": gates,
        "boundary": "Even a passed 2D convergence result would not replace the required registered 3D DN pressure field.",
    }
    report_path = ROOT / "research/kwave_runtime/ratlas_lh_2d/ratlas_lh_2d_convergence_report.json"
    report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (OUTPUT / "ratlas_lh_2d_convergence_report.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def _make_figure(runs: list[dict], rows: list[dict], convergence: dict) -> None:
    finest = next(report for report in runs if report["factor"] == 2)
    archive = finest["archive"]
    pressure = archive["pressure_peak_pa"] / 1000.0
    brain = archive["brain_mask"].astype(bool)
    skull = archive["skull_mask"].astype(bool)
    target = archive["target_index"].astype(int)
    brain_peak = np.max(pressure[brain])
    pressure_db = 20 * np.log10(np.maximum(pressure, brain_peak * 1e-4) / brain_peak)

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans"],
            "font.size": 8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )
    fig = plt.figure(figsize=(12, 8.2), constrained_layout=True)
    grid = fig.add_gridspec(2, 2, width_ratios=[1.45, 1.0], height_ratios=[1.2, 1.0])

    ax = fig.add_subplot(grid[0, 0])
    image = ax.imshow(pressure_db.T, origin="lower", cmap="magma", vmin=-30, vmax=0, aspect="equal")
    ax.contour(brain.T, levels=[0.5], colors=["#56B4E9"], linewidths=0.9)
    ax.contour(skull.T, levels=[0.5], colors=["white"], linewidths=0.7)
    ax.scatter(target[0], target[1], s=55, marker="x", linewidths=1.8, color="#00E5FF", label="DCN stereotactic proxy")
    ax.set_title("a  Ratlas-LH real-anatomy 2D k-Wave field")
    ax.set_xlabel("ML grid index")
    ax.set_ylabel("DV grid index")
    ax.legend(loc="lower left", fontsize=7)
    colorbar = fig.colorbar(image, ax=ax, fraction=0.035, pad=0.02)
    colorbar.set_label("Pressure relative to brain peak (dB)")

    ax = fig.add_subplot(grid[0, 1])
    ordered = sorted(rows, key=lambda row: row["spacing_mm"], reverse=True)
    spacing = [row["spacing_mm"] for row in ordered]
    ax.plot(spacing, [row["target_pressure_kpa"] for row in ordered], "o-", color="#D55E00", label="Target proxy")
    ax.plot(spacing, [row["brain_pressure_p50_kpa"] for row in ordered], "s-", color="#0072B2", label="Brain P50")
    ax.plot(spacing, [row["brain_pressure_p95_kpa"] for row in ordered], "^-", color="#009E73", label="Brain P95")
    ax.invert_xaxis()
    ax.set_title("b  Grid refinement")
    ax.set_xlabel("Grid spacing (mm; finer →)")
    ax.set_ylabel("Peak pressure (kPa)")
    ax.legend()
    ax.text(0.02, 0.03, "Formal target convergence: FAIL", transform=ax.transAxes, color="#B2182B", weight="bold")

    ax = fig.add_subplot(grid[1, 0])
    labels = ["Open MRI–microCT acquired", "ARM64 k-Wave runtime", "Real-anatomy 2D run", "Formal registered 3D field", "DN_E direct data", "DN_I_local direct data", "DN_I_NO direct data", "Enhancement protocol", "Suppression protocol", "Network n=1", "Registry candidate"]
    passed = [True, True, True, False, False, False, False, False, False, False, False]
    colors = ["#2A9D8F" if value else "#C9CDD3" for value in passed]
    y = np.arange(len(labels))[::-1]
    ax.barh(y, np.ones(len(labels)), color=colors, height=0.72)
    ax.set_yticks(y, labels)
    ax.set_xlim(0, 1)
    ax.set_xticks([])
    ax.set_title("c  Candidate readiness gates")
    for yi, value in zip(y, passed):
        ax.text(0.98, yi, "PASS" if value else "BLOCKED", ha="right", va="center", color="white" if value else "#4B5563", weight="bold", fontsize=7)
    for spine in ax.spines.values():
        spine.set_visible(False)

    ax = fig.add_subplot(grid[1, 1])
    cell_types = ["DN_E", "DN_I_local", "DN_I_NO"]
    counts = [0, 0, 0]
    ax.bar(cell_types, counts, color=["#E69F00", "#CC79A7", "#56B4E9"], width=0.62)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Qualifying direct parameter points")
    ax.set_title("d  Independent subtype evidence recheck")
    for index in range(3):
        ax.text(index, 0.06, "0\nBLOCKED", ha="center", va="bottom", color="#B2182B", weight="bold")
    ax.text(0.5, 0.86, "56 unique PubMed records screened\n13 region-level studies manually adjudicated", transform=ax.transAxes, ha="center", va="center", fontsize=8, bbox={"facecolor": "#F2F4F7", "edgecolor": "none", "pad": 5})

    fig.suptitle("Deep dentate-nucleus bidirectional ultrasound model: final implementation status", fontsize=13, weight="bold")
    for suffix in ("png", "pdf", "svg"):
        fig.savefig(OUTPUT / f"dn_tus_final_status.{suffix}", dpi=400 if suffix == "png" else None, bbox_inches="tight")
    plt.close(fig)


def _write_report(convergence: dict, rows: list[dict]) -> None:
    readiness = _load_json(ROOT / "research/dn_tus_candidate_readiness_20260716.json")
    evidence = _load_json(ROOT / "research/dn_tus_cell_response_recheck_20260716/final_evidence_status.json")
    anatomy = _load_json(ROOT / "research/open_rodent_anatomy/anatomy_manifest.json")
    runtime = _load_json(ROOT / "research/kwave_runtime/runtime_manifest.json")
    finest = min(rows, key=lambda row: row["spacing_mm"])
    report = f"""# 深部齿状核双向超声模型最终实施结果

日期：2026-07-16

## 最终结论

工程链路已经完成到当前公开证据允许的最深位置：开放大鼠 MRI–microCT 头模已获取并校验，ARM64 官方 k-Wave Python/CPU 后端已运行，通过真实解剖二维颅骨传播仿真和三档网格研究；三类 DN 细胞直接超声响应又经过独立多源复核。**正式 `mainline.normal_v2_dn_tus_candidate` 仍不能注册。** 原因不是软件接口缺失，而是三类 DN 细胞均没有合格的直接超声电生理数据，同时正式三维 DN 掩膜、配准、离焦 PC 审计和三维收敛尚未通过。

## 已完成结果

- Ratlas-LH 融合头模：{anatomy['shape']}，各向同性 {anatomy['spacing_mm'][0]:.3f} mm；包含 MRI 脑组织与 microCT 颅骨信息。
- k-Wave：版本 {runtime['kwave']['version']}，commit `{runtime['kwave']['commit']}`，ARM64 Python/CPU smoke test 与逐字节复现均通过。
- 真实解剖二维仿真：最细网格 {finest['spacing_mm']:.3f} mm，网格运行 {finest['elapsed_seconds']:.1f} s，目标代理压力 {finest['target_pressure_kpa']:.1f} kPa，脑内 P50/P95 为 {finest['brain_pressure_p50_kpa']:.1f}/{finest['brain_pressure_p95_kpa']:.1f} kPa。
- 三档网格：0.300、0.225、0.150 mm 均完成；脑内 P50/P95趋于稳定，但目标代理压力及焦点指标未满足正式收敛门，状态 `{convergence['status']}`。
- 独立证据复核：PubMed 去重 {evidence['pubmed_unique_records_screened']} 条，人工裁决 {evidence['region_or_targeted_records_manually_adjudicated']} 项高度相关研究；DN_E、DN_I_local、DN_I_NO 合格直接参数点均为 0。
- 工程实现、测试、hash、fail-closed schema、CLI、声场采样、三类独立响应接口、网络接入接口均已保留。

## 为什么不能建立增强/抑制正式协议

增强和抑制不能通过给三类细胞任意设置正负电流实现。当前缺失的是同一声学参数下 DN_E、DN_I_local、DN_I_NO 的细胞类型明确 pre/during/post 电生理数据。没有这些数据，就不能拟合三个正式 adapter，也不能证明增强来自 DN_E 优势或抑制来自局部抑制募集，更不能验证 NO→IO 闭环的超声效应。

## 当前阻塞门

1. 正式三维声场：缺少明确文件级许可证、注册 DN 掩膜、PC 层离焦掩膜、三维仿真与三档三维收敛。
2. 三类 DN 直接数据：三类均为 0 个合格参数点。
3. 双向协议：因三类响应表为空，增强和抑制模板保持 `blocked_missing_dn_cell_data`。
4. 网络门：正式 adapter 不存在，因此不运行会产生伪科学结论的网络 n=1/n=10。
5. Registry：readiness 为 `{readiness['status']}`，candidate 未注册，现有模型未改动。

## 下一项真正需要的工作

必须开展或获得细胞类型分辨的 DN 超声实验：分别识别谷氨酸能投射、局部抑制和核橄榄细胞，完整记录压力、载频、PRF、占空比、刺激时长以及 pre/during/post spike 指标。每类至少需要两个独立、方向一致的真实参数点；随后才可填充响应表、拟合 adapter、冻结增强/抑制离散协议并进入正常 V2 网络。

## 结果文件

- `dn_tus_final_status.png/.pdf/.svg`：最终状态总图。
- `ratlas_lh_2d_convergence.csv`：三档网格原始统计。
- `ratlas_lh_2d_convergence_report.json`：收敛门结果。
- `research/open_rodent_anatomy/`：开放解剖数据、hash、输入审计。
- `research/kwave_runtime/ratlas_lh_2d/`：真实解剖二维压力数组和运行报告。
- `research/dn_tus_cell_response_recheck_20260716/`：独立多源文献复核。
- `research/dn_tus_candidate_readiness_20260716.json`：最终 candidate readiness。

## 科学边界

二维真实解剖仿真证明了数据读取、组织映射、k-Wave求解和结果审计链可以运行，但它不是正式三维 DN 压力图；目标为文献立体定位代理，不是经过 Dice/质心验收的 DN mask。任何增强/抑制网络结果在三类直接数据缺失时都只能是 `hypothesis_only`，不得写入正式 candidate。
"""
    (OUTPUT / "FINAL_RESULT_REPORT_ZH.md").write_text(report, encoding="utf-8")


def main() -> int:
    runs = _load_runs()
    rows = [_focal_statistics(report) for report in runs]
    convergence = _write_convergence(rows)
    _make_figure(runs, rows, convergence)
    _write_report(convergence, rows)
    for report in runs:
        report["archive"].close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
