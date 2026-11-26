import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_cerebellar_thermal_behavior_evidence_is_visible_but_not_promoted():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["cerebellar_thermal_behavior_evidence"]
    assert evidence["gates"]["real_CC_BY_files_downloaded_and_hash_verified"] is True
    assert evidence["gates"]["formal_local_dose_eligible"] is False
    assert evidence["gates"]["direct_DN_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
