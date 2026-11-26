import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_s1_pom_final_access_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["s1_pom_final_access_evidence"]
    assert evidence["gates"]["final_publication_metadata_verified"] is True
    assert evidence["gates"]["DANDI_001877_valid_nonzero_assets_available"] is False
    assert evidence["gates"]["tFUS_generated_somatosensory_route_isolated"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
