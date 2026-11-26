from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a research 3D field to the DN-TUS runtime schema")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--scaffold", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extent-fraction", type=float, default=0.5)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "src"))
    from dn_sca_tus.acoustics import load_acoustic_field, validate_acoustic_field_asset
    from dn_sca_tus.acoustics3d import export_research_field_for_runtime

    output = export_research_field_for_runtime(
        args.source,
        args.scaffold,
        args.output,
        extent_fraction=args.extent_fraction,
    )
    field = load_acoustic_field(output)
    audit = validate_acoustic_field_asset(field, args.scaffold)
    payload = {
        "output": str(output.resolve()),
        "sha256": field.source_sha256,
        "evidence_level": field.evidence_level,
        "audit": audit,
    }
    report = output.with_suffix(".runtime_report.json")
    report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
