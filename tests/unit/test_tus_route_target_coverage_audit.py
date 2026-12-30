from scripts.research.audit_tus_route_target_coverage import build


def test_route_target_audit_reports_representative_only_controls(tmp_path):
    receipt = build(tmp_path)
    assert receipt["decision"] == "representative_engineering_controls_only"
    assert receipt["biological_validation"] is False
    assert receipt["network_runs"] == 0
    routes = {row["route"]: row for row in receipt["routes"]}
    assert routes["direct_lcn"]["representative_target"] == "Lat_E_L"
    assert routes["direct_lcn"]["uncovered_declared_targets"] == ["Lat_I_local_L", "Lat_I_NO_L"]
    assert routes["sensory_auditory"]["uncovered_declared_targets"] == ["IO_L"]
    assert routes["off_focus"]["uncovered_declared_targets"] == ["IO_L", "CFA_L23E_R"]
