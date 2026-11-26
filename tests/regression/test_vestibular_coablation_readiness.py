import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_vestibular_coablation_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["vestibular_coablation_evidence"]
    assert evidence["gates"]["clean_mouse_utricular_ablation_verified"] is True
    assert evidence["gates"]["pure_auditory_ablation_design"] is False
    assert evidence["gates"]["auditory_vs_vestibular_effect_separable"] is False
    assert evidence["gates"]["ultrasound_can_activate_otolith_organs"] is True
    assert evidence["gates"]["animal_level_ultrasound_vestibular_raw_data_available"] is False
    assert evidence["gates"]["vestibular_route_excluded"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
