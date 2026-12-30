from scripts.research.audit_tus_fraction_consistency import build


def test_fraction_audit_separates_stale_history_from_current_contract(tmp_path):
    receipt = build(tmp_path)
    assert receipt["decision"] == "historical_mismatch_is_stale_artifact_current_contract_consistent"
    assert receipt["network_runs"] == 1
    assert receipt["real_samples"] == 0
    assert any(row["mismatch_count"] > 0 for row in receipt["historical_receipts"])
    smoke = receipt["current_smoke"]
    assert smoke["tus_active_fraction"] == smoke["tus_active_time_fraction"]
    assert smoke["dynamic_backend_cells"] == 2576
    assert smoke["dynamic_backend_edges"] == 70876
