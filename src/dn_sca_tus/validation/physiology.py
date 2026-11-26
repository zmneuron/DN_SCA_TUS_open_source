"""Evidence-backed physiology checks; spontaneous summary CSVs are insufficient."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from ..assets import sha256_file


REQUIRED_PROTOCOLS = ("intrinsic", "rebound", "pc_timing", "synapse")


def physiology_checks(metrics_dir: Path) -> list[dict]:
    manifest_path = metrics_dir / "physiology_validation_manifest.json"
    if not manifest_path.is_file():
        return [{"check": f"physiology:{name}", "passed": False, "status": "not_evaluated",
                 "reason": "No protocol-linked physiology evidence manifest"} for name in REQUIRED_PROTOCOLS]
    manifest = json.loads(manifest_path.read_text())
    checks = []
    for name in REQUIRED_PROTOCOLS:
        item = manifest.get("protocols", {}).get(name, {})
        try:
            if item.get("response_origin") != "simulated_postsynaptic_or_intrinsic_response":
                raise ValueError("Synthetic/unknown response origin is not physiology evidence")
            paths = {}
            for key in ("metrics", "reference", "protocol", "raw_response"):
                asset = item[key]
                path = (metrics_dir / asset["path"]).resolve()
                if not path.is_file() or sha256_file(path) != asset["sha256"]:
                    raise ValueError(f"Missing or mismatched {key} asset")
                paths[key] = path
            reference = json.loads(paths["reference"].read_text())
            if reference.get("validation_role") != "held_out" or not reference.get("source_ids"):
                raise ValueError("Independent, source-qualified physiological targets are required")
            with paths["metrics"].open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            targets = reference.get("targets", [])
            if not targets:
                raise ValueError("No independently specified physiological targets")
            for target in targets:
                selected = [row for row in rows if all(str(row.get(k)) == str(v) for k, v in target["match"].items())]
                if len(selected) < int(target.get("minimum_observations", 1)):
                    raise ValueError("Missing required observations")
                lower, upper = map(float, target["bounds"])
                if not math.isfinite(lower) or not math.isfinite(upper) or lower > upper:
                    raise ValueError("Invalid target bounds")
                for row in selected:
                    value = float(row[target["metric"]])
                    if row.get("status", "available") != "available" or not math.isfinite(value) or not lower <= value <= upper:
                        raise ValueError("Physiological target not met")
            checks.append({"check": f"physiology:{name}", "passed": True, "status": "passed",
                           "reference_sha256": item["reference"]["sha256"], "target_count": len(targets)})
        except (KeyError, TypeError, ValueError, OSError) as exc:
            checks.append({"check": f"physiology:{name}", "passed": False,
                           "status": "insufficient_or_failed", "reason": str(exc)})
    return checks
