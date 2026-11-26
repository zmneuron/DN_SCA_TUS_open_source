import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_cerebellar_figure_trends_are_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["cerebellar_figure_trend_evidence"]
    assert evidence["gates"]["official_main_figures_downloaded_and_hashed"] is True
    assert evidence["gates"]["acute_4_AP_seizure_suppression_trend_available"] is True
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert evidence["gates"]["parameter_transfer_to_DN_protocol_allowed"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
