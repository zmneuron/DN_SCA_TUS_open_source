from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify the bundled NESTML module")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "assets" / "nest_module",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    model_dir = root / "legacy_runtime" / "cerebellar_models" / "nest_models"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    import nest
    from pynestml.frontend.pynestml_frontend import generate_target

    if str(getattr(nest, "__version__", "")) != "3.9.0":
        raise RuntimeError(f"NEST 3.9.0 required, observed {getattr(nest, '__version__', 'unknown')}")
    with tempfile.TemporaryDirectory(prefix="dnsca-nestml-") as temporary:
        build_dir = Path(temporary) / "build"
        generate_target(
            input_path=str(model_dir),
            target_platform="NEST",
            target_path=str(build_dir),
            module_name="cerebmodule",
            codegen_opts={"nest_version": "3.9"},
        )
        candidates = sorted(build_dir.rglob("cerebmodule.so"))
        if not candidates:
            raise FileNotFoundError("NESTML build did not produce cerebmodule.so")
        target = args.output_dir / "cerebmodule.so"
        shutil.copy2(candidates[0], target)
    nest.Install(str(target))
    defaults = nest.GetDefaults("eglif_cond_alpha_multisyn_ca")
    required = {"E_K", "g_AHP", "Kd_Ca", "g_Ca_T", "tau_h_T"}
    missing = sorted(required - set(defaults))
    if missing:
        raise RuntimeError(f"Compiled NEST model misses required parameters: {missing}")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    build_info = {
        "module": str(target),
        "sha256": digest,
        "nest_version": str(nest.__version__),
        "nestml_version": "8.2.0",
        "verified_parameters": sorted(required),
    }
    (args.output_dir / "BUILD_INFO.json").write_text(
        json.dumps(build_info, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(build_info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
