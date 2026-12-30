"""Cross-check the implementation tree against the attached v1.0 plan."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dn_sca_tus.cells import POPULATION_COUNTS


def exists(rel: str) -> bool:
    return (ROOT / rel).is_file()


def main() -> int:
    plan = ROOT / "docs" / "DN_SCA_TUS_隔离重构与参数证据化模型方案_v1.0.md"
    checks = {
        "governing_plan_copied": exists("docs/DN_SCA_TUS_隔离重构与参数证据化模型方案_v1.0.md"),
        "six_population_scaffold": sum(POPULATION_COUNTS.values()) == 946 and len(POPULATION_COUNTS) == 6,
        "evidence_parameter_table": exists("evidence/parameters.csv"),
        "cell_identity_table": exists("evidence/cell_identity.csv"),
        "projection_table": exists("evidence/projections.csv"),
        "migration_manifest": exists("evidence/migration_manifest.csv"),
        "healthy_freeze_manifest": exists("evidence/freeze_manifest.json"),
        "data_boundary_manifest": exists("evidence/data_manifest.yaml"),
        "alpha_only_sca_config": "pc_inhibition_retention_alpha" in (yaml.safe_load((ROOT / "configs/sca.yaml").read_text()) or {}),
        "mechanistic_tus_interface": exists("src/dn_sca_tus/tus/gating.py") and exists("src/dn_sca_tus/acoustics/field.py"),
        "four_condition_protocol": exists("configs/experiments.yaml"),
        "acceptance_protocol": exists("validation/acceptance.yaml") and exists("validation/run_acceptance.py"),
        "no_unrequested_brain_regions": not any(list((ROOT / "src").rglob(name)) for name in ("thalamus", "motor_cortex", "spinal_cord")),
        "literature_register": exists("evidence/literature.csv"),
        "limitations_documented": exists("docs/assumptions_and_limits.md"),
    }
    with (ROOT / "evidence/parameters.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required_fields = {"parameter_id", "population", "mechanism", "symbol", "value_or_range", "unit", "evidence_grade", "source_doi_or_accession", "status", "validity_scope", "version"}
    checks["parameter_schema_fields"] = bool(rows) and required_fields.issubset(rows[0])
    manifest = yaml.safe_load((ROOT / "evidence/data_manifest.yaml").read_text())
    boundary = {"real_samples": manifest.get("real_samples"), "animal_count": manifest.get("animal_count"), "biological_validation": manifest.get("biological_validation")}
    report = {
        "plan_sha256": hashlib.sha256(plan.read_bytes()).hexdigest(),
        "checks": checks,
        "all_structural_checks_pass": all(checks.values()),
        "boundary": boundary,
        "uncompleted_biological_items": ["P1 target-cell calibration", "P5 independent DN-TUS coupling", "P6 held-out animal validation"],
        "decision": "complete_structural_and_engineering_scope_biology_blocked" if all(checks.values()) and boundary == {"real_samples": 0, "animal_count": 0, "biological_validation": False} else "review_required",
    }
    out = ROOT / "results/plan_completeness_audit.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["decision"].startswith("complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
