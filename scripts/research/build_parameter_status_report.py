"""Build a provenance-only parameter status report from frozen engineering receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    rows = [
        {
            "parameter": "pc_effective_inhibition_factor",
            "candidate": 0.80,
            "predeclared_domain": "0–1",
            "model_role": "PC→Lat_E, PC→Lat_I_local, PC→Lat_I_NO effective inhibitory factor",
            "status": "engineering_anchor_only",
            "required_data": "age/subtype-matched PC-evoked IPSC peak and charge, with pathway isolation",
            "literature": ["Husson et al. 2014 DOI 10.1523/JNEUROSCI.0401-14.2014",
                          "Najac & Raman 2015 DOI 10.1523/JNEUROSCI.3583-14.2015",
                          "van der Heijden et al. 2024 DOI 10.7554/eLife.91483"],
        },
        {
            "parameter": "lat_e_intrinsic_bias_factor",
            "candidate": 0.90,
            "predeclared_domain": "0–2",
            "model_role": "Lat_E intrinsic bias relative to healthy scaffold",
            "status": "engineering_anchor_only",
            "required_data": "identified Lat_E cell-attached rate, F-I, input resistance and rebound",
            "literature": ["Uusisaari et al. 2011 DOI 10.1007/s12311-010-0240-3",
                          "Mayoral-Palarz et al. 2022 DOI 10.1242/dmm.049514"],
        },
        {
            "parameter": "local_inhibition_weight_factor",
            "candidate": 1.10,
            "predeclared_domain": "0–2",
            "model_role": "Lat_I_local→Lat_E inhibitory feedback",
            "status": "engineering_anchor_only",
            "required_data": "identified local inhibitory cell and evoked IPSC in Lat_E",
            "literature": ["Husson et al. 2014 DOI 10.1523/JNEUROSCI.0401-14.2014"],
        },
        {
            "parameter": "pc_short_term_depression",
            "candidate": {"release_probability": 0.5, "recovery_tau_ms": 50.0},
            "predeclared_domain": "release probability 0–1, recovery tau >0",
            "model_role": "event-level PC→LCN effective inhibition",
            "status": "calibration_interface_only",
            "required_data": "paired PC stimulus trains at 10/50/100 Hz and recovery at 0.1/10 s",
            "literature": ["Telgkamp & Raman 2002 DOI 10.1523/JNEUROSCI.22-19-08447.2002"],
        },
        {
            "parameter": "tus_signed_current_pa",
            "candidate": {"Lat_E_L": -10.0, "Lat_I_local_L": 4.0, "Lat_I_NO_L": 2.0},
            "predeclared_domain": "signed pA rows; magnitude >=0, sign explicit per cell type; synthetic-only",
            "model_role": "direct-LCN synthetic signed current at 500 Pa, 480 kHz, 1000 Hz, 50% duty",
            "status": "synthetic_probe_only",
            "required_data": "intracranial pressure, temperature, target-cell response, sham/auditory/off-focus controls",
            "engineering_frequency_domain_khz": [100.0, 1000.0],
            "literature": ["Yu et al. 2021 DOI 10.1038/s41467-021-22743-7",
                          "Manuel et al. 2020 DOI 10.1038/s41598-020-72189-y",
                          "Darrow et al. 2019 DOI 10.1016/j.brs.2019.07.015",
                          "Baek et al. 2021 DOI 10.1088/1361-6560/ac08b1"],
        },
    ]
    payload = {
        "schema": "pc-lcn-parameter-status/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "parameter_rows": rows,
        "range_probe_source": "cycle_14/parameter_range_probe_01/result.json",
        "range_probe_passing_candidates": ["anchor_080_090_110"],
        "range_probe_claim": "Five-seed fixed-scaffold engineering guard only; no parameter identification.",
        "decisions": {
            "baseline": "Keep as canonical engineering reference, pending age-matched physiology",
            "SCA": "Revise as a hypothesis layer only; keep SCA_unspecified neutral by default",
            "TUS": "Revise as route-separated synthetic transfer interface; do not infer dose or direct mechanism",
            "behavior": "Rebuild after neural and animal behavior data; no current closed-loop claim",
        },
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    (out / "parameter_status.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    md = [
        "# PC–外侧核–TUS 参数状态审查",
        "",
        "当前允许保留的数值是工程候选，不是已拟合的 SCA 或超声治疗参数。参数范围探针使用 5 个计算种子，唯一通过预声明工程守门的是 0.80 / 0.90 / 1.10。该结果不能替代真实病鼠数据。",
        "",
        "| 参数 | 当前候选 | 状态 | 晋级所需数据 |",
        "|---|---:|---|---|",
        "| PC 有效抑制因子 | 0.80 | 工程锚点 | 年龄/亚型匹配 PC-evoked IPSC 峰值和电荷 |",
        "| Lat_E intrinsic bias | 0.90 | 工程锚点 | 细胞身份明确的 rate、F-I、输入电阻、反跳 |",
        "| 局部反馈因子 | 1.10 | 工程锚点 | Lat_I_local→Lat_E IPSC |",
        "| PC 短时程抑制 | U=0.5，τ=50 ms | 校准接口 | 10/50/100 Hz 训练和 0.1/10 s 恢复 |",
        "| TUS signed current | −10 / +4 / +2 pA | synthetic probe | 载频 100–1000 kHz 工程域，另需脑内声压、温升、细胞 transfer、sham/感觉/偏焦对照 |",
        "",
        "## 文献依据",
        "",
        "PC 与深部核抑制来源分离依据 Husson et al. 2014（10.1523/JNEUROSCI.0401-14.2014）和 Najac & Raman 2015（10.1523/JNEUROSCI.3583-14.2015）。PC 短时程抑制依据 Telgkamp & Raman 2002（10.1523/JNEUROSCI.22-19-08447.2002）。SCA 放电方向必须保留 Mayoral-Palarz et al. 2022（10.1242/dmm.049514）与 van der Heijden et al. 2024（10.7554/eLife.91483）的竞争解释。超声 transfer 必须按细胞类型和感觉混杂分离，相关依据包括 Yu 2021、Manuel 2020、Darrow 2019、Baek 2021。",
        "",
        "## 当前去留",
        "",
        "- 基线模型保留为软件和数值参考，不宣称生理验证。",
        "- SCA 模型保留 PC-loss、local compensation、intrinsic change 和输入时序作为竞争假设，默认仍是 `SCA_unspecified`。",
        "- TUS 模型保留 direct、sensory、off-focus、sham 和带符号 transfer 接口。合成 pA 不得写成声学剂量或治疗效果。",
        "- 行为闭环暂缓，当前无神经到身体动力学验证。",
        "",
        "所有候选均为 `real_samples=0`、`animal_count=0`、`biological_validation=false`。",
    ]
    (out / "REPORT_zh.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.output)

