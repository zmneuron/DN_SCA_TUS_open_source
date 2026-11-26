import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_vestibular_specific_control_design_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["vestibular_specific_control_design_evidence"]
    assert evidence["gates"]["auditory_intact_otoconia_deficient_model_supported"] is True
    assert evidence["gates"]["otoconia_deficiency_is_complete_vestibular_ablation"] is False
    assert evidence["gates"]["protocol_matched_ultrasound_control_available"] is False
    assert evidence["gates"]["animal_level_ultrasound_records_available"] is False
    assert evidence["gates"]["auditory_vs_vestibular_effect_separable_now"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
