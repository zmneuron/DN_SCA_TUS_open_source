from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".csv", ".json", ".md", ".txt", ".yaml", ".yml"}


def replacements(text: str) -> str:
    project_name = "DN_" + "SCA_TUS"
    linux_prefix = "/home/wsl2/DN_NEST_SCA/" + project_name
    unc_prefix = "\\\\" + "wsl" + ".localhost\\Ubuntu-22.04\\home\\wsl2\\DN_NEST_SCA\\" + project_name
    escaped_unc_prefix = "\\\\\\\\" + "wsl" + ".localhost\\\\Ubuntu-22.04\\\\home\\\\wsl2\\\\DN_NEST_SCA\\\\" + project_name
    text = text.replace(escaped_unc_prefix, "source-workspace:")
    text = text.replace(unc_prefix, "source-workspace:")
    text = text.replace(linux_prefix, "source-workspace:")
    drive_pattern = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z]" + r":\\[^\r\n\"]+")
    text = drive_pattern.sub("source-workspace:historical-external-path", text)
    return text


def main() -> int:
    changed = 0
    for base in (ROOT / "assets", ROOT / "legacy_runtime" / "paper_results", ROOT / "legacy_runtime" / "PySONIC"):
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            original = path.read_text(encoding="utf-8", errors="replace")
            sanitized = replacements(original)
            if sanitized != original:
                path.write_text(sanitized, encoding="utf-8")
                changed += 1
    print(f"sanitized_files={changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
