import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_ratlas_crossmodal_pc_proxy_is_visible_without_opening_formal_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["ratlas_crossmodal_pc_proxy_audit"]
    assert audit["gates"]["ratlas_file_license_resolved"] is True
    assert audit["gates"]["research_pc_offtarget_region_proxy_available"] is True
    assert audit["gates"]["hounsfield_calibrated_ct_available"] is False
    assert audit["gates"]["formal_registered_dn_pc_masks_available"] is False
    assert any("Ratlas-LH file licensing" in blocker for blocker in readiness["blockers"])
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
