from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    checks = []
    checks.append({"check": "project_license", "passed": (ROOT / "LICENSE").is_file()})
    third_party = yaml.safe_load((ROOT / "THIRD_PARTY.yml").read_text(encoding="utf-8"))
    blocking = [name for name, row in third_party["components"].items() if str(row.get("status", "")).startswith("blocked")]
    checks.append({"check": "third_party_clearance", "passed": not blocking, "blocking": blocking})
    closure = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_dependency_closure.py")], cwd=ROOT)
    checks.append({"check": "dependency_closure", "passed": closure.returncode == 0})
    result = {"public_release_allowed": all(row["passed"] for row in checks), "checks": checks}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["public_release_allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

