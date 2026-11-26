from __future__ import annotations

import argparse
import json
from pathlib import Path

from dn_sca_tus.validation.dn_tus import evaluate_dn_tus_candidate_readiness


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = evaluate_dn_tus_candidate_readiness()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["candidate_creation_allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
