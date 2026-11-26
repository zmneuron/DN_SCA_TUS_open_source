#!/usr/bin/env python3
"""Adapt the demo pressure volume to the DN33 acoustic-dose contract.

This branch uses the local `tus_field_demo/pressure_volume.npy` only as a
synthetic interface test. It computes DN and PC/off-target dose summaries, but
the calibrated acoustic gate remains failed because there is no skull-aware
propagation, heating model, cavitation metric, or real anatomical mask.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np


MODULE_NAME = "34_dn_direct_tus_demo_acoustic_adapter"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 340001

PRESSURE_VOLUME = PROJECT_ROOT / "tus_field_demo" / "pressure_volume.npy"
PRESSURE_META = PROJECT_ROOT / "tus_field_demo" / "pressure_meta.json"
DN33_RUN = PROJECT_ROOT / "paper_results" / "33_dn_direct_tus_acoustic_mechanotransduction_contract" / "run.py"


@dataclass(frozen=True)
class AcousticDoseSummary:
    population: str
    mask_type: str
    voxel_count: int
    mean_pressure_kpa: float
    max_pressure_kpa: float
    p95_pressure_kpa: float
    focus_overlap_fraction: float
    source_boundary: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.8g}"
    return value


def write_csv(path: Path, rows: Iterable[dict[str, Any]]) -> str:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return str(path)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def load_dn33_module():
    spec = importlib.util.spec_from_file_location("dn33_contract_for_dn34", DN33_RUN)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import DN33 from {DN33_RUN}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def load_pressure_volume() -> tuple[np.ndarray, dict[str, Any]]:
    volume = np.load(PRESSURE_VOLUME)
    meta = json.loads(PRESSURE_META.read_text(encoding="utf-8"))
    return volume.astype(float), meta


def _ellipsoid_mask(shape: tuple[int, int, int], center: tuple[int, int, int], radii: tuple[float, float, float]) -> np.ndarray:
    yy, xx, zz = np.indices(shape)
    cy, cx, cz = center
    ry, rx, rz = radii
    return ((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2 + ((zz - cz) / rz) ** 2 <= 1.0


def build_synthetic_masks(shape: tuple[int, int, int]) -> dict[str, np.ndarray]:
    center = tuple(dim // 2 for dim in shape)
    dn = _ellipsoid_mask(shape, center, (8.0, 6.0, 6.0))
    dn_e = _ellipsoid_mask(shape, center, (7.0, 5.0, 5.0))
    dn_i_local = _ellipsoid_mask(shape, (center[0], center[1] + 2, center[2]), (6.0, 4.0, 4.0))
    dn_i_no = _ellipsoid_mask(shape, (center[0] + 3, center[1] - 2, center[2]), (5.0, 4.0, 4.0))
    pc = _ellipsoid_mask(shape, (center[0] - 24, center[1], center[2]), (7.0, 20.0, 20.0))
    return {
        "DN": dn,
        "DN_E": dn_e,
        "DN_I_local": dn_i_local,
        "DN_I_NO": dn_i_no,
        "PC_offtarget": pc,
    }


def summarize_mask(volume: np.ndarray, mask: np.ndarray, population: str, max_pressure: float) -> AcousticDoseSummary:
    values = volume[mask]
    if values.size == 0:
        mean = mx = p95 = overlap = 0.0
    else:
        mean = float(np.mean(values))
        mx = float(np.max(values))
        p95 = float(np.percentile(values, 95))
        overlap = float(np.mean(values >= 0.5 * max_pressure))
    return AcousticDoseSummary(
        population=population,
        mask_type="synthetic_ellipsoid_demo",
        voxel_count=int(values.size),
        mean_pressure_kpa=mean,
        max_pressure_kpa=mx,
        p95_pressure_kpa=p95,
        focus_overlap_fraction=overlap,
        source_boundary="synthetic demo pressure map; not skull-aware propagation and not anatomical DN mask",
    )


def build_demo_metadata(meta: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    return {
        "dataset_id": "tus_field_demo_pressure_volume",
        "source_type": "synthetic_demo",
        "pressure_map_path": str(PRESSURE_VOLUME),
        "pressure_unit": meta.get("unit", "kPa"),
        "voxel_spacing_mm": [float(meta.get("step_um", 200.0)) / 1000.0] * 3,
        "carrier_frequency_hz": 500000.0,
        "prf_hz": 700.0,
        "duty_cycle": 0.30,
        "sonication_duration_ms": 500.0,
        "dn_mask_path": str(output_dir / "synthetic_dn_mask.npy"),
        "pc_offtarget_mask_path": str(output_dir / "synthetic_pc_offtarget_mask.npy"),
        "skull_model_source": "synthetic_demo",
    }


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    volume, meta = load_pressure_volume()
    masks = build_synthetic_masks(tuple(volume.shape))
    np.save(output_dir / "synthetic_dn_mask.npy", masks["DN"])
    np.save(output_dir / "synthetic_pc_offtarget_mask.npy", masks["PC_offtarget"])
    summaries = [summarize_mask(volume, mask, name, float(np.max(volume))) for name, mask in masks.items()]
    dn_summary = next(row for row in summaries if row.population == "DN")
    pc_summary = next(row for row in summaries if row.population == "PC_offtarget")
    off_target_ratio = pc_summary.mean_pressure_kpa / max(1e-9, dn_summary.mean_pressure_kpa)

    dn33 = load_dn33_module()
    metadata = build_demo_metadata(meta, output_dir)
    acoustic_audit = dn33.audit_acoustic_dataset(metadata)
    summary = {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "demo acoustic adapter only; calibrated acoustic gate remains failed",
        "pressure_shape_yxz": list(volume.shape),
        "pressure_unit": meta.get("unit", "kPa"),
        "pressure_max_kpa": float(np.max(volume)),
        "dn_mean_pressure_kpa": dn_summary.mean_pressure_kpa,
        "dn_p95_pressure_kpa": dn_summary.p95_pressure_kpa,
        "dn_focus_overlap_fraction": dn_summary.focus_overlap_fraction,
        "pc_offtarget_mean_pressure_kpa": pc_summary.mean_pressure_kpa,
        "pc_offtarget_ratio": off_target_ratio,
        "dn33_acoustic_gate_pass": bool(acoustic_audit.acoustic_gate_pass),
        "dn33_rejection_reasons": acoustic_audit.rejection_reasons,
        "why_not_calibrated": [
            "synthetic demo source, not skull-aware propagation",
            "synthetic ellipsoid masks, not anatomical DN/PC masks",
            "temperature_rise_c missing",
            "mechanical_index missing",
        ],
    }

    outputs = {
        "demo_acoustic_dose_summary": write_csv(output_dir / "dn34_demo_acoustic_dose_summary.csv", [asdict(row) for row in summaries]),
        "demo_acoustic_metadata": str(output_dir / "dn34_demo_acoustic_metadata.json"),
        "dn33_acoustic_audit": write_csv(output_dir / "dn34_dn33_acoustic_audit.csv", [asdict(acoustic_audit)]),
        "demo_acoustic_adapter_summary": str(output_dir / "dn34_demo_acoustic_adapter_summary.json"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["demo_acoustic_metadata"]), metadata)
    write_json(Path(outputs["demo_acoustic_adapter_summary"]), summary)
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_pressure_volume": str(PRESSURE_VOLUME),
            "source_pressure_meta": str(PRESSURE_META),
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed))
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
