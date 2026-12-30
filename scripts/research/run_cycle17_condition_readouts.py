"""Run H/D/TUS engineering conditions on one fixed scaffold.

The disease profile and TUS rows are explicitly synthetic engineering inputs.
This is a condition-level smoke readout for the current framework, not an
animal or treatment result.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dn_sca_tus.full_network import (
    AcousticExposure, FullNetworkRunner, build_default_manifest, cell_endpoints,
    roster, summarize_cells,
)
from dn_sca_tus.full_network.disease import UNSPECIFIED
from dn_sca_tus.full_network.mechanism_profiles import pc_loss_intrinsic_compensation_candidate
from dn_sca_tus.full_network.tus_bidirectional import (
    BidirectionalTUSRequest, CellTypeTransfer, evaluate_bidirectional_tus,
)
from scripts.research.network_artifacts import context, fresh, index, save


POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")


def transfers():
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100., 1000., .1, .8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer("Lat_I_local_L", .008, -1, 100., 1000., .1, .8, "synthetic"),
        "Lat_I_NO_L": CellTypeTransfer("Lat_I_NO_L", .004, -1, 100., 1000., .1, .8, "synthetic"),
    }


def serialise(value):
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): serialise(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [serialise(v) for v in value]
    return value


def run(output: Path, *, seed: int = 23, duration_ms: float = 1000.) -> int:
    folder = fresh(output)
    manifest = build_default_manifest()
    hypothesis = pc_loss_intrinsic_compensation_candidate(
        manifest, pc_factor=.80, lat_e_bias_factor=.90, local_inhibitory_factor=1.10,
    )
    profile = hypothesis.to_profile(manifest)
    runner = FullNetworkRunner(
        manifest, seed=seed, dt_ms=.1, exchange_ms=.5,
        disease_profiles={UNSPECIFIED: profile},
    )
    rows = {}
    for condition in ("H_sham", "D_sham"):
        receipt, raw = runner.run_raw(condition, duration_ms=duration_ms)
        summary = summarize_cells(cell_endpoints(raw), roster(raw))
        rows[condition] = {
            "receipt": serialise(receipt.__dict__),
            "population": {pop: serialise(summary[pop]) for pop in POPS},
            "evidence_label": receipt.evidence_label,
            "disease_status": receipt.disease_status,
        }
    base = dict(
        route="direct_lcn", pressure_pa=500., carrier_frequency_khz=480.,
        pulse_repetition_hz=1000., duty_cycle=.5, duration_ms=duration_ms,
        targets=("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"), synthetic_opt_in=True,
    )
    exposure = AcousticExposure(
        "direct_lcn", 500., 480., 1000., .5, "Lat_E_L", stop_ms=duration_ms,
    )
    for mode in ("inhibit", "excite"):
        request = BidirectionalTUSRequest(mode=mode, **base)
        transfer = evaluate_bidirectional_tus(request, transfers())
        receipt, raw = runner.run_raw(
            "D_TUS", duration_ms=duration_ms, exposure=exposure,
            tus_route_override="direct_lcn",
            tus_signed_current_pa=transfer.signed_current_pa,
            tus_current_evidence_label=transfer.evidence_label,
        )
        summary = summarize_cells(cell_endpoints(raw), roster(raw))
        key = "D_TUS_" + mode
        rows[key] = {
            "request": transfer.receipt(),
            "receipt": serialise(receipt.__dict__),
            "population": {pop: serialise(summary[pop]) for pop in POPS},
            "evidence_label": receipt.evidence_label,
            "disease_status": receipt.disease_status,
        }
    payload = {
        "schema": "cycle17-condition-readouts/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "seed": seed, "duration_ms": duration_ms, "dt_ms": .1, "exchange_ms": .5,
        "hypothesis": hypothesis.receipt(), "conditions": rows,
        "checks": {
            "fixed_graph": all(row["receipt"]["dynamic_backend_cells"] == 2576 for row in rows.values()),
            "condition_roster": set(rows) == {"H_sham", "D_sham", "D_TUS_inhibit", "D_TUS_excite"},
            "opposite_signed_current": all(
                rows["D_TUS_excite"]["request"]["signed_current_pa"][pop]
                == -rows["D_TUS_inhibit"]["request"]["signed_current_pa"][pop]
                for pop in ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
            ),
            "synthetic_boundary": all(
                row["receipt"]["biological_validation"] is False and row["receipt"]["animal_count"] == 0
                for row in rows.values()
            ),
        },
        "claim_boundary": (
            "Condition-level engineering smoke readout using one hypothesis profile and synthetic "
            "direct-LCN transfer rows. It does not estimate SCA parameters, calibrate pressure or "
            "prove direct TUS action, correction, efficacy or behavior."
        ),
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
    }
    save(folder / "receipt.json", payload)
    labels = ("H_sham", "D_sham", "D_TUS_inhibit", "D_TUS_excite")
    colors = ("#397D91", "#6B7280", "#B98250", "#A65D5D")
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.5), constrained_layout=True)
    for ax, metric, title in zip(axes, ("firing_rate_hz", "cv2", "long_pause_fraction"),
                                ("Firing rate (Hz)", "CV2", "Long-pause fraction")):
        vals = [rows[label]["population"]["Lat_E_L"].get(metric) for label in labels]
        finite = np.asarray([np.nan if value is None else float(value) for value in vals])
        x = np.arange(len(labels))
        keep = np.isfinite(finite)
        ax.bar(x[keep], finite[keep], color=np.asarray(colors)[keep], width=.7)
        ax.set_xticks(x, ["H\nsham", "D\nsham", "D+TUS\ninhibit", "D+TUS\nexcite"], fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=.25)
        ax.set_axisbelow(True)
    fig.suptitle("Engineering condition readout · Lat_E", fontsize=12)
    fig.savefig(folder / "condition_readouts.png", dpi=220)
    fig.savefig(folder / "condition_readouts.svg")
    plt.close(fig)
    (folder / "REPORT_zh.md").write_text(
        "# cycle-17 基线、SCA 候选与双向 TUS 工程读出\n\n"
        "本轮在同一固定 scaffold 上并排运行 H_sham、D_sham、D_TUS inhibit 和 D_TUS excite。"
        "D 条件使用未命名的 PC-loss + intrinsic/local compensation engineering hypothesis，"
        "TUS 使用 synthetic direct-LCN signed transfer。\n\n"
        "图和 JSON 收据用于检查条件入口、群体读出和双向符号。没有真实动物、亚型匹配参数、"
        "脑内声压或细胞 transfer，因此不能解释为 SCA 病理、超声疗效或机制验证。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--duration-ms", type=float, default=1000.)
    args = parser.parse_args()
    raise SystemExit(run(args.output, seed=args.seed, duration_ms=args.duration_ms))
