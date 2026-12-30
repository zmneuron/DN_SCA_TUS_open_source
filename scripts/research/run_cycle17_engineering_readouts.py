"""Run a labelled engineering readout for the current PC-loss/TUS scaffold.

This script deliberately uses one named *engineering hypothesis* and synthetic
cell-transfer rows. It is a regression artifact for checking that the same
fixed graph can expose the four-state exchange and the signed direct-LCN TUS
axis. It must not be used as an SCA subtype fit, a treatment-dose estimate or
an efficacy result.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dn_sca_tus.full_network import AcousticExposure, build_default_manifest
from dn_sca_tus.full_network.disease import UNSPECIFIED
from dn_sca_tus.full_network.mechanism import NetworkState, four_network_exchange
from dn_sca_tus.full_network.mechanism_profiles import pc_loss_intrinsic_compensation_candidate
from dn_sca_tus.full_network.tus_bidirectional import (
    BidirectionalTUSRequest, CellTypeTransfer, evaluate_bidirectional_tus,
)
from scripts.research.network_artifacts import context, fresh, index, save


METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
TARGETS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
POPULATIONS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
MODES = ("inhibit", "excite")


def _transfers() -> dict[str, CellTypeTransfer]:
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer("Lat_I_local_L", 0.008, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_NO_L": CellTypeTransfer("Lat_I_NO_L", 0.004, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
    }


def _run_mode(manifest, pathway_overrides, intrinsic, mode: str, *, seed: int, duration_ms: float):
    request = BidirectionalTUSRequest(
        route="direct_lcn", mode=mode, pressure_pa=500.0,
        carrier_frequency_khz=480.0, pulse_repetition_hz=1000.0,
        duty_cycle=0.5, duration_ms=duration_ms, targets=TARGETS,
        synthetic_opt_in=True,
    )
    transfer = evaluate_bidirectional_tus(request, _transfers())
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L",
        stop_ms=duration_ms,
    )
    disease = NetworkState("D", pathway_overrides, {})
    tus = NetworkState(
        "U", pathway_overrides, {}, tus_route="direct_lcn", exposure=exposure,
        tus_signed_current_pa=transfer.signed_current_pa,
        tus_current_evidence_label=transfer.evidence_label,
    )
    out = {}
    for metric in METRICS:
        result = four_network_exchange(
            manifest, disease_input=disease, tus_input=tus,
            disease_intrinsic=intrinsic, tus_intrinsic=intrinsic,
            seed=seed, duration_ms=duration_ms, dt_ms=0.1, exchange_ms=0.5,
            metric=metric, readout_population="total", readout_sample="common",
            record_inputs=True, comparison_mode="engineering",
        )
        payload = result.to_dict()
        out[metric] = {
            "readouts": payload["readouts"],
            "population_readouts": {
                pop: {
                    state: payload["population_readouts"][state][pop].get(metric)
                    for state in ("DD", "UD", "DU", "UU")
                }
                for pop in POPULATIONS
            },
            "delta_input": payload["delta_input"],
            "delta_intrinsic": payload["delta_intrinsic"],
            "delta_total": payload["delta_total"],
            "interaction": payload["interaction"],
            "evidence_label": payload["evidence_label"],
            "biological_validation": payload["biological_validation"],
            "animal_count": payload["animal_count"],
        }
    return {"request": transfer.receipt(), "metrics": out}


def _plot(payload: dict, path: Path) -> None:
    labels = ["DD\nSCA", "UD\nSCA+TUS", "DU\nSCA", "UU\nSCA+TUS"]
    colors = ["#6B7280", "#397D91", "#9CA3AF", "#B98250"]
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4), constrained_layout=True)
    panels = (("firing_rate_hz", "Lat_E_L", "Firing rate (Hz)"),
              ("cv2", "Lat_E_L", "CV2"),
              ("long_pause_fraction", "Lat_E_L", "Long-pause fraction"))
    for ax, (metric, pop, title) in zip(axes, panels):
        values = [payload["modes"]["inhibit"]["metrics"][metric]["population_readouts"][pop][state]
                  for state in ("DD", "UD", "DU", "UU")]
        vals = [np.nan if value is None else float(value) for value in values]
        x = np.arange(4)
        finite = np.isfinite(vals)
        ax.bar(x[finite], np.asarray(vals)[finite], color=np.asarray(colors)[finite], width=0.7)
        ax.set_xticks(x, labels, fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=0.25)
        ax.set_axisbelow(True)
        if not finite.any():
            ax.text(0.5, 0.5, "undefined", ha="center", va="center", transform=ax.transAxes)
    fig.suptitle("Synthetic engineering readout · direct-LCN inhibit probe", fontsize=12)
    fig.savefig(path, dpi=220)
    fig.savefig(path.with_suffix(".svg"))
    plt.close(fig)


def run(output: Path, *, seed: int = 23, duration_ms: float = 1000.0) -> int:
    folder = fresh(output)
    manifest = build_default_manifest()
    hypothesis = pc_loss_intrinsic_compensation_candidate(
        manifest, pc_factor=0.80, lat_e_bias_factor=0.90,
        local_inhibitory_factor=1.10,
    )
    profile = hypothesis.to_profile(manifest)
    intrinsic = {pop: dict(fields) for pop, fields in profile.intrinsic_overrides.items()}
    payload = {
        "schema": "cycle17-engineering-readouts/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "seed": seed,
        "duration_ms": duration_ms,
        "dt_ms": 0.1,
        "exchange_ms": 0.5,
        "hypothesis": hypothesis.receipt(),
        "profile_name": profile.name,
        "profile_lookup_key": UNSPECIFIED,
        "modes": {},
        "claim_boundary": (
            "Synthetic direct-LCN signed-current readouts on the fixed reduced scaffold. "
            "The PC-loss profile and transfer rows are engineering anchors. Results do not "
            "represent an SCA subtype, measured animal physiology, intracranial pressure, "
            "TUS efficacy, or a causal mechanism."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    for mode in MODES:
        payload["modes"][mode] = _run_mode(
            manifest, dict(profile.pathway_overrides), intrinsic, mode,
            seed=seed, duration_ms=duration_ms,
        )
    exc = payload["modes"]["excite"]["request"]["signed_current_pa"]
    inh = payload["modes"]["inhibit"]["request"]["signed_current_pa"]
    payload["checks"] = {
        "fixed_graph": all(
            r["request"]["request"]["route"] == "direct_lcn"
            for r in payload["modes"].values()
        ),
        "signed_transfer_opposite": all(exc[k] == -inh[k] for k in TARGETS),
        "synthetic_boundary": all(
            all(row["metrics"][metric]["biological_validation"] is False
                and row["metrics"][metric]["animal_count"] == 0
                for metric in METRICS)
            for row in payload["modes"].values()
        ),
    }
    save(folder / "receipt.json", payload)
    _plot(payload, folder / "engineering_readouts.png")
    (folder / "REPORT_zh.md").write_text(
        "# cycle-17 合成工程读出\n\n"
        "本轮在固定 22-population scaffold 上运行一个明确标记的 PC-loss + intrinsic/local "
        "compensation 工程候选，并分别施加 direct-LCN synthetic inhibit 与 excite transfer。"
        "DD/UD/DU/UU 只用于拆分输入侧和内在侧的工程贡献。\n\n"
        "结果可用于检查 signed current、四态闭合和群体读出管线。由于没有真实动物、SCA "
        "亚型、细胞转移函数或脑内声压，所有值均为 engineering/synthetic，不能解释为疾病表型、"
        "超声治疗或机制验证。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--duration-ms", type=float, default=1000.0)
    args = parser.parse_args()
    raise SystemExit(run(args.output, seed=args.seed, duration_ms=args.duration_ms))
