import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_human_dcn_targeting_design_is_visible_without_opening_formal_acoustics():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["human_dcn_targeting_design_evidence"]
    assert evidence["gates"]["human_MNI152_skull_aware_simulation_declared"] is True
    assert evidence["gates"]["navigation_misalignment_sensitivity_declared"] is True
    assert evidence["gates"]["raw_3d_acoustic_field_available"] is False
    assert evidence["gates"]["formal_rat_DN_acoustic_use_allowed"] is False
    assert any("1/3-mm navigation-sensitivity" in blocker for blocker in readiness["blockers"])
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
