from scripts.research.audit_v35_safety_reproduction import build_audit


def test_project_mi_formula_reproduces_v35_report():
    payload = build_audit()
    reproduction = payload["v35_reproduction"]
    assert reproduction["reported_maximum_MI"] == 0.35
    assert reproduction["reproduced_maximum_MI"] == 0.35
    assert reproduction["MI_formula_reproduced"] is True
    assert reproduction["reported_thermal_trend_reproduced"] is True


def test_candidate_protocols_only_receive_mi_screening():
    payload = build_audit()
    rows = {row["protocol_id"]: row for row in payload["candidate_protocol_screening"]}
    assert rows["enhancement"]["mechanical_index_screening"] < rows["suppression"]["mechanical_index_screening"]
    assert all(row["nominal_MI_below_preregistered_limit"] for row in rows.values())
    assert all(row["candidate_temperature_input_available"] is False for row in rows.values())
    assert all(row["formal_safety_gate_passed"] is False for row in rows.values())
    assert payload["gates"]["formal_candidate_safety_gate_passed"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
