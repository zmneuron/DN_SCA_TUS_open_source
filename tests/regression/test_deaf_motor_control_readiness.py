import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_deaf_motor_control_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["deaf_motor_control_evidence"]
    assert evidence["gates"]["peripheral_auditory_necessity_excluded_for_reported_motor_design"] is True
    assert evidence["gates"]["animal_level_raw_records_available"] is False
    assert evidence["gates"]["somatosensory_route_excluded"] is False
    assert evidence["gates"]["vestibular_route_excluded"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
