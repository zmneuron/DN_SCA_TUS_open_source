from __future__ import annotations

import csv
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

import h5py
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[4]
PACKAGE = Path(__file__).resolve().parents[2]
RESULTS = PACKAGE / "reproduction" / "results"
FIGURES = PACKAGE / "reproduction" / "figures"
LOGS = PACKAGE / "reproduction" / "logs"

DN_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)
COLORS = {
    "dn_excitatory_glutamatergic": "#2B6F9C",
    "dn_inhibitory_local": "#D98E32",
    "dn_inhibitory_nucleo_olivary": "#8C5AA6",
    "purkinje_cell": "#777777",
}


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def placement_positions(handle: h5py.File, population: str) -> np.ndarray:
    chunks = []
    for chunk in handle["placement"][population].values():
        if "position" in chunk:
            chunks.append(np.asarray(chunk["position"], dtype=float))
    return np.vstack(chunks)


def ellipsoid_pressure(positions: np.ndarray, center: np.ndarray, lateral_fwhm: float, axial_fwhm: float) -> np.ndarray:
    delta = positions - center
    exponent = -4.0 * math.log(2.0) * (
        (delta[:, 0] ** 2 + delta[:, 1] ** 2) / lateral_fwhm**2
        + delta[:, 2] ** 2 / axial_fwhm**2
    )
    return np.exp(exponent)


def acoustic_reproduction() -> tuple[dict[str, np.ndarray], list[dict]]:
    scaffold = ROOT / "assets/scaffolds/dentate_nucleus_normal_v2.hdf5"
    with h5py.File(scaffold, "r") as handle:
        positions = {name: placement_positions(handle, name) for name in (*DN_TYPES, "purkinje_cell")}
    dn_all = np.vstack([positions[name] for name in DN_TYPES])
    center = dn_all.mean(axis=0)
    fields = {
        "registry_broad_proxy": (2500.0, 8000.0),
        "geometry_screening_proxy": (500.0, 100.0),
    }
    rows = []
    pressure_by_case = {}
    for case, (lateral, axial) in fields.items():
        pressure_by_case[case] = {}
        for population, points in positions.items():
            pressure = ellipsoid_pressure(points, center, lateral, axial)
            pressure_by_case[case][population] = pressure
            rows.append({
                "case": case,
                "population": population,
                "cell_count": len(points),
                "lateral_fwhm_scaffold_units": lateral,
                "axial_fwhm_scaffold_units": axial,
                "median_relative_pressure": float(np.median(pressure)),
                "p95_relative_pressure": float(np.quantile(pressure, 0.95)),
                "fraction_above_0_1_pmax": float(np.mean(pressure >= 0.1)),
                "fraction_above_0_5_pmax": float(np.mean(pressure >= 0.5)),
            })
    write_csv(RESULTS / "deep_dn_acoustic_proxy_summary.csv", rows)
    np.savez_compressed(
        RESULTS / "deep_dn_acoustic_proxy_field.npz",
        focus_center=center,
        **{f"positions__{name}": value for name, value in positions.items()},
        **{
            f"pressure__{case}__{name}": values
            for case, populations in pressure_by_case.items()
            for name, values in populations.items()
        },
    )
    return positions, pressure_by_case


def lookup_reproduction() -> list[dict]:
    source = ROOT / "assets/calibration/pc_sonic_biophysical_lookup_v2.csv"
    rows = list(csv.DictReader(source.open(encoding="utf-8", newline="")))
    audited = []
    for row in rows:
        audited.append({
            "row_id": row["row_id"],
            "pressure_kpa": float(row["pressure_kpa"]),
            "carrier_freq_hz": float(row["carrier_freq_hz"]),
            "prf_hz": float(row["prf_hz"]),
            "duty_cycle": float(row["duty_cycle"]),
            "duration_ms": float(row["duration_ms"]),
            "response_window": row["response_window"],
            "polarity": row["polarity"],
            "equivalent_current_pA": float(row["equivalent_current_pA"]),
            "evidence_class": row["evidence_class"],
            "dn_transfer_allowed": False,
        })
    write_csv(RESULTS / "pc_sonic_lookup_audit.csv", audited)
    return audited


