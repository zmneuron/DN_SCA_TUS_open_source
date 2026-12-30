"""Run a synthetic direct-LCN bidirectional matrix across competing profiles."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dn_sca_tus.full_network import (
    AcousticExposure, BidirectionalTUSRequest, CellTypeTransfer, FullNetworkRunner,
    build_default_manifest, cell_endpoints, evaluate_bidirectional_tus, roster,
    summarize_cells,
)
from dn_sca_tus.full_network.mechanism_profiles import (
    pc_inhibitory_release_loss,
    pc_loss_intrinsic_compensation_candidate,
    sca3_like_low_rate_irregularity_from_manifest,
)
from scripts.research.network_artifacts import context, fresh, index, save


SEEDS = (23, 29, 31)
PROFILES = ("PC_loss_only", "intrinsic_only", "PC_loss_plus_intrinsic")
MODES = ("sham", "inhibit", "excite")
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
TARGETS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")


def _transfers():
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer("Lat_I_local_L", 0.008, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_NO_L": CellTypeTransfer("Lat_I_NO_L", 0.004, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
    }


def _profiles(manifest):
    return {
        "PC_loss_only": pc_inhibitory_release_loss(factor=0.80).to_profile(manifest),
        "intrinsic_only": sca3_like_low_rate_irregularity_from_manifest(
            manifest, pc_factor=1.00, lat_e_bias_factor=0.90
        ).to_profile(manifest),
        "PC_loss_plus_intrinsic": pc_loss_intrinsic_compensation_candidate(
            manifest, pc_factor=0.80, lat_e_bias_factor=0.90, local_inhibitory_factor=1.10
        ).to_profile(manifest),
    }


def _run(manifest, profile, *, seed: int, mode: str, duration_ms: float):
    runner = FullNetworkRunner(
        manifest, seed=seed, dt_ms=0.1, exchange_ms=0.5,
        disease_profiles={"SCA_unspecified": profile},
    )
    kwargs: dict[str, Any] = {}
    if mode != "sham":
        request = BidirectionalTUSRequest(
            route="direct_lcn", mode=mode, pressure_pa=500.0,
            carrier_frequency_khz=480.0, pulse_repetition_hz=1000.0,
            duty_cycle=0.5, duration_ms=duration_ms, targets=TARGETS,
            synthetic_opt_in=True,
        )
        transfer = evaluate_bidirectional_tus(request, _transfers())
        kwargs.update(
            exposure=AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5,
                                      "Lat_E_L", stop_ms=duration_ms),
            tus_route_override="direct_lcn",
            tus_signed_current_pa=transfer.signed_current_pa,
            tus_current_evidence_label=transfer.evidence_label,
        )
        request_receipt = transfer.receipt()
    else:
        request_receipt = None
    receipt, raw = runner.run_raw("D_sham" if mode == "sham" else "D_TUS",
                                  duration_ms=duration_ms, **kwargs)
    summary = summarize_cells(cell_endpoints(raw), roster(raw))
    return {
        "mode": mode,
        "seed": seed,
        "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
        "tus_active_time_fraction": float(receipt.tus_active_time_fraction),
        "request": request_receipt,
        "population": {
            pop: {metric: (None if summary[pop].get(metric) is None or not np.isfinite(float(summary[pop][metric]))
                           else float(summary[pop][metric])) for metric in METRICS}
            for pop in POPS
        },
        "biological_validation": bool(receipt.biological_validation),
        "animal_count": int(receipt.animal_count),
    }


def _paired_deltas(rows):
    by_seed = {(r["profile"], r["seed"], r["mode"]): r for r in rows}
    out = {}
    for profile in PROFILES:
        out[profile] = {}
        for mode in ("inhibit", "excite"):
            out[profile][mode] = {}
            for pop in POPS:
                out[profile][mode][pop] = {}
                for metric in METRICS:
                    values = []
                    for seed in SEEDS:
                        a = by_seed[(profile, seed, mode)]["population"][pop][metric]
                        b = by_seed[(profile, seed, "sham")]["population"][pop][metric]
                        if a is not None and b is not None:
                            values.append(a - b)
                    arr = np.asarray(values, dtype=float)
                    out[profile][mode][pop][metric] = {
                        "n": int(arr.size),
                        "mean": None if arr.size == 0 else float(arr.mean()),
                        "sd": None if arr.size < 2 else float(arr.std(ddof=1)),
                    }
    return out


def _plot(payload, path: Path):
    deltas = payload["paired_deltas_vs_D_sham"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
    colors = {"inhibit": "#397D91", "excite": "#A65D5D"}
    x = np.arange(len(POPS), dtype=float)
    width = 0.32
    for ax, metric, label in zip(axes, ("firing_rate_hz", "cv2"), ("Δ firing rate (Hz)", "Δ CV2")):
        for i, profile in enumerate(PROFILES):
            for j, mode in enumerate(("inhibit", "excite")):
                vals = [deltas[profile][mode][pop][metric]["mean"] for pop in POPS]
                vals = np.asarray([np.nan if v is None else v for v in vals], dtype=float)
                offset = (i - 1) * 1.8 * width + (j - 0.5) * width
                ax.bar(x + offset, vals, width=width, color=colors[mode], alpha=0.9 if i != 1 else 0.65,
                       label=f"{profile}/{mode}" if i == 0 else None)
        ax.axhline(0, color="#374151", linewidth=0.8)
        ax.set_xticks(x, ["Lat_E", "Lat_I_local", "Lat_I_NO", "IO"])
        ax.set_ylabel(label)
        ax.set_title(metric)
        ax.grid(axis="y", alpha=0.25)
        ax.set_axisbelow(True)
    axes[0].legend(frameon=False, fontsize=7, ncol=2)
    fig.suptitle("Synthetic direct-LCN TUS bidirectional matrix · paired with D_sham", fontsize=12)
    fig.savefig(path, dpi=240)
    fig.savefig(path.with_suffix(".svg"))
    plt.close(fig)


def run(output: Path, *, duration_ms: float = 1000.0) -> int:
    folder = fresh(output)
    manifest = build_default_manifest()
    profiles = _profiles(manifest)
    rows = []
    for profile_name, profile in profiles.items():
        for seed in SEEDS:
            for mode in MODES:
                row = _run(manifest, profile, seed=seed, mode=mode, duration_ms=duration_ms)
                row["profile"] = profile_name
                rows.append(row)
    payload = {
        "schema": "cycle17-tus-competitor-matrix/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "duration_ms": duration_ms, "dt_ms": 0.1, "exchange_ms": 0.5,
        "seeds": list(SEEDS), "profiles": list(PROFILES), "modes": list(MODES),
        "populations": list(POPS), "metrics": list(METRICS), "rows": rows,
        "paired_deltas_vs_D_sham": _paired_deltas(rows),
        "claim_boundary": (
            "Synthetic signed direct-LCN transfer matrix. Inhibit/excite are opposite conventions under "
            "the declared synthetic rows. This does not calibrate pressure, establish direct cellular action, "
            "identify an SCA mechanism or show treatment efficacy."
        ),
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
        "checks": {
            "complete": len(rows) == len(PROFILES) * len(SEEDS) * len(MODES),
            "fixed_graph": all(r["dynamic_backend_cells"] == 2576 for r in rows),
            "sham_zero": all(r["tus_active_time_fraction"] == 0.0 for r in rows if r["mode"] == "sham"),
            "active_fraction": all(r["tus_active_time_fraction"] == 0.5 for r in rows if r["mode"] != "sham"),
            "opposite_transfer": all(
                next(r for r in rows if r["profile"] == profile and r["seed"] == seed and r["mode"] == "inhibit")["request"]["signed_current_pa"][target]
                == -next(r for r in rows if r["profile"] == profile and r["seed"] == seed and r["mode"] == "excite")["request"]["signed_current_pa"][target]
                for profile in PROFILES for seed in SEEDS for target in TARGETS
            ),
            "boundary": all(not r["biological_validation"] and r["animal_count"] == 0 for r in rows),
        },
    }
    save(folder / "receipt.json", payload)
    _plot(payload, folder / "tus_competitor_matrix.png")
    (folder / "REPORT_zh.md").write_text(
        "# TUS 双向竞争模型矩阵\n\n"
        "本轮在三个工程 profile、三个 seed 和 direct-LCN synthetic inhibit/excite 条件下运行配对矩阵。"
        "每个 TUS 状态都与同 seed 的 D_sham 比较，保留 Lat_E、Lat_I_local、Lat_I_NO 和 IO 的变化。\n\n"
        "矩阵只验证双向 transfer 接口能在不同候选下运行，不能把 signed current 解释成脑内压力、"
        "细胞直接作用或治疗效果。\n",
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
