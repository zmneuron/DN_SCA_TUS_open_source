"""Independent receipt and source-hash recheck for the TUS path audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.research.network_artifacts import hash_file, index, save


ROOT = Path(__file__).resolve().parents[2]


def run(
    folder: Path,
    *,
    result_name: str = "independent_recheck.json",
    hash_name: str = "sha256_after_recheck.json",
) -> int:
    folder = Path(folder)
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    source_hashes = receipt["source_sha256"]
    source_checks = {
        path: hash_file(ROOT / path) == expected
        for path, expected in source_hashes.items()
    }
    checks = {
        "audit_passed": receipt["passed"] is True,
        "all_audit_checks_true": all(receipt["checks"].values()),
        "source_hashes_current": all(source_checks.values()),
        "manifest_hash_current": hash_file(ROOT / "src/dn_sca_tus/full_network/manifest_v2.json")
        == receipt["manifest_sha256"],
        "generic_no_signed_current": (
            receipt["generic_receipt"]["tus_signed_current_pa"] == {}
            and receipt["generic_receipt"]["tus_signed_current_delivery"]["neural_steps"] == 0
        ),
        "signed_no_generic_conductance": (
            receipt["signed_receipt"]["exposure_delivery"]["status"] == "synthetic_zero_drive"
            and receipt["signed_receipt"]["exposure_delivery"]["gain_nS_per_pa"] == 0.0
        ),
        "adapter_transport_boundary_without_fallback": (
            receipt["adapter"]["status"] in {
                "ready_conductance_transport", "blocked_backend_capability"
            }
            and (
                (
                    receipt["adapter"]["status"] == "ready_conductance_transport"
                    and receipt["adapter"]["packet_count"] == 3
                    and receipt["adapter"].get("source_status") == "blocked_hypothesis_only"
                    and receipt["adapter"].get("source_evidence_level") == "hypothesis_only"
                )
                or (
                    receipt["adapter"]["status"] == "blocked_backend_capability"
                    and receipt["adapter"]["packet_count"] == 0
                )
            )
            and receipt["adapter"]["legacy_signed_current_fallback"] is False
            and receipt["adapter"]["transport_is_membrane_current"] is False
        ),
        "thermal_blocked_without_drive": (
            receipt["thermal"]["status"] == "blocked"
            and receipt["thermal"]["signed_current_pa"] == {}
            and receipt["thermal"]["conductances_nS"] == {}
        ),
        "global_boundary_intact": receipt["global_boundary"] == {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    output = {
        "schema": "tus-path-isolation-independent-recheck/1",
        "source_checks": source_checks,
        "checks": checks,
        "passed": all(checks.values()),
        "claim_boundary": (
            "Independent source and receipt recheck only. It does not establish biological validation, "
            "SCA mechanism, acoustic calibration, TUS efficacy or behavior."
        ),
        "global_boundary": receipt["global_boundary"],
    }
    if not output["passed"]:
        raise RuntimeError(f"TUS path isolation recheck failed: {checks}")
    save(folder / result_name, output)
    index(folder, filename=hash_name)
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--result-name", default="independent_recheck.json")
    parser.add_argument("--hash-name", default="sha256_after_recheck.json")
    args = parser.parse_args()
    raise SystemExit(run(args.folder, result_name=args.result_name, hash_name=args.hash_name))
