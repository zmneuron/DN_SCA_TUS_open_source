from __future__ import annotations

import csv
import json
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]


def rows(name: str) -> list[dict]:
    with (PACKAGE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    literature = rows("literature_inventory.csv")
    repositories = rows("opensource_tus_model_inventory.csv")
    mechanisms = rows("bidirectional_mechanism_matrix.csv")
    deep = [row for row in literature if "deep_DN_target" in row["topic"]]
    confounds = [row for row in literature if "acoustic_or_confound_control" in row["topic"]]
    primary = [row for row in literature if row["study_type"] == "primary_experiment"]
    required_files = [
        "README.md",
        "deep_dn_target_evidence.md",
        "acoustic_field_interface_spec.md",
        "dn_cell_response_surface_spec.md",
        "dn_tus_candidate_model_plan.md",
        "evidence_gap_matrix.csv",
        "references.bib",
        "reproduction/results/deep_dn_acoustic_proxy_summary.csv",
        "reproduction/results/pc_sonic_lookup_audit.csv",
        "reproduction/results/tus_envelope_spectrum.csv",
        "reproduction/results/reproduction_status.json",
        "reproduction/figures/dn_target_bidirectional_tus_evidence.svg",
        "reproduction/figures/dn_target_bidirectional_tus_evidence.pdf",
        "reproduction/figures/dn_target_bidirectional_tus_evidence.png",
    ]
    checks = {
        "literature_at_least_40": len(literature) >= 40,
        "primary_at_least_25": len(primary) >= 25,
        "deep_target_at_least_8": len(deep) >= 8,
        "confound_at_least_5": len(confounds) >= 5,
        "repositories_at_least_10": len(repositories) >= 10,
        "mechanisms_documented": len(mechanisms) >= 7,
        "all_required_files_present": all((PACKAGE / name).is_file() for name in required_files),
        "pc_lookup_transfer_prohibited": all(
            row["dn_transfer_allowed"] == "False"
            for row in rows("reproduction/results/pc_sonic_lookup_audit.csv")
        ),
    }
    payload = {
        "passed": all(checks.values()),
        "checks": checks,
        "counts": {
            "literature": len(literature),
            "primary_experiments": len(primary),
            "deep_target": len(deep),
            "confound": len(confounds),
            "repositories": len(repositories),
            "mechanisms": len(mechanisms),
        },
        "model_parameter_files_modified_by_package": False,
    }
    (PACKAGE / "validation_report.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    if not payload["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
