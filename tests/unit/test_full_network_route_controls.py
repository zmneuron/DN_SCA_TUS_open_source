from dn_sca_tus.full_network import build_default_manifest, run_route_controls


def test_route_controls_share_scaffold_and_emit_all_routes():
    result = run_route_controls(build_default_manifest(), duration_ms=1.0, seed=7)
    assert set(result["receipts"]) == {"sham", "direct_lcn", "sensory_auditory", "off_focus"}
    for route, receipt in result["receipts"].items():
        assert receipt["dynamic_backend_cells"] == 2576
        assert receipt["dynamic_backend_edges"] == 70876
        assert receipt["dynamic_backend_pathways"] == 50
        assert receipt["tus_route"] == route
    assert result["receipts"]["sham"]["tus_active_blocks"] == 0
    assert result["receipts"]["direct_lcn"]["tus_active_blocks"] == 1
    assert result["receipts"]["sensory_auditory"]["tus_active_blocks"] == 1
    assert result["receipts"]["off_focus"]["tus_active_blocks"] == 1
