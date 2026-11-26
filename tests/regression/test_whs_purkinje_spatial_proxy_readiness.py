import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_whs_research_spatial_proxy_is_visible_but_readiness_remains_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["whs_purkinje_spatial_proxy_audit"]

    assert audit["gates"]["whs_open_license_verified"] is True
    assert audit["gates"]["research_dn_molecular_layer_spatial_separation_passed"] is True
    assert audit["gates"]["explicit_purkinje_cell_layer_mask_available"] is False
    assert audit["gates"]["explicit_whs_dn_mask_available"] is False
    assert any("WHS SD v4.01 atlas provides a stronger research-only" in blocker for blocker in readiness["blockers"])
    assert readiness["status"] == "blocked"
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
