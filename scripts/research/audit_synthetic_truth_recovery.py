"""Recover declared synthetic timing parameters and audit paired waveform charge."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    ShortTermDepression,
    TimingObservation,
    effective_event_weights,
    make_synthetic_waveform,
    timing_recovery_summary,
    waveform_charge_audit,
    build_common_synaptic_time_axis,
)
from scripts.research.network_artifacts import context, fresh, index, save


def _timing_rows() -> tuple[TimingObservation, ...]:
    truth = ShortTermDepression(release_probability=0.48, recovery_tau_ms=55.0)
    designs = (
        ("truth-train-00", "train", (0.0, 20.0, 40.0, 60.0, 80.0, 100.0, 120.0), 0.80),
        ("truth-train-01", "train", (0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0), 0.90),
        ("truth-train-02", "train", (0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0), 0.70),
        ("truth-train-03", "train", (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 100.0, 200.0), 1.00),
        ("truth-held-00", "held_out", (0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 150.0), 0.85),
        ("truth-held-01", "held_out", (0.0, 25.0, 50.0, 75.0, 100.0, 125.0), 0.65),
    )
    return tuple(
        TimingObservation(
            animal_id, split, times, baseline,
            effective_event_weights(times, baseline, truth),
        )
        for animal_id, split, times, baseline in designs
    )


def _waveform_axis():
    # Values are synthetic outward-positive pA samples, deliberately separate
    # from the timing truth above. They test charge and component provenance.
    epsc = make_synthetic_waveform(
        np.asarray([-2.0, 0.0, 1.0, 3.0], dtype="<f8"),
        sample_interval_ms=0.1, receptor="EPSC", holding_mV=-60.0,
        animal_id="synthetic-wave", cell_id="synthetic-cell",
        recording_id="synthetic-recording",
    )
    ipsc = make_synthetic_waveform(
        np.asarray([1.0, 2.0, 0.0, -1.0], dtype="<f8"),
        sample_interval_ms=0.1, receptor="IPSC", holding_mV=0.0,
        animal_id="synthetic-wave", cell_id="synthetic-cell",
        recording_id="synthetic-recording",
    )
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=0.4)


def run(folder: Path) -> int:
    folder = fresh(folder)
    rows = _timing_rows()
    timing = timing_recovery_summary(rows)
    truth = ShortTermDepression(0.48, 55.0)
    regular = tuple(float(i * 20.0) for i in range(30))
    burst_pause = tuple(float(block * 400.0 + i * 5.0) for block in range(3) for i in range(10))
    regular_mean = float(np.mean(effective_event_weights(regular, 0.8, truth)))
    burst_mean = float(np.mean(effective_event_weights(burst_pause, 0.8, truth)))
    waveform = waveform_charge_audit(_waveform_axis())
    payload = {
        "schema": "synthetic-truth-recovery/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "timing_recovery": timing,
        "event_structure_probe": {
            "regular_event_count": len(regular),
            "burst_pause_event_count": len(burst_pause),
            "regular_mean_effective_peak_nS": regular_mean,
            "burst_pause_mean_effective_peak_nS": burst_mean,
            "burst_pause_lower_than_regular": burst_mean < regular_mean,
            "same_event_count_comparison": False,
        },
        "waveform_charge": waveform,
        "gates": {
            "train_only_fit": True,
            "held_out_animals_disjoint": not (
                set(timing["fit"]["train_animal_ids"]) & set(timing["held_out"]["animal_ids"])
            ),
            "parameter_recovery_close": (
                abs(timing["fit"]["release_probability"] - 0.48) < 1e-6
                and abs(timing["fit"]["recovery_tau_ms"] - 55.0) < 1e-4
            ),
            "held_out_rmse_below_1e-8_nS": timing["held_out"]["rmse_nS"] < 1e-8,
            "waveform_charge_closes": waveform["pass"],
        },
        "claim_boundary": (
            "Synthetic truth-recovery only. The fitted values are generated truth, not SCA parameters. "
            "The event-structure probe demonstrates why a static PC weight cannot replace timing data. "
            "The waveform audit checks component charge on a declared common clock and does not calibrate Pa, "
            "cell transfer, treatment effect, or animal biology."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    if not all(payload["gates"].values()):
        raise RuntimeError(f"truth-recovery gate failed: {payload['gates']}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 合成真值恢复与共同波形电荷审查\n\n"
        "本轮只使用显式标注的合成资料。四只训练动物用于拟合 PC 短时程释放概率和恢复时间，"
        "两只独立留出动物用于一次性评估。结果还比较规则 20 ms 事件列与 burst/pause 事件列，"
        "证明事件时间结构会改变有效抑制，即使总事件数不作为拟合目标。\n\n"
        f"恢复值为 U={timing['fit']['release_probability']:.8f}、"
        f"tau={timing['fit']['recovery_tau_ms']:.8f} ms，留出 RMSE="
        f"{timing['held_out']['rmse_nS']:.3e} nS。EPSC/IPSC 共同时间轴的电荷闭合残差为 "
        f"{waveform['closure_residual_pA_ms']:.3e} pA ms。\n\n"
        "该收据验证数据接口、时序参数恢复和动物级划分，没有增加真实样本，不能支持 SCA 病理、"
        "超声剂量、直接细胞作用或治疗效果结论。\n",
        encoding="utf-8",
    )
    index(folder)
    print({"folder": str(folder), "gates": payload["gates"], "passed": True})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
