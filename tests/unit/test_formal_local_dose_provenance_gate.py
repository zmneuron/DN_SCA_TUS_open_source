from scripts.research.audit_evidence_pack_local_dose_provenance_gate import build_audit


def test_formal_local_dose_provenance_gate_is_fail_closed():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["missing_or_unmatched_local_dose_provenance_rejected"] is True
    assert gates["complete_formal_local_dose_provenance_structure_accepted"] is True
    assert gates["legacy_pilot_local_dose_remains_screening_only"] is True
    assert gates["current_formal_DN_evidence_pack_local_dose_available"] is False
    assert gates["formal_dn54_input_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
