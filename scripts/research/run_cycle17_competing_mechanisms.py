"""Compare explicit PC-loss and intrinsic competitors on the fixed scaffold.

The output is a multi-seed engineering comparison of cell-group directions. It
does not fit an SCA subtype.  Its purpose is to expose whether the proposed
PC->lateral-nucleus disinhibition has a unique readout signature when Lat_E,
Lat_I_local, Lat_I_NO and IO are all inspected.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest, cell_endpoints, roster, summarize_cells
from dn_sca_tus.full_network.mechanism_profiles import (
    pc_inhibitory_release_loss,
    pc_loss_intrinsic_compensation_candidate,
    pc_loss_with_local_compensation,
    sca3_like_low_rate_irregularity_from_manifest,
)
from scripts.research.network_artifacts import context, fresh, index, save


SEEDS = (23, 29, 31)
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")


def _value(value):
    if value is None or not np.isfinite(float(value)):
        return None
    return float(value)


def _profile_builders(manifest):
    return {
        "H_sham": None,
        "PC_loss_only": pc_inhibitory_release_loss(factor=0.80).to_profile(manifest),
        "intrinsic_only": sca3_like_low_rate_irregularity_from_manifest(
            manifest, pc_factor=1.00, lat_e_bias_factor=0.90
        ).to_profile(manifest),
        "local_compensation": pc_loss_with_local_compensation(
            pc_factor=0.80, local_inhibitory_factor=1.10
        ).to_profile(manifest),
        "PC_loss_plus_intrinsic": pc_loss_intrinsic_compensation_candidate(
            manifest, pc_factor=0.80, lat_e_bias_factor=0.90,
            local_inhibitory_factor=1.10,
        ).to_profile(manifest),
    }


def _run(manifest, condition: str, profile, *, seed: int, duration_ms: float):
    profiles = {"SCA_unspecified": profile} if profile is not None else {}
    runner = FullNetworkRunner(
        manifest, seed=seed, dt_ms=0.1, exchange_ms=0.5,
        disease_profiles=profiles,
    )
    receipt, raw = runner.run_raw("H_sham" if condition == "H_sham" else "D_sham", duration_ms=duration_ms)
    summaries = summarize_cells(cell_endpoints(raw), roster(raw))
    return {
        "condition": condition,
        "seed": seed,
        "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
        "evidence_label": receipt.evidence_label,
        "biological_validation": bool(receipt.biological_validation),
        "animal_count": int(receipt.animal_count),
        "populations": {
            pop: {metric: _value(summaries[pop].get(metric)) for metric in METRICS}
            for pop in POPS
        },
    }


def _aggregate(rows):
    out = {}
    for pop in POPS:
        out[pop] = {}
        for metric in METRICS:
            values = [r["populations"][pop][metric] for r in rows if r["populations"][pop][metric] is not None]
            if not values:
                out[pop][metric] = {"n": 0, "mean": None, "sd": None}
            else:
                arr = np.asarray(values, dtype=float)
                out[pop][metric] = {
                    "n": int(arr.size),
                    "mean": float(arr.mean()),
                    "sd": float(arr.std(ddof=1)) if arr.size > 1 else 0.0,
                }
    return out


def run(output: Path, *, duration_ms: float = 1000.0) -> int:
    folder = fresh(output)
    manifest = build_default_manifest()
    profiles = _profile_builders(manifest)
    rows = []
    for condition, profile in profiles.items():
        for seed in SEEDS:
            rows.append(_run(manifest, condition, profile, seed=seed, duration_ms=duration_ms))
    aggregates = {
        condition: _aggregate([r for r in rows if r["condition"] == condition])
        for condition in profiles
    }
    healthy = aggregates["H_sham"]
    deltas_vs_healthy = {}
    for condition in profiles:
        if condition == "H_sham":
            continue
        deltas_vs_healthy[condition] = {}
        for pop in POPS:
            deltas_vs_healthy[condition][pop] = {}
            for metric in METRICS:
                h = healthy[pop][metric]["mean"]
                d = aggregates[condition][pop][metric]["mean"]
                deltas_vs_healthy[condition][pop][metric] = None if h is None or d is None else d - h
    payload: dict[str, Any] = {
        "schema": "cycle17-competing-mechanisms/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "duration_ms": duration_ms,
        "dt_ms": 0.1,
        "exchange_ms": 0.5,
        "seeds": list(SEEDS),
        "populations": list(POPS),
        "metrics": list(METRICS),
        "conditions": list(profiles),
        "rows": rows,
        "aggregates": aggregates,
        "deltas_vs_H_sham": deltas_vs_healthy,
        "claim_boundary": (
            "Multi-seed synthetic engineering comparison. PC-loss, intrinsic-only, local-compensation and "
            "combined profiles are competing hypotheses. The readouts are not SCA subtype fits, do not prove "
            "PC synaptic loss, and do not estimate TUS effects. Undefined interval metrics remain null."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "checks": {
            "complete": len(rows) == len(profiles) * len(SEEDS),
            "fixed_graph": all(r["dynamic_backend_cells"] == 2576 for r in rows),
            "boundary": all(not r["biological_validation"] and r["animal_count"] == 0 for r in rows),
            "all_profiles_distinctly_labelled": len(profiles) == 5,
        },
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 竞争机制多 seed 工程比较\n\n"
        "本轮在同一固定 scaffold、1 s 窗口和三个 seed 上比较 PC-loss-only、intrinsic-only、"
        "局部补偿及联合候选，并同时读取 Lat_E、Lat_I_local、Lat_I_NO 与 IO。\n\n"
        "该比较用于回答哪些群体读出会随每个工程轴变化，以及是否存在只属于 PC-loss 的方向。"
        "所有 profile 都是未拟合的工程竞争者，不能解释为 SCA 亚型或已证实的 PC→核突触病理。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-ms", type=float, default=1000.0)
    args = parser.parse_args()
    raise SystemExit(run(args.output, duration_ms=args.duration_ms))
