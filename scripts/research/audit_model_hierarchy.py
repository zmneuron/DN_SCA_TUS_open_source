"""Audit the M0/M1/M2 calibration-layer model hierarchy on synthetic inputs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from dn_sca_tus.final_model import ConductanceInput, SimulationConfig, compare_model_hierarchy
from scripts.research.network_artifacts import context, fresh, index, save


def _inputs() -> dict[str, ConductanceInput]:
    return {
        "H-sham": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 30.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 70.0)),
            excitatory_peak_ns=0.80,
            inhibitory_peak_ns=0.30,
        ),
        "H-TUS": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 30.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 70.0)),
            excitatory_peak_ns=0.82,
            inhibitory_peak_ns=0.28,
        ),
        "D-sham": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 24.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 90.0)),
            excitatory_peak_ns=0.86,
            inhibitory_peak_ns=0.25,
        ),
        "D-TUS": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 24.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 90.0)),
            excitatory_peak_ns=0.84,
            inhibitory_peak_ns=0.29,
        ),
    }


def _rate_vector(comparison):
    return {
        model: {condition: float(metrics.get("rate_hz", np.nan)) for condition, metrics in rows.items()}
        for model, rows in comparison.metrics.items()
    }


def run(folder: Path) -> int:
    folder = fresh(folder)
    inputs = _inputs()
    config = SimulationConfig(duration_ms=500.0, dt_ms=0.1, holding_current_pa=330.0, seed=20261228)
    null_reference = {"rate_hz": 0.0, "isi_cv": 0.0, "cv2": 0.0, "long_pause_fraction": 0.0}
    comparison = compare_model_hierarchy(
        inputs,
        config=config,
        null_reference_metrics=null_reference,
    )
    repeated = compare_model_hierarchy(inputs, config=config, null_reference_metrics=null_reference)
    rates = _rate_vector(comparison)
    repeated_rates = _rate_vector(repeated)
    same_m0 = all(
        rates["M0_null"][condition] == null_reference["rate_hz"] for condition in inputs
    )
    deterministic = rates == repeated_rates
    gates = {
        "all_three_models_registered": set(comparison.metrics) == {"M0_null", "M1_LIF", "M2_AdEx"},
        "all_conditions_present": all(set(comparison.metrics[name]) == set(inputs) for name in comparison.metrics),
        "null_is_constant": same_m0,
        "same_grid_and_seed_replay": deterministic,
        "no_selection_without_observed_targets": comparison.selected_model is None
        and comparison.selection_status == "descriptive_only_without_observed_targets",
        "engineering_only": comparison.evidence_label == "engineering",
    }
    payload = {
        "schema": "model-hierarchy-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "models": {
            "M0_null": {"complexity": 0, "description": "constant reference metric vector"},
            "M1_LIF": {"complexity": 7, "description": "conductance LIF"},
            "M2_AdEx": {"complexity": 11, "description": "conductance adaptive exponential IF"},
        },
        "conditions": list(inputs),
        "config": {
            "duration_ms": config.duration_ms,
            "dt_ms": config.dt_ms,
            "holding_current_pa": config.holding_current_pa,
            "seed": config.seed,
        },
        "null_reference_metrics": null_reference,
        "rate_hz": rates,
        "repeated_rate_hz": repeated_rates,
        "scores": comparison.scores,
        "selected_model": comparison.selected_model,
        "selection_status": comparison.selection_status,
        "gates": gates,
        "claim_boundary": (
            "All inputs and outputs in this audit are engineering/synthetic. The run checks model contracts, "
            "determinism and the predeclared null. It does not select a biological model, estimate an SCA "
            "subtype, identify PC loss, calibrate TUS transfer, or establish treatment efficacy."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    if not all(gates.values()):
        raise RuntimeError(f"model hierarchy gate failed: {gates}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# M0/M1/M2 竞争模型工程审查\n\n"
        "本轮在相同事件时间轴、导纳、时间步和随机种子下比较三种模型。M0 是预先声明的零条件效应参考，"
        "M1 是导电型 LIF，M2 是现有导电型 AdEx。没有提供独立观测靶值，因此不选择模型。\n\n"
        f"四个条件为 {', '.join(inputs)}。重复运行的速率向量完全一致，M0 在各条件保持常数。\n\n"
        "该结果只说明比较接口和 fail-closed 选择边界可以运行。真实年龄匹配的外侧核记录进入后，"
        "必须按动物划分训练、校准和留出数据，先冻结指标，再用留出数据比较复杂度增加是否带来独立预测收益。\n",
        encoding="utf-8",
    )
    index(folder)
    print({"folder": str(folder), "gates": gates, "passed": True})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))

