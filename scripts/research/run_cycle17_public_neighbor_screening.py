"""Screen a predeclared engineering grid against a public-neighbor direction.

This is a diagnostic boundary test, not an SCA3 calibration.  Public deep
cerebellar-nucleus recordings are not silently mapped to mouse lateral-nucleus
cells.  The grid only asks whether the current scaffold can produce a *low-rate
and/or irregular* direction under explicit pathway and intrinsic perturbations,
and whether that direction survives several network seeds.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest, cell_endpoints, roster, summarize_cells
from dn_sca_tus.full_network.mechanism_profiles import sca3_like_low_rate_irregularity_from_manifest
from scripts.research.network_artifacts import context, fresh, index, save


METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
SEEDS = (23, 29, 31)
PC_FACTORS = (0.40, 0.60, 0.80, 1.00)
BIAS_FACTORS = (0.30, 0.50, 0.70, 0.90, 1.10)
POPULATION = "Lat_E_L"


def _finite_or_none(value: Any):
    if value is None:
        return None
    value = float(value)
    return value if np.isfinite(value) else None


def _one_readout(manifest, *, seed: int, pc_factor: float, bias_factor: float, duration_ms: float):
    hypothesis = sca3_like_low_rate_irregularity_from_manifest(
        manifest, pc_factor=pc_factor, lat_e_bias_factor=bias_factor
    )
    profile = hypothesis.to_profile(manifest)
    runner = FullNetworkRunner(
        manifest, seed=seed, dt_ms=0.1, exchange_ms=0.5,
        disease_profiles={"SCA_unspecified": profile},
    )
    receipt, raw = runner.run_raw("D_sham", duration_ms=duration_ms)
    summary = summarize_cells(cell_endpoints(raw), roster(raw))[POPULATION]
    return {
        "seed": seed,
        "pc_factor": pc_factor,
        "lat_e_bias_factor": bias_factor,
        "metrics": {metric: _finite_or_none(summary.get(metric)) for metric in METRICS},
        "n_cells": int(summary["n_cells"]),
        "n_active": int(summary["n_active"]),
        "n_silent": int(summary["n_silent"]),
        "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
        "evidence_label": receipt.evidence_label,
        "biological_validation": bool(receipt.biological_validation),
        "animal_count": int(receipt.animal_count),
    }


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for metric in METRICS:
        values = [r["metrics"][metric] for r in rows if r["metrics"][metric] is not None]
        if not values:
            out[metric] = {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
            continue
        arr = np.asarray(values, dtype=float)
        out[metric] = {
            "n": int(arr.size),
            "mean": float(np.mean(arr)),
            "sd": float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
            "min": float(np.min(arr)),
            "max": float(np.max(arr)),
        }
    return out


def run(output: Path, *, duration_ms: float = 1000.0) -> int:
    folder = fresh(output)
    manifest = build_default_manifest()
    rows: list[dict[str, Any]] = []
    for pc_factor in PC_FACTORS:
        for bias_factor in BIAS_FACTORS:
            for seed in SEEDS:
                rows.append(_one_readout(
                    manifest, seed=seed, pc_factor=pc_factor,
                    bias_factor=bias_factor, duration_ms=duration_ms,
                ))

    grouped: dict[str, Any] = {}
    for pc_factor in PC_FACTORS:
        for bias_factor in BIAS_FACTORS:
            key = f"pc_{pc_factor:.2f}__bias_{bias_factor:.2f}"
            subset = [r for r in rows if r["pc_factor"] == pc_factor and r["lat_e_bias_factor"] == bias_factor]
            grouped[key] = {
                "pc_factor": pc_factor,
                "lat_e_bias_factor": bias_factor,
                "aggregate": _aggregate(subset),
                "per_seed": subset,
            }

    # A directional screen is intentionally descriptive.  It does not select a
    # parameter or claim that the public neighbor readout belongs to Lat_E_L.
    h_rows = []
    h_runner = FullNetworkRunner(manifest, seed=SEEDS[0], dt_ms=0.1, exchange_ms=0.5)
    h_receipt, h_raw = h_runner.run_raw("H_sham", duration_ms=duration_ms)
    h_summary = summarize_cells(cell_endpoints(h_raw), roster(h_raw))[POPULATION]
    h_metrics = {metric: _finite_or_none(h_summary.get(metric)) for metric in METRICS}

    low_rate_candidates = []
    for key, value in grouped.items():
        rate = value["aggregate"]["firing_rate_hz"]["mean"]
        if rate is not None and h_metrics["firing_rate_hz"] is not None and rate < h_metrics["firing_rate_hz"]:
            low_rate_candidates.append(key)

    payload = {
        "schema": "cycle17-public-neighbor-direction-screening/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "population": POPULATION,
        "duration_ms": duration_ms,
        "dt_ms": 0.1,
        "exchange_ms": 0.5,
        "seeds": list(SEEDS),
        "grid": {"pc_factor": list(PC_FACTORS), "lat_e_bias_factor": list(BIAS_FACTORS)},
        "healthy_reference": {
            "seed": SEEDS[0], "metrics": h_metrics,
            "dynamic_backend_cells": int(h_receipt.dynamic_backend_cells),
            "evidence_label": h_receipt.evidence_label,
            "biological_validation": bool(h_receipt.biological_validation),
            "animal_count": int(h_receipt.animal_count),
        },
        "cells": grouped,
        "rows": rows,
        "screen_summary": {
            "low_rate_below_single_seed_healthy_reference": low_rate_candidates,
            "n_grid_points": len(grouped),
            "n_runs": len(rows),
        },
        "claim_boundary": (
            "This is a synthetic engineering direction screen. It does not fit SCA3, "
            "does not map public deep-nucleus data to mouse Lat_E_L, does not select a "
            "disease profile, and does not support a TUS or mechanistic conclusion. "
            "All rows use real_samples=0, animal_count=0 and biological_validation=false."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "checks": {
            "grid_complete": len(rows) == len(SEEDS) * len(PC_FACTORS) * len(BIAS_FACTORS),
            "fixed_graph": all(r["dynamic_backend_cells"] == 2576 for r in rows)
            and int(h_receipt.dynamic_backend_cells) == 2576,
            "finite_or_explicit_undefined": all(
                value is None or np.isfinite(float(value))
                for r in rows for value in r["metrics"].values()
            ),
            "synthetic_boundary": all(
                not r["biological_validation"] and r["animal_count"] == 0
                for r in rows
            ) and not h_receipt.biological_validation and h_receipt.animal_count == 0,
            "no_parameter_selection": True,
        },
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 公开邻近方向工程筛选\n\n"
        "本收据在预先冻结的 PC 因子 × Lat_E 内在 bias 因子网格上运行三枚随机种子，"
        "只检查当前 scaffold 是否能产生低放电率和/或不规则方向，以及该方向是否依赖单一 seed。\n\n"
        "公开 SCA3 深部核研究与本模型的物种、亚型、年龄、核团和细胞身份并不完全匹配，"
        "因此本轮不把任何网格点称为 SCA3 参数，也不按结果选择参数。低率候选只表示"
        "后续真实数据进入时需要保留的竞争模型方向。所有结果均为 synthetic/engineering。\n",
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
