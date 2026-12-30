"""Render the competing-mechanism delta-firing engineering figure."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
CONDITIONS = ("PC_loss_only", "intrinsic_only", "local_compensation", "PC_loss_plus_intrinsic")
COLORS = ("#397D91", "#B98250", "#7A6A9A", "#A65D5D")


def render(receipt: Path, output: Path) -> int:
    data = json.loads(receipt.read_text(encoding="utf-8"))
    deltas = data["deltas_vs_H_sham"]
    values = np.asarray([
        [np.nan if deltas[c][p]["firing_rate_hz"] is None else deltas[c][p]["firing_rate_hz"] for p in POPS]
        for c in CONDITIONS
    ], dtype=float)
    fig, ax = plt.subplots(figsize=(9.0, 4.4), constrained_layout=True)
    x = np.arange(len(POPS), dtype=float)
    width = 0.18
    for i, (condition, color) in enumerate(zip(CONDITIONS, COLORS)):
        ax.bar(x + (i - 1.5) * width, values[i], width=width, color=color, label=condition)
    ax.axhline(0.0, color="#374151", linewidth=0.8)
    ax.set_xticks(x, ["Lat_E", "Lat_I_local", "Lat_I_NO", "IO"])
    ax.set_ylabel("Δ firing rate vs H_sham (Hz)")
    ax.set_title("Competing mechanisms · synthetic multi-seed engineering readout")
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, ncol=2)
    fig.savefig(output, dpi=240)
    fig.savefig(output.with_suffix(".svg"))
    plt.close(fig)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(render(args.receipt, args.output))
