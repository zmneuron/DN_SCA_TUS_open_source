from __future__ import annotations

from pathlib import Path
import csv
from typing import Any

import yaml


def audit_evidence(root: str | Path) -> dict[str, Any]:
    project = Path(root).expanduser().resolve()
    required = [project / "evidence" / name for name in ("parameters.csv", "cell_identity.csv", "projections.csv", "data_manifest.yaml", "migration_manifest.csv")]
    missing = [str(path) for path in required if not path.is_file()]
    parameter_rows = []
    if not missing:
        with (project / "evidence" / "parameters.csv").open(newline="", encoding="utf-8") as handle:
            parameter_rows = list(csv.DictReader(handle))
    manifest = yaml.safe_load((project / "evidence" / "data_manifest.yaml").read_text(encoding="utf-8")) if not missing else {}
    return {
        "project": str(project),
        "required_files_present": not missing,
        "missing_files": missing,
        "parameter_rows": len(parameter_rows),
        "missing_parameter_rows": sum(row.get("evidence_grade") == "MISSING" for row in parameter_rows),
        "real_samples": int(manifest.get("real_samples", -1)),
        "animal_count": int(manifest.get("animal_count", -1)),
        "biological_validation": bool(manifest.get("biological_validation", True)),
        "status": "pass_engineering_blocked_biology" if not missing and manifest.get("biological_validation") is False else "fail",
    }
