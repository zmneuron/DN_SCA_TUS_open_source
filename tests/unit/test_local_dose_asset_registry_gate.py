from scripts.research.audit_local_dose_asset_registry_gate import build_audit


def test_local_dose_asset_registry_gate_is_fail_closed():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["unregistered_mismatched_or_nonreusable_assets_rejected"] is True
    assert gates["complete_registry_structure_accepted"] is True
    assert gates["closed_formal_acoustic_audit_rejected_by_importer"] is True
    assert gates["current_verified_formal_local_dose_asset_registry_available"] is False
    assert gates["formal_dn54_input_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
