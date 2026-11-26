import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_nociceptive_fiber_control_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["nociceptive_fiber_control_evidence"]
    assert evidence["gates"]["parameters_iteratively_adjusted"] is True
    assert evidence["gates"]["preregistered_parameter_window_verified"] is False
    assert evidence["gates"]["complete_methods_retrieved"] is False
    assert evidence["gates"]["animal_level_raw_records_available"] is False
    assert evidence["gates"]["protocol_matched_somatosensory_only_control_available"] is False
    assert evidence["gates"]["all_somatosensory_routes_excluded"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
