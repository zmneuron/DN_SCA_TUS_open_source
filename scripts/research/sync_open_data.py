#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

from dn_sca_tus.research_data import OpenDataSyncError, sync_open_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Synchronize an audited open-data manifest")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    parser.add_argument("--max-bytes", type=int, default=5 * 1024 * 1024 * 1024)
    arguments = parser.parse_args()
    try:
        report = sync_open_data(
            arguments.manifest,
            arguments.output_dir,
            allow_network=arguments.allow_network,
            timeout_seconds=arguments.timeout_seconds,
            max_bytes=arguments.max_bytes,
        )
    except OpenDataSyncError as exc:
        parser.error(str(exc))
    print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
