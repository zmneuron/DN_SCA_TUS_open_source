import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_rat_dn_anatomy_prior_is_visible_without_opening_formal_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["rat_dn_anatomy_asset_audit"]
    assert audit["gates"]["research_dn_atlas_prior_available"] is True
    assert audit["gates"]["formal_registered_dn_pc_masks_available"] is False
    assert any("Fischer-344 atlas" in blocker for blocker in readiness["blockers"])
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
