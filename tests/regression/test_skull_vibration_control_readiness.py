import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_skull_vibration_control_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["skull_vibration_control_evidence"]
    assert evidence["gates"]["animal_mechanical_vibration_control_available"] is True
    assert evidence["gates"]["actuator_motor_response_lower_than_FUS"] is True
    assert evidence["gates"]["auditory_pathway_isolated"] is False
    assert evidence["gates"]["somatosensory_pathway_isolated"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
