from scripts.research.audit_s1_pom_live_repositories import candidate_summary, dandi_gate


def test_dandi_gate_requires_nonempty_valid_assets():
    assert dandi_gate({"payload": {"identifier": "001877", "draft_version": {"asset_count": 0, "size": 0, "status": "Invalid"}}})["nonempty_validated_assets"] is False
    assert dandi_gate({"payload": {"identifier": "001877", "draft_version": {"asset_count": 2, "size": 100, "status": "Valid"}}})["nonempty_validated_assets"] is True


def test_discovery_metadata_never_becomes_formal_evidence():
    summary = candidate_summary({"name": "search", "url": "https://example.test", "status": "ok", "sha256": "x", "payload": {"results": [{"title": "tFUS S1 POm"}]}})
    assert summary["contains_target_terms"] is True
    assert summary["raw_trace_verified"] is False
    assert summary["actionable_for_formal_fit"] is False
