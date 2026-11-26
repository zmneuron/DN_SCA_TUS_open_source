#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ALLOWED_CONDITIONS = {"baseline", "sham", "LCN", "AUD"}
ALLOWED_SPLITS = {"discovery", "validation", "independent_repeat"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_manifest(payload: dict[str, Any], base_dir: Path) -> list[str]:
    errors = []
    if payload.get("formal_direct_dn_evidence") is not False:
        errors.append("formal_direct_dn_evidence must be false")
    assertions = payload.get("required_assertions", {})
    for key in (
        "animal_ids_are_stable",
        "session_order_is_available",
        "stimulation_triggers_are_available",
        "excluded_trials_are_identified",
        "no_DN_cell_identity_is_claimed",
        "no_absolute_DN_parameter_transfer",
    ):
        if assertions.get(key) is not True:
            errors.append(f"required assertion missing or false: {key}")
    animal_splits: dict[str, set[str]] = {}
    for index, row in enumerate(payload.get("files", [])):
        prefix = f"files[{index}]"
        path_value = row.get("path")
        if not path_value or path_value == "AUTHOR_TO_COMPLETE":
            errors.append(f"{prefix}.path missing")
            continue
        path = (base_dir / path_value).resolve()
        if not path.is_file():
            errors.append(f"{prefix}.path not found")
            continue
        expected = row.get("sha256")
        if not expected or sha256(path) != expected:
            errors.append(f"{prefix}.sha256 mismatch")
        condition = row.get("condition")
        if condition not in ALLOWED_CONDITIONS:
            errors.append(f"{prefix}.condition invalid")
        animal_id = row.get("animal_id")
        split = row.get("split")
        if not animal_id or animal_id == "AUTHOR_TO_COMPLETE":
            errors.append(f"{prefix}.animal_id missing")
        if split not in ALLOWED_SPLITS:
            errors.append(f"{prefix}.split invalid")
        elif animal_id:
            animal_splits.setdefault(str(animal_id), set()).add(split)
    for animal_id, splits in animal_splits.items():
        if len(splits) > 1:
            errors.append(f"animal split leakage: {animal_id}")
    if not payload.get("files"):
        errors.append("files must not be empty")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.manifest.read_text(encoding="utf-8"))
    errors = validate_manifest(payload, args.manifest.parent)
    print(json.dumps({"passed": not errors, "errors": errors}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
