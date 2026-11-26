import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_clean_mouse_access_recovery_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["clean_mouse_access_recovery_evidence"]
    assert evidence["gates"]["paper_declares_public_OSF_data_and_code"] is True
    assert evidence["gates"]["published_deaf_control_design_verified"] is True
    assert evidence["gates"]["vestibular_coablation_present"] is True
    assert evidence["gates"]["pure_auditory_ablation_design"] is False
    assert evidence["gates"]["auditory_vs_vestibular_effect_separable"] is False
    assert evidence["gates"]["anonymous_OSF_raw_data_downloaded"] is False
    assert evidence["gates"]["animal_level_raw_records_available"] is False
    assert evidence["gates"]["somatosensory_or_non_auditory_route_isolated"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
