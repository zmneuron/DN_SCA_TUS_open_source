from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import traceback
from pathlib import Path


def _write(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--resolved-config", type=Path, required=True)
    args = parser.parse_args()
    try:
        from dn_sca_tus.runtime_compat import apply_runtime_compatibility

        apply_runtime_compatibility()
        import run_batch_tus

        overrides = json.loads(args.config.read_text(encoding="utf-8"))
        resolved = copy.deepcopy(run_batch_tus.TUS_CONFIG)
        resolved.update(overrides)
        run_batch_tus.TUS_CONFIG.clear()
        run_batch_tus.TUS_CONFIG.update(resolved)
        _write(args.resolved_config, resolved)
        results = run_batch_tus.run_tus_simulation()
        _write(args.result, {"ok": True, "results": results})
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)
    except BaseException as exc:
        _write(
            args.result,
            {"ok": False, "error": str(exc), "traceback": traceback.format_exc()},
        )
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == "__main__":
    main()
