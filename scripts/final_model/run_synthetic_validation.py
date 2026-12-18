#!/usr/bin/env python3
"""Run the evidence-labelled synthetic validation for the final model.

This command is intentionally offline.  Its output validates numerical and
mouse-level data contracts only.  It cannot create animal-confirmatory
evidence.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dn_sca_tus.final_model import run_synthetic_validation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run_synthetic_validation(seed=args.seed)
    payload = {
        "evidence_label": result.evidence_label,
        "n_mice": result.n_mice,
        "n_estimable": result.n_estimable,
        "metrics": dict(result.metrics),
        "notes": list(result.notes),
        "animal_confirmatory": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
