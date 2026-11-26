import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_real_pv_histology_is_embedded_without_unlocking_direct_dn_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["whs_rat_pv_histology_audit"]

    assert audit["gates"]["four_animal_raw_pv_histology_available"] is True
    assert audit["gates"]["four_animal_whs_v4_anchoring_available"] is True
    assert audit["gates"]["v2_v4_version_mismatch_detected"] is True
    assert audit["gates"]["purkinje_specific_cell_identity_available"] is False
    assert any("Four open Sprague-Dawley parvalbumin histology animals" in blocker for blocker in readiness["blockers"])
    assert readiness["status"] == "blocked"
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
