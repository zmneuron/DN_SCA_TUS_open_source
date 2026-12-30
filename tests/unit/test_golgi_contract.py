import pytest

from dn_sca_tus.full_network import GolgiConnectionEvidence, golgi_connection_gate


def _row(source, *, label="pending", verified=False):
    return GolgiConnectionEvidence(
        source_population=source,
        target_population="Golgi_L",
        connection_probability=0.2,
        weight_nS=0.01,
        delay_ms=2.0,
        failure_rate=0.1,
        species="Mus musculus",
        age_min_months=7.5,
        age_max_months=8.5,
        cerebellar_region="lateral_cerebellar_cortex",
        temperature_C=32.0,
        identity_method="post hoc molecular and anatomical identity",
        evidence_label=label,
        source_locator="fixture://golgi",
        source_sha256="a" * 64,
        animal_count=2,
        cell_count=8,
        source_digest_verified=verified,
        identity_verified=verified,
        animal_level_holdout_verified=verified,
    )


def test_empty_golgi_inputs_remain_blocked():
    result = golgi_connection_gate(())
    assert result["status"] == "blocked_missing_connection_parameters"
    assert result["coordinator_review_ready"] is False
    assert result["canonical_promotion_allowed"] is False
    assert result["checks"]["required_sources_present"] is False


def test_anonymous_or_public_neighbor_rows_cannot_promote():
    result = golgi_connection_gate((_row("MF_L", label="public-neighbor"), _row("Granule_L")))
    assert result["coordinator_review_ready"] is False
    assert result["canonical_promotion_allowed"] is False
    assert result["checks"]["source_identity_verified"] is False


def test_only_verified_animal_level_rows_reach_formal_review_gate():
    result = golgi_connection_gate((_row("MF_L", label="animal", verified=True), _row("Granule_L", label="animal", verified=True)))
    assert result["status"] == "ready_for_coordinator_review"
    assert result["coordinator_review_ready"] is True
    assert result["canonical_promotion_allowed"] is False
    assert result["biological_validation"] is False


@pytest.mark.parametrize("field", ["connection_probability", "weight_nS", "delay_ms", "failure_rate"])
def test_golgi_rows_reject_invalid_numeric_evidence(field):
    row = _row("MF_L")
    with pytest.raises(ValueError):
        GolgiConnectionEvidence(**{**row.__dict__, field: -1.0})
