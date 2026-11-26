from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from dn_sca_tus.acoustics.io import sha256_file, write_acoustic_field_hdf5
from dn_sca_tus.acoustics.phantom import build_parameterized_phantom_field


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate an engineering-only analytic DN acoustic phantom.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    field = build_parameterized_phantom_field(**config["phantom"])
    write_acoustic_field_hdf5(field, args.output)
    manifest = {
        "schema_version": 1,
        "status": "blocked_analytic_proxy",
        "eligible_for_dn_tus_candidate": False,
        "reason": "Parameterized Gaussian phantom; no CT/MRI skull propagation and no k-Wave solve.",
        "field_path": str(args.output),
        "field_sha256": sha256_file(args.output),
        "config_path": str(args.config),
        "config_sha256": sha256_file(args.config),
    }
    args.output.with_suffix(args.output.suffix + ".manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
