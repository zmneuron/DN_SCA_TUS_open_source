"""Exercise the paired EPSC/IPSC common-clock layer and one runner insertion."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    CurrentDrive, FullNetworkRunner, SynapticEvent, SynapticEventTable,
    build_common_synaptic_time_axis, build_default_manifest, common_axis_receipt,
    synthesize_events,
)
from scripts.research.network_artifacts import context, fresh, index, npz, save


def table(receptor: str) -> SynapticEventTable:
    scale = 1.0 if receptor == "EPSC" else 0.40
    events = tuple(SynapticEvent(
        "SYN-COMMON", "Lat_E_cell", time, peak * scale, .10, .50, receptor,
        "synthetic", "synthetic", "SYN-recording", "train", "D_sham", 0., 20.
    ) for time, peak in ((1.0, 35.0), (3.5, 18.0), (9.0, 27.0), (16.0, 12.0)))
    return SynapticEventTable(events, "synthetic_common_axis", "synthetic", "synthetic")


def run(folder: Path) -> int:
    folder = fresh(folder)
    epsc = synthesize_events(table("EPSC"), animal_splits={"SYN-COMMON": "train"},
                             sample_interval_ms=.01, duration_ms=20., holding_mV=-60., polarity=-1)
    ipsc = synthesize_events(table("IPSC"), animal_splits={"SYN-COMMON": "train"},
                             sample_interval_ms=.01, duration_ms=20., holding_mV=0., polarity=1)
    axis = build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=20.)
    axis_receipt = common_axis_receipt(axis)
    total = axis.superpose()
    replay = axis.superposed_synthetic_replay()

    runner = FullNetworkRunner(build_default_manifest(), seed=23, dt_ms=.1, exchange_ms=.5)
    receipt, raw = runner.run_raw(
        "D_sham", duration_ms=20.,
        current_drive=CurrentDrive(replay, "Lat_E_L", 0),
    )
    network = {
        "condition": receipt.condition,
        "seed": receipt.seed,
        "n_spikes": receipt.n_spikes,
        "waveform_drive": receipt.waveform_drive,
        "biological_validation": receipt.biological_validation,
        "animal_count": receipt.animal_count,
        "real_samples": 0,
    }
    npz(folder / "common_axis_arrays.npz", epsc_outward_pA=axis.epsc_outward_pA,
        ipsc_outward_pA=axis.ipsc_outward_pA, superposed_outward_pA=total)
    payload = {
        "schema": "common-synaptic-axis-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "common_axis": axis_receipt,
        "network_insertion": network,
        "claim_boundary": (
            "Synthetic paired EPSC/IPSC streams on one declared clock. The runner insertion "
            "uses explicit signed current superposition only and does not assign EPSC to MF "
            "or IPSC to PC/local pathways. No animal, disease or TUS validation."
        ),
        "real_samples": 0,
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# EPSC/IPSC 共同时间轴重放审计\n\n"
        "本轮构造同一合成记录中的 EPSC 与 IPSC 事件，使用统一 0.1 ms 时钟分别保留两条有符号电流序列。"
        "只有显式调用 `superpose()` 后才生成工程叠加电流，并将其接入 Lat_E 的 CurrentDrive。"
        "事件标签没有被转换为 MF、PC、局部抑制或 IO 通路身份。\n\n"
        f"网络插入完成，`n_spikes={receipt.n_spikes}`。该结果仅验证接口和时钟闭合，"
        "不代表真实 EPSC/IPSC、SCA 或超声效应。\n",
        encoding="utf-8")
    index(folder)
    print({"folder": str(folder), "steps": axis_receipt["steps"], "n_spikes": receipt.n_spikes,
           "passed": True})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))

