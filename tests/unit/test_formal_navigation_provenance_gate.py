from scripts.research.audit_formal_navigation_provenance_gate import (
    EXPECTED_NAVIGATION_FAILURES,
    build_audit,
)


def test_formal_navigation_provenance_gate_is_fail_closed():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["v50_navigation_constraint_basis_verified"] is True
    assert gates["missing_navigation_provenance_rejected"] is True
    assert gates["invalid_or_over_limit_navigation_provenance_rejected"] is True
    assert gates["complete_navigation_provenance_structure_accepted"] is False
    assert gates["complete_navigation_summary_rejected_without_files"] is True
    assert gates["formal_navigation_provenance_gate_fail_closed"] is True
    assert gates["current_formal_DN_navigation_provenance_available"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_formal_navigation_audit_exposes_every_required_failure():
    payload = build_audit()
    missing = set(payload["missing_navigation_case"]["failures"])
    invalid = set(payload["invalid_navigation_case"]["failures"])
    assert EXPECTED_NAVIGATION_FAILURES <= missing
    assert EXPECTED_NAVIGATION_FAILURES <= invalid
    assert set(payload["complete_navigation_case"]["navigation_failures"]) == {
        "formal_navigation_protocol_id_required",
        "formal_navigation_shifted_field_manifest_file_required",
    }
    metrics = payload["complete_navigation_case"]["navigation_metrics"]
    assert metrics["navigation_uncertainty_mm"] == 1.0
    assert metrics["navigation_worst_case_1mm_dn_coverage_fraction"] == 0.90
    assert metrics["navigation_worst_case_1mm_pc_p95_to_dn_p50_ratio"] == 0.25
    assert metrics["navigation_3mm_failure_mode_characterized"] is True
