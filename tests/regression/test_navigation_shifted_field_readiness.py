import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_navigation_shifted_field_gate_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    audit = readiness["navigation_shifted_field_gate_audit"]
    assert audit["gates"]["navigation_shifted_field_gate_fail_closed"] is True
    assert audit["gates"]["complete_file_backed_fixture_structure_accepted"] is True
    assert audit["synthetic_validation_fixture"]["formal_evidence"] is False
    assert audit["gates"]["current_real_rat_DN_shifted_field_manifest_available"] is False
    assert any("array rolling" in blocker for blocker in readiness["blockers"])
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
