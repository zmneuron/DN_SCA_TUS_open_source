"""Plot the frozen cycle-14 parameter-range engineering probe for cycle 15."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


SOURCE = Path("research/full_network_rebuild_20261219/cycle_14/parameter_range_probe_01/result.json")


def plot(output: Path) -> None:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    rows = payload["rows"]
    selected = "anchor_080_090_110"
    keys = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
    labels = ("H_sham", "D_sham", "D_TUS")
    colors = ("#3A6EA5", "#B44C4C", "#4B8B5A")
    values = {}
    errors = {}
    for condition in labels:
        candidate = "healthy_reference" if condition == "H_sham" else selected
        subset = [r["metrics"] for r in rows if r["candidate"] == candidate and r["condition"] == condition]
        values[condition] = [float(np.mean([item[key] for item in subset])) for key in keys]
        errors[condition] = [float(np.std([item[key] for item in subset], ddof=1)) for key in keys]

    output.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 4, figsize=(12.0, 3.6), constrained_layout=True)
    x = np.arange(len(labels))
    for index, (axis, key) in enumerate(zip(axes, keys)):
        means = [values[label][index] for label in labels]
        sds = [errors[label][index] for label in labels]
        axis.bar(x, means, yerr=sds, color=colors, width=.62, capsize=3,
                 error_kw={"elinewidth": 1.0, "capthick": 1.0})
        axis.set_title({
            "firing_rate_hz": "Lat_E rate (Hz)",
            "cv2": "Lat_E CV2",
            "isi_cv": "Lat_E ISI-CV",
            "long_pause_fraction": "Long-pause fraction",
        }[key], fontsize=10)
        axis.set_xticks(x, labels, rotation=25, ha="right")
        axis.grid(axis="y", color="#D9D9D9", linewidth=.7)
        axis.set_axisbelow(True)
        for spine in ("top", "right"):
            axis.spines[spine].set_visible(False)
    fig.suptitle(
        "PC–LCN–TUS engineering probe · anchor 0.80 / 0.90 / 1.10",
        fontsize=12, fontweight="bold")
    fig.text(.5, -.03,
             "Mean ± SD across five computational seeds. Seeds are not animals. "
             "Synthetic fixed-scaffold probe, biological_validation=false.",
             ha="center", fontsize=8.5)
    fig.savefig(output, dpi=300, bbox_inches="tight")
    fig.savefig(output.with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)

    summary = {
        "schema": "cycle15-engineering-status-figure/1",
        "source": str(SOURCE),
        "candidate": selected,
        "conditions": labels,
        "metrics": {label: {key: {"mean": values[label][i], "sd": errors[label][i]}
                             for i, key in enumerate(keys)} for label in labels},
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "Engineering visualization only. Computational seeds are not animals.",
    }
    output.with_name("engineering_status_receipt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    plot(parser.parse_args().output)

