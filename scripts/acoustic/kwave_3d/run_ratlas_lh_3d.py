from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import yaml


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a research-only Ratlas-LH 3D DN acoustic field")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--backend", choices=("fixture", "kwave"), default="fixture")
    parser.add_argument("--downsample", type=int)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    args = _parser().parse_args()
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "src"))
    sys.path.insert(0, str(root / "research/kwave_runtime/source/k-wave-python"))
    from dn_sca_tus.acoustics3d import (
        audit_field,
        generate_deterministic_fixture,
        load_ratlas_lh_downsampled,
        run_kwave_python_cpu,
        sha256_file,
        write_research_field_hdf5,
    )

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    anatomy_config = config["anatomy"]
    simulation_config = config["simulation"]
    downsample = args.downsample or int(anatomy_config["downsample_factors"][0])
    head_path = root / anatomy_config["head_path"]
    brain_path = root / anatomy_config["brain_path"]
    atlas_path = root / anatomy_config["atlas_path"]
    anatomy = load_ratlas_lh_downsampled(
        head_path,
        brain_path,
        downsample,
        tuple(anatomy_config["dn_proxy_center_mm"]),
        tuple(anatomy_config["dn_proxy_radii_mm"]),
        float(anatomy_config["pc_proxy_shell_thickness_mm"]),
        atlas_path=atlas_path,
        pc_region_label_ids=tuple(anatomy_config["pc_region_label_ids"]),
    )
    anatomy.metadata.update(
        {
            "head_sha256": _sha256(head_path),
            "brain_sha256": _sha256(brain_path),
            "atlas_sha256": _sha256(atlas_path),
            "config_sha256": _sha256(args.config),
            "license_status": "CC-BY-NC-SA-4.0_verified_research_only",
            "formal_mask_registration_status": "blocked_missing_registered_dn_and_purkinje_cell_layer_masks",
            "ct_intensity_status": "not_hounsfield_calibrated",
        }
    )
    common = {
        "carrier_freq_hz": float(simulation_config["carrier_freq_hz"]),
        "source_pressure_kpa": float(simulation_config["source_pressure_kpa"]),
        "duty_cycle": float(simulation_config["duty_cycle"]),
    }
    started = time.perf_counter()
    if args.backend == "fixture":
        field = generate_deterministic_fixture(
            anatomy,
            **common,
            lateral_fwhm_mm=float(simulation_config["fixture_lateral_fwhm_mm"]),
            axial_fwhm_mm=float(simulation_config["fixture_axial_fwhm_mm"]),
        )
    else:
        field = run_kwave_python_cpu(
            anatomy,
            **common,
            cycles=int(simulation_config["cycles"]),
            cfl=float(simulation_config["cfl"]),
            t_end_s=float(simulation_config["t_end_s"]),
            aperture_mm=float(simulation_config["aperture_mm"]),
            coupling_pad_mm=float(simulation_config.get("coupling_pad_mm", 10.0)),
        )
    elapsed = time.perf_counter() - started
    audit = audit_field(field, temperature_rise_c=float(simulation_config["temperature_rise_c_screening"]))
    output = args.output if args.output.is_absolute() else root / args.output
    write_research_field_hdf5(field, audit, output)
    report = {
        "schema_version": 1,
        "status": "research_only" if args.backend == "kwave" else "hypothesis_only_fixture",
        "eligible_for_formal_use": False,
        "formal_blockers": [
            "noncommercial_sharealike_license_requires_distribution_review",
            "missing_registered_dn_mask",
            "missing_purkinje_cell_layer_mask",
            "missing_hu_calibration_and_acoustic_material_mapping",
        ],
        "backend": args.backend,
        "downsample_factor": downsample,
        "elapsed_seconds": elapsed,
        "output": str(output),
        "output_sha256": sha256_file(output),
        "audit": asdict(audit),
    }
    report_path = output.with_suffix(".report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
