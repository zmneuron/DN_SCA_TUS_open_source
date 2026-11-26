from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


FORBIDDEN = (
    re.compile(r"/home/wsl2/DN_NEST_SCA/DN_SCA_TUS(?:/|\\|['\"])") ,
    re.compile(r"\\\\wsl\.localhost"),
    re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z]:\\\\"),
)
TEXT_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".json", ".toml", ".txt", ".sh", ".cff"}
EXCLUDED_PARTS = {"dist", "runtime", "build", ".git", "runs", "__pycache__", ".pytest_cache"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    findings = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in EXCLUDED_PARTS or part.endswith(".egg-info") for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if any(pattern.search(line) for pattern in FORBIDDEN):
                findings.append({"path": str(path.relative_to(root)), "line": line_number, "text": line.strip()[:300]})
    print(json.dumps({"root": str(root), "finding_count": len(findings), "findings": findings}, indent=2, ensure_ascii=False))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
