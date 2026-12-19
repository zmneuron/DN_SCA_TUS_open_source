#!/usr/bin/env python3
"""Run route-separated TUS engineering controls and save a JSON receipt."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dn_sca_tus.full_network import build_default_manifest, run_route_controls


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-ms", type=float, default=20.0)
    parser.add_argument("--seed", type=int, default=20261219)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = run_route_controls(
        build_default_manifest(),
        seed=args.seed,
        duration_ms=args.duration_ms,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
