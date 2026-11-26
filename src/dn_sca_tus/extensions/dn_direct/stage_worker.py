from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path

from ...paths import legacy_root
from ...runtime_compat import apply_runtime_compatibility
from .runner import _configure_stage_module, _extension_dir


def _write(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extension", choices=("dn25", "dn26"), required=True)
    parser.add_argument("--stage", choices=("smoke", "n6", "n10_candidate"), required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--n-runs", type=int, required=True)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    try:
        apply_runtime_compatibility()
        extension_dir = _extension_dir(args.extension)
        spec = importlib.util.spec_from_file_location(f"dnsca_{args.extension}_worker", extension_dir / "run.py")
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load {args.extension}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _configure_stage_module(module, args.output_dir.resolve())
        previous_cwd = Path.cwd()
        try:
            os.chdir(legacy_root())
            results = module.run_stage(
                args.stage,
                n_runs=args.n_runs,
                seed_base=args.seed,
                force=True,
            )
        finally:
            os.chdir(previous_cwd)
        _write(args.result, {"ok": True, "results": results})
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)
    except BaseException as exc:
        _write(args.result, {"ok": False, "error": str(exc), "traceback": traceback.format_exc()})
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == "__main__":
    main()
