from scripts.research.audit_formal_temperature_provenance_gate import build_audit


def test_formal_temperature_provenance_gate_is_fail_closed():
    payload = build_audit()
    assert payload["gates"]["numeric_temperature_without_provenance_rejected"] is True
    assert payload["gates"]["complete_temperature_provenance_accepted"] is True
    assert payload["gates"]["formal_temperature_gate_fail_closed"] is True
    assert payload["gates"]["current_formal_DN_field_temperature_provenance_available"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
