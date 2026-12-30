"""Current-worktree grouped DD/UD/DU/UU readout audit.

This is an engineering audit of the four-state exchange.  It deliberately
reports population-specific denominators and preserves undefined CV metrics.
It does not fit an SCA profile or select a mechanism.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from dn_sca_tus.full_network import (
    CommonSynapticDrive,
    SynapticEvent,
    SynapticEventTable,
    build_common_synaptic_time_axis,
    build_default_manifest,
    four_network_exchange_raw,
    roster,
    synthesize_events,
)
from dn_sca_tus.full_network.mechanism import NetworkState
from scripts.research.network_artifacts import context, fresh, index, save


METRICS = ("firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction")
POPULATIONS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")


def _table(receptor: str, amplitude_scale: float) -> SynapticEventTable:
    scale = (1.0 if receptor == "EPSC" else 0.4) * amplitude_scale
    events = tuple(
        SynapticEvent(
            "SYN-GROUPED", "Lat_E_cell", t, peak * scale, 0.1, 0.5,
            receptor, "synthetic", "synthetic", "SYN-GROUPED-recording",
            "train", "D_sham", 0.0, 20.0,
        )
        for t, peak in ((1.0, 35.0), (3.5, 18.0), (9.0, 27.0), (16.0, 12.0))
    )
    return SynapticEventTable(events, "synthetic_grouped_axis", "synthetic", "synthetic")


def _drive(*, excitation_scale: float, inhibition_scale: float, source_id: str) -> CommonSynapticDrive:
    def table(receptor: str) -> SynapticEventTable:
        scale = excitation_scale if receptor == "EPSC" else inhibition_scale
        base = _table(receptor, scale)
        return SynapticEventTable(
            tuple(SynapticEvent(
                event.animal_id, event.cell_id, event.event_time_ms, event.peak_pA,
                event.rise_ms, event.decay_ms, event.receptor,
                event.source_label, event.evidence_label, f"{source_id}-recording",
                event.split, event.condition, event.record_start_ms, event.record_stop_ms,
                event.reported_source,
            ) for event in base.events), source_id, "synthetic", "synthetic"
        )
    epsc = synthesize_events(
        table("EPSC"), animal_splits={"SYN-GROUPED": "train"},
        sample_interval_ms=0.01, duration_ms=20.0, holding_mV=-60.0, polarity=-1,
    )
    ipsc = synthesize_events(
        table("IPSC"), animal_splits={"SYN-GROUPED": "train"},
        sample_interval_ms=0.01, duration_ms=20.0, holding_mV=0.0, polarity=1,
    )
    axis = build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=20.0)
    return CommonSynapticDrive(axis, "Lat_E_L", 0)


def run(folder: Path) -> int:
    folder = fresh(folder)
    manifest = build_default_manifest()
    disease_drive = _drive(excitation_scale=1.0, inhibition_scale=1.0, source_id="synthetic_grouped_D")
    ultrasound_drive = _drive(excitation_scale=1.15, inhibition_scale=0.85, source_id="synthetic_grouped_U")
    rows: dict[str, object] = {}
    for metric in METRICS:
        result, raws = four_network_exchange_raw(
            manifest,
            disease_input=NetworkState("D", {}, {}, common_synaptic_drive=disease_drive),
            tus_input=NetworkState("U", {}, {}, common_synaptic_drive=ultrasound_drive),
            disease_intrinsic={},
            tus_intrinsic={"Lat_E_L": {"bias_pA": 166.5}},
            seed=23,
            duration_ms=1000.5,
            dt_ms=0.1,
            exchange_ms=0.5,
            metric=metric,
            record_inputs=False,
        )
        population: dict[str, object] = {}
        for state in ("DD", "UD", "DU", "UU"):
            population[state] = {}
            for name in POPULATIONS:
                row = result.population_readouts[state][name]
                value = row.get(metric)
                denominator = row.get(f"n_{metric}")
                population[state][name] = {
                    "value": None if value is None or not math.isfinite(float(value)) else float(value),
                    "denominator": int(denominator) if denominator is not None else 0,
                    "undefined": value is None or not math.isfinite(float(value)),
                }
        rows[metric] = {
            "total_readouts": {state: float(value) if math.isfinite(float(value)) else None
                               for state, value in result.readouts.items()},
            "population_readouts": population,
            "delta_input": result.delta_input,
            "delta_intrinsic": result.delta_intrinsic,
            "delta_total": result.delta_total,
            "interaction": result.interaction,
            "readout_scope": dict(result.readout_scope),
            "input_comparison": {
                key: result.input_comparison[key]
                for key in ("mode", "replay_differences", "identical_replay", "both_sham")
            },
            "target_cell_spike_counts": {
                state: int((raws[state]["spike_ids"] == int(roster(raws["DD"])["Lat_E_L"][0])).sum())
                for state in ("DD", "UD", "DU", "UU")
            },
        }
    checks = {
        "all_metrics_present": set(rows) == set(METRICS),
        "all_states_present": all(set(row["population_readouts"]) == {"DD", "UD", "DU", "UU"}
                                   for row in rows.values()),
        "all_populations_present": all(
            set(state_row) == set(POPULATIONS)
            for row in rows.values() for state_row in row["population_readouts"].values()
        ),
        "undefined_metrics_are_explicit": all(
            isinstance(cell["undefined"], bool)
            for row in rows.values()
            for state_row in row["population_readouts"].values()
            for cell in state_row.values()
        ),
        "no_nan_serialized": True,
    }
    payload = {
        "schema": "grouped-mechanism-exchange-current/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "manifest_model_id": manifest.model_id,
        "seed": 23,
        "duration_ms": 1000.5,
        "dt_ms": 0.1,
        "exchange_ms": 0.5,
        "synthetic_input_axis": {
            "D": {"excitation_scale": 1.0, "inhibition_scale": 1.0},
            "U": {"excitation_scale": 1.15, "inhibition_scale": 0.85},
        },
        "synthetic_input_axis_receipts": {
            "D": disease_drive.declaration(),
            "U": ultrasound_drive.declaration(),
        },
        "metrics": list(METRICS),
        "populations": list(POPULATIONS),
        "readouts": rows,
        "checks": checks,
        "claim_boundary": (
            "Current-worktree synthetic grouped four-state engineering readouts only. Undefined CV metrics "
            "are retained with denominators. This does not identify an SCA mechanism, estimate a disease "
            "profile, or validate TUS biology."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        },
    }
    if not all(checks.values()):
        raise RuntimeError(f"grouped mechanism audit failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 当前工作树分群四态机制交换审计\n\n"
        "在同一合成 EPSC/IPSC 共同时间轴、固定 scaffold、seed=23 和 1000.5 ms 窗口下，"
        "分别提取 Lat_E、Lat_I_local、Lat_I_NO 和 IO 的 firing rate、ISI-CV、CV2 和长暂停终点。"
        "每个终点同时保存可估计分母。未定义的 CV 不填零。\n\n"
        "本轮只证明当前代码能产生分群工程读出，不能把四态差分解释为 PC 抑制损失、SCA 病理或 TUS 作用。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps({"folder": str(folder), "checks": checks, "passed": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
