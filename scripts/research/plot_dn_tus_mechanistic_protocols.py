from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt

from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan


PROTOCOLS = (
    "enhancement_direct_gain.json",
    "suppression_local_inhibitory_recruitment.json",
    "suppression_slow_tonic_gaba.json",
    "biphasic_enhancement_post_suppression.json",
)
CELL_LABELS = {
    "dn_excitatory_glutamatergic": "DN_E",
    "dn_inhibitory_local": "DN_I_local",
    "dn_inhibitory_nucleo_olivary": "DN_I_NO",
}
COLORS = {
    "dn_excitatory_glutamatergic": "#D55E00",
    "dn_inhibitory_local": "#0072B2",
    "dn_inhibitory_nucleo_olivary": "#009E73",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--protocol-dir",
        type=Path,
        default=Path("assets/protocols/dn_tus/mechanistic"),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    figure_dir = output_dir / "figures"
    source_dir = output_dir / "source_data"
    figure_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    figure, axes = plt.subplots(len(PROTOCOLS), 4, figsize=(14, 10), sharex=False)
    manifest = {"evidence_status": "hypothesis_only", "protocols": []}
    for row, filename in enumerate(PROTOCOLS):
        protocol_path = (args.protocol_dir / filename).resolve()
        plan = build_mechanistic_runtime_plan(protocol_path, mode="combined", dt_ms=1.0)
        csv_path = source_dir / f"{protocol_path.stem}_waveforms.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "time_ms",
                    "cell_type",
                    "g_fast_ns",
                    "g_k_us_ns",
                    "g_gaba_tonic_ns",
                    "sensory_rate_hz",
                ]
            )
            for cell_type, waveform in plan.waveforms.items():
                for index, time_ms in enumerate(waveform.times_ms):
                    writer.writerow(
                        [
                            time_ms,
                            cell_type,
                            waveform.g_fast_ns[index],
                            waveform.g_k_us_ns[index],
                            waveform.g_gaba_tonic_ns[index],
                            plan.sensory_rate_hz[index],
                        ]
                    )
        for cell_type, waveform in plan.waveforms.items():
            color = COLORS[cell_type]
            label = CELL_LABELS[cell_type]
            axes[row, 0].plot(waveform.times_ms, waveform.g_fast_ns, color=color, label=label)
            axes[row, 1].plot(waveform.times_ms, waveform.g_k_us_ns, color=color, label=label)
            axes[row, 2].plot(waveform.times_ms, waveform.g_gaba_tonic_ns, color=color, label=label)
        axes[row, 3].plot(
            next(iter(plan.waveforms.values())).times_ms,
            plan.sensory_rate_hz,
            color="#CC79A7",
        )
        axes[row, 0].set_ylabel(protocol_path.stem.replace("_", "\n"), fontsize=8)
        manifest["protocols"].append(
            {
                "protocol_id": plan.protocol_id,
                "protocol_path": str(protocol_path),
                "source_data": str(csv_path),
                "metadata": dict(plan.metadata),
            }
        )
    for column, title in enumerate(
        ("Fast excitation", "K/AHP conductance", "Tonic GABA", "Sensory drive")
    ):
        axes[0, column].set_title(title)
        axes[-1, column].set_xlabel("Time (ms)")
    axes[0, 0].legend(frameon=False, ncol=3, fontsize=7)
    for axis in axes.flat:
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Mechanistic DN-TUS protocol executors (hypothesis-only)", y=1.01)
    figure.tight_layout()
    figure_path = figure_dir / "dn_tus_mechanistic_protocol_overview.png"
    figure.savefig(figure_path, dpi=220, bbox_inches="tight")
    figure.savefig(figure_path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(figure)
    manifest["figure"] = str(figure_path)
    (output_dir / "mechanistic_protocol_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
