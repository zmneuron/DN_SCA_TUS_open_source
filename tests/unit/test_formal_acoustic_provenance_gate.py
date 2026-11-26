from scripts.research.audit_formal_acoustic_provenance_gate import build_audit


def test_formal_acoustic_provenance_gate_is_fail_closed():
    payload = build_audit()
    assert payload["gates"]["opaque_hashes_without_licenses_and_calibration_rejected"] is True
    assert payload["gates"]["complete_formal_acoustic_provenance_structure_accepted"] is True
    assert payload["gates"]["formal_acoustic_provenance_gate_fail_closed"] is True
    assert payload["gates"]["current_formal_DN_acoustic_provenance_available"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
