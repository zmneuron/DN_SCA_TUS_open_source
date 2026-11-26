from scripts.research.build_2026_cerebellar_tus_update_evidence import build_evidence


def test_2026_cerebellar_tus_update_strengthens_network_competitor_only():
    evidence = build_evidence()
    rat = evidence["sources"]["rat_cerebellar_tus_article"]
    decision = evidence["mechanism_decision"]
    assert rat["parameters"]["frequency_khz"] == 500
    assert rat["parameters"]["prf_hz"] == [1000, 10000]
    assert rat["reported_direction"]["remote_effect_mainly_cerebellar_cortex_not_deep_nucleus"] is True
    assert decision["prf_dependent_cerebellar_network_modulation_supported"] is True
    assert decision["cerebellar_cortex_route_required_as_competitor"] is True
    assert decision["direct_dn_ultrasound_response_identified"] is False
    assert decision["direct_dn_optimization_allowed"] is False
    assert decision["formal_candidate_promotion_allowed"] is False
