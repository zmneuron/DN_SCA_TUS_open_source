import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_state_hypothesis_audit_retains_trends_but_blocks_formal_use():
    payload = json.loads(
        (ROOT / "results/sca_state_hypothesis_v1/state_hypothesis_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert payload["paired_seed_count"] == 5
    assert all(
        state["mapping_status"] == "retained_as_trend_hypothesis"
        for state in payload["state_results"].values()
    )
    assert payload["formal_sca_model_use_allowed"] is False
    assert payload["sca_tus_efficacy_testing_allowed"] is False
    assert payload["dn_tus_parameter_optimization_allowed"] is False


def test_pause_prone_mapping_is_not_an_effect_size_calibration():
    payload = json.loads(
        (ROOT / "results/sca_state_hypothesis_v1/state_hypothesis_audit.json").read_text(
            encoding="utf-8"
        )
    )
    state = payload["state_results"]["pause_prone_sca1"]
    assert state["direction_checks"]["isi_25_percent"]["passed"] is True
    assert state["adaptive_retuning_allowed"] is False
