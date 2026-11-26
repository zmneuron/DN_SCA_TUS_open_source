import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_formal_navigation_gate_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    audit = readiness["formal_navigation_provenance_audit"]
    assert audit["gates"]["missing_navigation_provenance_rejected"] is True
    assert audit["gates"]["invalid_or_over_limit_navigation_provenance_rejected"] is True
    assert audit["gates"]["complete_navigation_provenance_structure_accepted"] is False
    assert audit["gates"]["complete_navigation_summary_rejected_without_files"] is True
    assert audit["gates"]["current_formal_DN_navigation_provenance_available"] is False
    assert any("plus/minus 1 mm" in blocker for blocker in readiness["blockers"])
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
