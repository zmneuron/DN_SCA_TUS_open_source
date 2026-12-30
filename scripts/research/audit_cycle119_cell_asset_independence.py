"""Audit the three DN mechanism assets without promoting their evidence level."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from dn_sca_tus.mechanisms.schema import (
    CELL_TYPES,
    MECHANISM_NAMES,
    load_mechanism_parameter_asset,
    validate_independent_cell_assets,
)


ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "assets/calibration/dn_tus/mechanistic_v3"
ASSETS = tuple(ASSET_DIR / f"{name}_channels.json" for name in (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
))


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assets = tuple(load_mechanism_parameter_asset(path) for path in ASSETS)
    indexed = validate_independent_cell_assets(assets)
    checks = {
        "exactly_three_cell_types": set(indexed) == set(CELL_TYPES),
        "asset_ids_unique": len({asset.asset_id for asset in assets}) == 3,
        "parameter_families_unique": len({asset.parameter_family_id for asset in assets}) == 3,
        "mechanism_names_complete": all(set(asset.mechanisms) == set(MECHANISM_NAMES) for asset in assets),
        "all_hypothesis_only": all(asset.evidence_level == "hypothesis_only" for asset in assets),
        "all_blocked": all(asset.status == "blocked_hypothesis_only" for asset in assets),
        "no_formal_ready_asset": not any(asset.formal_ready for asset in assets),
    }
    report = {
        "schema": "cycle119-cell-asset-independence-audit/1",
        "passed": all(checks.values()),
        "checks": checks,
        "assets": {
            asset.cell_type: {
                "asset_id": asset.asset_id,
                "parameter_family_id": asset.parameter_family_id,
                "evidence_level": asset.evidence_level,
                "status": asset.status,
                "source_ids": list(asset.source_ids),
            }
            for asset in assets
        },
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in ASSETS},
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
        "claim_boundary": (
            "Asset identity and evidence-status audit only. Hypothesis-only assets are not LCN response "
            "measurements and cannot parameterize SCA or therapeutic TUS."
        ),
    }
    if not report["passed"]:
        raise SystemExit(json.dumps(report, ensure_ascii=False, indent=2))
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "receipt.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
