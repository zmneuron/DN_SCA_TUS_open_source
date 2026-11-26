import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_drg_somatosensory_evidence_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["drg_somatosensory_mechanism_evidence"]
    assert evidence["gates"]["corrected_GSE275643_verified"] is True
    assert evidence["gates"]["living_peripheral_somatosensory_route_is_a_supported_competitor"] is True
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert evidence["gates"]["parameter_transfer_to_DN_protocol_allowed"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
