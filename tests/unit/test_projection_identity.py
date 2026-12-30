import pytest

from dn_sca_tus.full_network import ProjectionIdentityRecord, projection_identity_gate


def _row(sample, animal="a1", unit="u1", *, identity="DN_E", split="train",
         component="IPSC", evidence="animal", verified=True):
    projection_target = "DN_E" if component else ("IO" if identity == "DN_I_NO" else None)
    projection_method = "genetic label and post hoc anatomy" if component or identity == "DN_I_NO" else None
    return ProjectionIdentityRecord(
        sample_id=sample,
        animal_id=animal,
        unit_id=unit,
        cell_identity=identity,
        presynaptic_cell_class="PC" if component else None,
        postsynaptic_cell_class="DN_E" if component else None,
        projection_target=projection_target,
        projection_identity_method=projection_method,
        synaptic_component=component,
        source_sha256="b" * 64,
        evidence_label=evidence,
        split=split,
        source_locator="fixture://projection-identity",
        species="Mus musculus",
        age_months=8.0,
        cerebellar_region="lateral_cerebellar_cortex",
        nucleus="lateral_cerebellar_nucleus",
        laterality="L",
        preparation="acute_slice",
        temperature_C=32.0,
        recording_mode="voltage_clamp",
        identity_verified=verified,
        projection_verified=verified,
        source_digest_verified=verified,
        animal_level_holdout_verified=verified,
        synthetic_opt_in=evidence == "synthetic",
    )


def test_missing_identity_is_blocked_without_inference_from_component():
    row = _row("s1", identity="unknown", verified=False)
    result = projection_identity_gate([row])
    assert result["status"] == "blocked_missing_identity_provenance"
    assert result["coordinator_review_ready"] is False
    assert result["parameter_admission_allowed"] is False
    assert result["biological_validation"] is False


def test_verified_fixture_can_reach_review_but_never_parameter_admission():
    result = projection_identity_gate([_row("s1"), _row("s2", unit="u2", component="EPSC")])
    assert result["status"] == "ready_for_coordinator_review"
    assert result["coordinator_review_ready"] is True
    assert result["parameter_admission_allowed"] is False
    assert result["real_samples"] == 0 and result["animal_count"] == 0


def test_public_neighbor_cannot_reach_review():
    result = projection_identity_gate([_row("s1", evidence="public-neighbor", verified=False)])
    assert result["coordinator_review_ready"] is False
    assert result["checks"]["source_digest_verified"] is False


def test_same_unit_cannot_be_both_local_and_no_projection():
    result = projection_identity_gate([
        _row("s1", unit="u1", identity="DN_I_local", component=None),
        _row("s2", unit="u1", identity="DN_I_NO", component=None),
    ])
    assert result["checks"]["no_local_no_identity_conflict"] is False
    assert result["coordinator_review_ready"] is False


def test_animal_cannot_cross_training_and_holdout():
    result = projection_identity_gate([
        _row("s1", animal="a1", split="train"),
        _row("s2", animal="a1", unit="u2", split="held_out"),
    ])
    assert result["checks"]["no_train_holdout_animal_overlap"] is False
    assert result["coordinator_review_ready"] is False


def test_named_projection_requires_target_and_confirmation_method():
    row = _row("s1").__dict__.copy()
    row.update(cell_identity="PC", projection_target=None,
               projection_identity_method=None, synaptic_component=None,
               presynaptic_cell_class=None, postsynaptic_cell_class=None)
    with pytest.raises(ValueError):
        ProjectionIdentityRecord(**row)


@pytest.mark.parametrize("field", ["source_sha256", "age_months", "temperature_C"])
def test_invalid_provenance_values_are_rejected(field):
    row = _row("s1")
    value = "not-a-hash" if field == "source_sha256" else (-1 if field == "age_months" else 100)
    with pytest.raises(ValueError):
        ProjectionIdentityRecord(**{**row.__dict__, field: value})
