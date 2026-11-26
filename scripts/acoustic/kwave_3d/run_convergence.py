from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import yaml


def main() -> int:
    parser = argparse.ArgumentParser(description="Run three-level Ratlas-LH 3D research convergence fixtures")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "src"))
    from dn_sca_tus.acoustics3d import (
        audit_convergence,
        generate_deterministic_fixture,
        load_ratlas_lh_downsampled,
    )

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    anatomy_config = config["anatomy"]
    simulation_config = config["simulation"]
    fields = []
    args.output_dir.mkdir(parents=True, exist_ok=True)
    runner = Path(__file__).with_name("run_ratlas_lh_3d.py")
    for factor in anatomy_config["downsample_factors"]:
        output = args.output_dir / f"ratlas_lh_3d_factor{factor}_fixture.h5"
        subprocess.run(
            [sys.executable, str(runner), "--config", str(args.config), "--backend", "fixture", "--downsample", str(factor), "--output", str(output)],
            check=True,
        )
        anatomy = load_ratlas_lh_downsampled(
            root / anatomy_config["head_path"],
            root / anatomy_config["brain_path"],
            int(factor),
            tuple(anatomy_config["dn_proxy_center_mm"]),
            tuple(anatomy_config["dn_proxy_radii_mm"]),
            float(anatomy_config["pc_proxy_shell_thickness_mm"]),
            atlas_path=root / anatomy_config["atlas_path"],
            pc_region_label_ids=tuple(anatomy_config["pc_region_label_ids"]),
        )
        fields.append(
            generate_deterministic_fixture(
                anatomy,
                carrier_freq_hz=float(simulation_config["carrier_freq_hz"]),
                source_pressure_kpa=float(simulation_config["source_pressure_kpa"]),
                duty_cycle=float(simulation_config["duty_cycle"]),
                lateral_fwhm_mm=float(simulation_config["fixture_lateral_fwhm_mm"]),
                axial_fwhm_mm=float(simulation_config["fixture_axial_fwhm_mm"]),
            )
        )
    result = audit_convergence(fields)
    report = {
        "schema_version": 1,
        "status": "research_fixture_convergence",
        "eligible_for_formal_use": False,
        "passed": result.passed,
        "comparisons": list(result.comparisons),
        "failures": list(result.failures),
    }
    report_path = args.output_dir / "ratlas_lh_3d_convergence_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
