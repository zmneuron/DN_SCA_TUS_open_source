from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / (
    "research/full_network_rebuild_20261219/cycle_105/"
    "current_goal_completion_audit_01/requirement_matrix.json"
)


def test_current_goal_matrix_covers_all_ten_priorities_and_boundaries():
    payload = json.loads(MATRIX.read_text(encoding="utf-8"))
    assert payload["item_count"] == 10
    assert len({item["id"] for item in payload["items"]}) == 10
    assert payload["global_boundary"] == {
        "disease_profile": "SCA_unspecified",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "scientific_completion": False,
    }
    assert payload["items"][4]["status"] == "blocked_stop"


def test_current_goal_matrix_evidence_hashes_are_current():
    payload = json.loads(MATRIX.read_text(encoding="utf-8"))
    for item in payload["items"]:
        for relative, expected in item["evidence_hashes"].items():
            assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
