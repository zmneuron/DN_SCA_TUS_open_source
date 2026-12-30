"""Independent source/command/stdout recheck for cycle-117 data pipeline tests."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    folder = args.folder if args.folder.is_absolute() else ROOT / args.folder
    source = json.loads((folder / "source_hashes.json").read_text(encoding="utf-8"))
    command = json.loads((folder / "command_receipt.json").read_text(encoding="utf-8"))
    stdout_path = folder / "pytest.stdout.txt"
    stdout = stdout_path.read_text(encoding="utf-8")
    source_checks = {path: digest(ROOT / path) == expected for path, expected in source["files"].items()}
    checks = {
        "all_source_hashes_current": all(source_checks.values()),
        "stdout_hash_current": digest(stdout_path) == source["pytest_stdout_sha256"],
        "command_exit_code_zero": command.get("exit_code") == 0,
        "command_matches_stdout": (
            command.get("focused_regression") == source["focused_regression"]
            and command.get("stdout_sha256") == digest(stdout_path)
        ),
        "expected_pipeline_regression": "505 passed" in stdout and "failed" not in stdout.lower(),
    }
    result = {
        "schema": "cycle117-data-pipeline-independent-recheck/1",
        "source_checks": source_checks,
        "checks": checks,
        "passed": all(checks.values()),
        "evidence_level": "engineering",
        "claim_boundary": (
            "Independent data-pipeline provenance recheck only. It does not validate real animal data, "
            "SCA mechanism, TUS efficacy or behavior."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    if not result["passed"]:
        raise RuntimeError(f"cycle-117 data pipeline recheck failed: {checks}")
    target = folder / "independent_recheck.json"
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
