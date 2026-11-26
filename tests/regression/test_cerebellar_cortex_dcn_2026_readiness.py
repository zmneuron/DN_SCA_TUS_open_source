import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_cerebellar_cortex_dcn_2026_evidence_is_visible_in_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["cerebellar_cortex_dcn_2026_evidence"]
    assert evidence["gates"]["official_supplement_downloaded_and_hashed"] is True
    assert evidence["gates"]["cerebellar_cortex_vs_DCN_competition_available"] is True
    assert evidence["gates"]["open_trial_or_animal_level_raw_data_available"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert evidence["gates"]["parameter_transfer_to_DN_protocol_allowed"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