def pulse_train(prf_hz: float, duty_cycle: float, duration_ms: float = 400.0, dt_ms: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    time_ms = np.arange(0.0, duration_ms, dt_ms)
    period_ms = 1000.0 / prf_hz
    waveform = ((time_ms % period_ms) < period_ms * duty_cycle).astype(float)
    return time_ms, waveform


def envelope_reproduction() -> list[dict]:
    protocols = {
        "healthy_tus_v1": (700.0, 0.3),
        "sca_tus_overlay_v1": (1000.0, 0.9),
    }
    rows = []
    for name, (prf, duty) in protocols.items():
        time_ms, waveform = pulse_train(prf, duty)
        dt_s = (time_ms[1] - time_ms[0]) / 1000.0
        frequency = np.fft.rfftfreq(len(waveform), dt_s)
        amplitude = np.abs(np.fft.rfft(waveform - waveform.mean())) / len(waveform)
        for rank, index in enumerate(np.argsort(amplitude[1:])[-8:][::-1] + 1, start=1):
            rows.append({
                "protocol": name,
                "prf_hz": prf,
                "duty_cycle": duty,
                "spectral_peak_rank": rank,
                "frequency_hz": float(frequency[index]),
                "normalized_amplitude": float(amplitude[index]),
                "interpretation": "Envelope spectral content only; not evidence of auditory activation.",
            })
    write_csv(RESULTS / "tus_envelope_spectrum.csv", rows)
    return rows


def static_reproduction_status() -> dict:
    statuses = {
        "PySONIC": {
            "status": "blocked_after_static_audit",
            "reason": "Official source retrieved; full import requires missing dependencies and Git-LFS lookup assets. Dependency downloads timed out.",
            "fallback": "Audited the project-bundled offline PC SONIC lookup without transferring values to DN.",
        },
        "k-wave-python": {
            "status": "blocked_after_import_attempt",
            "reason": "Import initiated automatic platform-binary download; network transfer did not complete.",
            "fallback": "Executed analytic scaffold-space pressure coverage as an explicitly labeled proxy.",
        },
        "BabelBrain": {
            "status": "static_reproduction",
            "reason": "Repository cloned; a full run requires MRI/CT/ZTE inputs and a configured GPU backend.",
            "fallback": "Interface and metadata requirements incorporated into the pressure-map specification.",
        },
        "auditory_control": {
            "status": "analytical_reproduction",
            "reason": "No auditory circuit is present in the project.",
            "fallback": "Computed exact pulse-envelope spectra and required sham/off-focus controls from primary literature.",
        },
    }
    (RESULTS / "reproduction_status.json").write_text(json.dumps(statuses, indent=2) + "\n", encoding="utf-8")
    return statuses


def make_figure(positions: dict[str, np.ndarray], fields: dict, lookup_rows: list[dict], spectrum_rows: list[dict]) -> None:
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 7,
        "axes.linewidth": 0.7,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
    })
    fig = plt.figure(figsize=(7.2, 6.2), constrained_layout=True)
    grid = fig.add_gridspec(2, 2, height_ratios=[1.1, 1.0])
    axes = [fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[1, 1])]
    for axis, case, title in zip(axes[:2], fields, ("Current broad analytic field", "DN-centred geometry screen")):
        for population in (*DN_TYPES, "purkinje_cell"):
            points = positions[population]
            pressure = fields[case][population]
            sizes = 7.0 + 18.0 * pressure
            axis.scatter(points[:, 0], points[:, 2], s=sizes, c=COLORS[population], alpha=np.clip(0.15 + 0.75 * pressure, 0, 1), linewidths=0, label=population)
        axis.set_title(title)
        axis.set_xlabel("x (scaffold units)")
        axis.set_ylabel("z (scaffold units)")
    handles, labels = axes[0].get_legend_handles_labels()
    axes[1].legend(handles, [label.replace("dn_", "DN ").replace("purkinje_cell", "PC") for label in labels], frameon=False, fontsize=5.8, loc="upper right")

    response_order = {"facilitatory": 2, "entrainment": 1, "suppressive_validated": -2, "low_duty_suppressive_proxy": -1}
    marker = {100.0: "o", 200.0: "s"}
    for pressure in sorted({row["pressure_kpa"] for row in lookup_rows}):
        subset = [row for row in lookup_rows if row["pressure_kpa"] == pressure]
        axes[2].scatter(
            [row["prf_hz"] for row in subset],
            [row["duty_cycle"] for row in subset],
            c=[response_order.get(row["response_window"], 0) for row in subset],
            cmap="coolwarm", vmin=-2, vmax=2, marker=marker[pressure], s=42, edgecolor="black", linewidth=0.4,
            label=f"{pressure:.0f} kPa PC lookup",
        )
    axes[2].set_xscale("log")
    axes[2].set_xlabel("PRF (Hz)")
    axes[2].set_ylabel("Duty cycle")
    axes[2].set_title("Existing bidirectional lookup is PC-only")
    axes[2].legend(frameon=False, fontsize=6)

    for protocol in sorted({row["protocol"] for row in spectrum_rows}):
        subset = sorted((row for row in spectrum_rows if row["protocol"] == protocol), key=lambda row: row["frequency_hz"])
        axes[3].stem(
            [row["frequency_hz"] for row in subset],
            [row["normalized_amplitude"] for row in subset],
            linefmt="-", markerfmt="o", basefmt=" ", label=protocol,
        )
    axes[3].set_xlabel("Envelope frequency (Hz)")
    axes[3].set_ylabel("Normalized amplitude")
    axes[3].set_title("Pulse envelopes contain strong PRF harmonics")
    axes[3].legend(frameon=False, fontsize=6)
    for label, axis in zip("abcd", axes):
        axis.text(-0.14, 1.05, label, transform=axis.transAxes, fontweight="bold", fontsize=9, va="top")
    FIGURES.mkdir(parents=True, exist_ok=True)
    for extension, kwargs in (("png", {"dpi": 300}), ("svg", {}), ("pdf", {}), ("tiff", {"dpi": 600})):
        fig.savefig(FIGURES / f"dn_target_bidirectional_tus_evidence.{extension}", bbox_inches="tight", **kwargs)
    plt.close(fig)


def main() -> None:
    for path in (RESULTS, FIGURES, LOGS):
        path.mkdir(parents=True, exist_ok=True)
    positions, fields = acoustic_reproduction()
    lookup_rows = lookup_reproduction()
    spectrum_rows = envelope_reproduction()
    statuses = static_reproduction_status()
    make_figure(positions, fields, lookup_rows, spectrum_rows)
    metadata = {
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": np.__version__,
        "h5py": h5py.__version__,
        "matplotlib": mpl.__version__,
        "randomness_used": False,
        "source_scaffold": "assets/scaffolds/dentate_nucleus_normal_v2.hdf5",
        "source_lookup": "assets/calibration/pc_sonic_biophysical_lookup_v2.csv",
        "reproduction_count": len(statuses),
    }
    (PACKAGE / "reproduction" / "reproduction_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
