import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_failed_dn_pc_spatial_identifiability_is_propagated_fail_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["fischer_ratlas_registration_feasibility_audit"]

    assert audit["gates"]["brain_mask_affine_registration_feasible"] is True
    assert audit["gates"]["held_out_dn_inside_ratlas_brain"] is True
    assert audit["gates"]["dn_pc_region_spatial_identifiability_passed"] is False
    assert audit["gates"]["license_reuse_terms_unambiguous"] is False
    assert any("spatial-identifiability failure" in blocker for blocker in readiness["blockers"])
    assert readiness["status"] == "blocked"
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
