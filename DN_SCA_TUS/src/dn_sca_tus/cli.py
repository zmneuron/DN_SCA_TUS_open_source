from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiments.runner import run_four_conditions
from .validation import audit_evidence


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dn-sca-tus")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the matched four-condition reference experiment")
    run.add_argument("--config", required=True, type=Path)
    run.add_argument("--output", required=True, type=Path)
    audit = sub.add_parser("audit", help="audit evidence and biological-validation boundaries")
    audit.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if args.command == "run":
        payload = run_four_conditions(args.config, args.output)
        print(json.dumps({"output": str(args.output.resolve()), "biological_validation": payload["biological_validation"], "evidence_status": payload["evidence_status"]}, indent=2))
        return 0
    payload = audit_evidence(args.root)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["status"].startswith("pass") else 1
