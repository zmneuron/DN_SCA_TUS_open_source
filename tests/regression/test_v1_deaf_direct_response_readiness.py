import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v1_deaf_direct_response_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["v1_deaf_direct_response_evidence"]
    assert evidence["gates"]["auditory_confound_excluded_for_reported_V1_design"] is True
    assert evidence["gates"]["somatosensory_confound_excluded"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert evidence["gates"]["parameter_transfer_to_DN_protocol_allowed"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
