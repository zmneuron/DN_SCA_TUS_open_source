import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_model_causal_pass_is_registered_without_formal_unlock():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["pc_dn_source_silencing_audit"]
    assert audit["primary_causal_result"]["passed"] is True
    assert audit["model_decision"]["millisecond_signed_timing_identified"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    assert any("gross PC-to-DN_E inhibitory rate causality" in blocker for blocker in readiness["blockers"])
