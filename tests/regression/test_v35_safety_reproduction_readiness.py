import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v35_safety_reproduction_is_visible_but_formal_safety_stays_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["safety_reproduction_audit"]
    assert audit["gates"]["project_MI_formula_validated_against_v35"] is True
    assert audit["gates"]["reported_v35_temperature_trend_reproduced"] is True
    assert audit["gates"]["all_candidate_nominal_MI_below_limit"] is True
    assert audit["gates"]["candidate_temperature_identified"] is False
    assert audit["gates"]["formal_candidate_safety_gate_passed"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
