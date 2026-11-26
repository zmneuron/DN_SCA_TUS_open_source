from dn_sca_tus.validation.dn_tus import evaluate_dn_tus_candidate_readiness


def test_current_dn_tus_candidate_is_blocked_and_unregistered():
    payload = evaluate_dn_tus_candidate_readiness()
    assert payload["status"] == "blocked"
    assert payload["candidate_creation_allowed"] is False
    assert payload["registry_entry_present"] is False
    assert "real_kwave_field" in payload["blockers"]
    assert "three_independent_dn_response_datasets" in payload["blockers"]
