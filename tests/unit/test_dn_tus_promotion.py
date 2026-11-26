from __future__ import annotations

import json
from pathlib import Path

import pytest

from dn_sca_tus.promotion import DN_TUS_PROMOTION_GATES, PromotionError, promote_dn_tus


def _write_report(path: Path, *, passed: bool, evidence_mode: str = "formal") -> Path:
    path.write_text(
        json.dumps(
            {
                "evidence_mode": evidence_mode,
                "gates": {gate: passed for gate in DN_TUS_PROMOTION_GATES},
                "blockers": [] if passed else ["missing_tier_a_dn_subtype_data"],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_promotion_refuses_missing_formal_gates(tmp_path: Path) -> None:
    result = promote_dn_tus(
        _write_report(tmp_path / "blocked.json", passed=False),
        target="mainline.normal_v2_dn_tus_candidate",
    )
    assert result["status"] == "blocked"
    assert result["registry_mutated"] is False
    assert result["promotion_action"] == "refused_fail_closed"


def test_promotion_never_mutates_registry_automatically(tmp_path: Path) -> None:
    result = promote_dn_tus(
        _write_report(tmp_path / "ready.json", passed=True),
        target="mainline.normal_v2_dn_tus_candidate",
    )
    assert result["status"] == "candidate_ready"
    assert result["registry_mutated"] is False
    assert result["promotion_action"] == "ready_for_reviewed_registry_patch"


def test_promotion_rejects_other_target(tmp_path: Path) -> None:
    with pytest.raises(PromotionError):
        promote_dn_tus(_write_report(tmp_path / "ready.json", passed=True), target="mainline.normal")
