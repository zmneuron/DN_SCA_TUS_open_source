from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / (
    "research/full_network_rebuild_20261219/cycle_103/"
    "competition_matrix_completion_01/normalized_competition_matrix.json"
)


def test_normalized_competition_matrix_contains_all_six_candidates_and_boundaries():
    payload = json.loads(MATRIX.read_text(encoding="utf-8"))
    expected = [
        "neutral",
        "pc_loss_only",
        "pc_loss_local_compensation",
        "pc_loss_intrinsic_compensation",
        "low_rate_competitor",
        "io_intrinsic_competitor",
    ]
    assert payload["candidate_count"] == 6
    assert [row["candidate"] for row in payload["candidates"]] == expected
    assert payload["global_boundary"] == {
        "disease_profile": "SCA_unspecified",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    for row in payload["candidates"]:
        assert row["strongest_competing_explanation"]
        assert row["discriminating_observation"]
        assert row["falsification_condition"]
        assert row["parameter_status"]


def test_normalized_competition_matrix_source_hashes_are_current():
    payload = json.loads(MATRIX.read_text(encoding="utf-8"))
    for relative, expected in payload["source_hashes"].items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
