from scripts.research.audit_navigation_shifted_field_gate import build_audit


def test_navigation_shifted_field_gate_closes_file_level_substitution_paths():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["complete_file_backed_fixture_structure_accepted"] is True
    assert gates["missing_manifest_rejected"] is True
    assert gates["tampered_summary_rejected"] is True
    assert gates["array_roll_proxy_rejected"] is True
    assert gates["navigation_shifted_field_gate_fail_closed"] is True
    assert payload["synthetic_validation_fixture"]["formal_evidence"] is False
