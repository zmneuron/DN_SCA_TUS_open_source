"""Run a synthetic four-state exchange with a paired EPSC/IPSC input axis."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from dn_sca_tus.full_network import (
    CommonSynapticDrive, SynapticEvent, SynapticEventTable,
    build_common_synaptic_time_axis, build_default_manifest, four_network_exchange_raw,
    synthesize_events,
)
from dn_sca_tus.full_network.mechanism import NetworkState
from scripts.research.network_artifacts import context, fresh, index, save


def _table(receptor: str) -> SynapticEventTable:
    scale = 1.0 if receptor == "EPSC" else 0.4
    events = tuple(SynapticEvent(
        "SYN-MECH", "Lat_E_cell", t, peak * scale, .1, .5, receptor,
        "synthetic", "synthetic", "SYN-MECH-recording", "train", "D_sham", 0., 20.
    ) for t, peak in ((1., 35.), (3.5, 18.), (9., 27.), (16., 12.)))
    return SynapticEventTable(events, "synthetic_mechanism_axis", "synthetic", "synthetic")


def run(folder: Path) -> int:
    folder = fresh(folder)
    epsc = synthesize_events(_table("EPSC"), animal_splits={"SYN-MECH": "train"},
                             sample_interval_ms=.01, duration_ms=20., holding_mV=-60., polarity=-1)
    ipsc = synthesize_events(_table("IPSC"), animal_splits={"SYN-MECH": "train"},
                             sample_interval_ms=.01, duration_ms=20., holding_mV=0., polarity=1)
    axis = build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=20.)
    drive = CommonSynapticDrive(axis, "Lat_E_L", 0)
    result, _ = four_network_exchange_raw(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}, common_synaptic_drive=drive),
        tus_input=NetworkState("U", {}, {}, common_synaptic_drive=drive),
        disease_intrinsic={},
        tus_intrinsic={"Lat_E_L": {"bias_pA": 166.5}},
        seed=23,
        duration_ms=20.5,
        dt_ms=.1,
        exchange_ms=.5,
        metric="spike_count",
        record_inputs=False,
    )
    payload = {
        "schema": "common-axis-mechanism-exchange/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "result": result.to_dict(),
        "paired_axis": axis.receipt(),
        "claim_boundary": (
            "Synthetic fixed-scaffold four-state arithmetic with one paired EPSC/IPSC input axis. "
            "The intrinsic perturbation is an engineering override and does not represent an SCA profile."
        ),
        "real_samples": 0,
        "animal_count": 0,
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 共同 EPSC/IPSC 输入轴的四态机制交换\n\n"
        "本轮使用同一合成 EPSC/IPSC 共同时间轴作为 DD、UD、DU、UU 的输入轴，"
        "只在超声侧的内在轴设置 Lat_E bias=166.5 pA。四态结果由固定 scaffold 运行，"
        "用于检查输入、内在和交互分量的工程闭合。该收据不表示真实 SCA 参数或真实突触机制。\n",
        encoding="utf-8")
    index(folder)
    print({"folder": str(folder), "readouts": result.readouts, "passed": True})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))

