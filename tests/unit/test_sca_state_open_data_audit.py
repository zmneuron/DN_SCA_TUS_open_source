from scripts.research.audit_sca_state_against_open_cn_data import build_audit, cell_metrics


def test_cell_metrics_detect_pause_and_irregularity():
    regular = cell_metrics([200, 210, 220, 230, 240], 200, 300)
    paused = cell_metrics([200, 205, 210, 260, 265], 200, 300)
    assert paused["cv2"] > regular["cv2"]
    assert paused["isi_25_percent"] > regular["isi_25_percent"]


def test_historical_sca_audit_remains_nonformal():
    payload = build_audit()
    assert payload["paired_seed_count"] == 5
    assert payload["formal_sca_model_use_allowed"] is False
    assert payload["sca_tus_efficacy_testing_allowed"] is False
    assert "separate frozen disease-state hypotheses" in payload["decision"]
