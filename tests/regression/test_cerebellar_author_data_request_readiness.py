import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_author_request_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["cerebellar_author_data_request_evidence"]
    assert evidence["gates"]["same_study_family_supported"] is True
    assert evidence["gates"]["request_sent"] is False
    assert evidence["gates"]["raw_data_received"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
