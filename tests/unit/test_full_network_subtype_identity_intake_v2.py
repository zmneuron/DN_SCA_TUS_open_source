from dataclasses import asdict
from hashlib import sha256
import json

import pytest

from dn_sca_tus.full_network import load_subtype_intake
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.projection_identity import ProjectionIdentityRecord


TEMPLATE = "models/full_network/subtype_intake_v2.template.json"


def _animal_fixture():
    cohort = Cohort(
        (
            Animal("a-train", "l-train", "train", "D_sham", "batch-1"),
            Animal("a-held", "l-held", "held_out", "D_sham", "batch-2"),
        ),
        evidence_label="animal",
    )
    sample = Sample(
        "sample-ipsc", "a-train", "synaptic_current", "terminal_slice",
        "a" * 64, "confirmed", "animal", "unit-ipsc", "IPSC", "b" * 64,
    )
    registry = cohort.register((sample,))
    sidecar = ProjectionIdentityRecord(
        sample_id="sample-ipsc", animal_id="a-train", unit_id="unit-ipsc",
        cell_identity="DN_E", presynaptic_cell_class="PC",
        postsynaptic_cell_class="DN_E", projection_target="DN_E",
        projection_identity_method="genetic label and post hoc anatomy",
        synaptic_component="IPSC", source_sha256="a" * 64,
        evidence_label="animal", split="train",
        source_locator="controlled://sample-ipsc", species="Mus musculus",
        age_months=8.0, cerebellar_region="lateral_cerebellar_nucleus",
        nucleus="lateral_cerebellar_nucleus", laterality="L",
        preparation="terminal_slice", temperature_C=32.0,
        recording_mode="voltage_clamp", identity_verified=True,
        projection_verified=True, source_digest_verified=True,
        animal_level_holdout_verified=True,
    )
    row = json.loads(open(TEMPLATE, encoding="utf-8").read())
    row.update(
        evidence_label="animal", registry_sha256=registry.sha256,
        source_locator="controlled://intake", source_sha256="d" * 64,
        species="Mus musculus", preparation="terminal_slice", nucleus="Lat",
        laterality="left", cell_class="mixed_inhibitory",
        identity_method="genetic label and post hoc anatomy",
        training_subjects=[
            {"animal_id": "a-train", "age": 8, "age_unit": "months",
             "disease_stage": "unclassified"}
        ],
        input_measurements=[
            {"animal_id": "a-train", "sample_id": "sample-ipsc",
             "measurement": "ipsc", "unit": "pA",
             "constraint": "inhibitory_waveform", "source_sha256": "a" * 64}
        ],
        holdout_animal_ids=["a-held"],
        projection_identity_sidecars=[asdict(sidecar)],
    )
    return registry, row


def test_v2_blank_template_is_pending_and_fail_closed():
    result = load_subtype_intake(TEMPLATE).receipt()
    assert result["status"] == "pending_metadata"
    assert result["identity_sidecars"] == 0
    assert not result["identity_ready"]
    assert result["biological_validation"] is False
    assert result["automatic_activation"] is False


def test_v2_animal_identity_sidecar_binds_to_registry(tmp_path):
    registry, row = _animal_fixture()
    path = tmp_path / "v2.json"
    path.write_text(json.dumps(row), encoding="utf-8")
    result = load_subtype_intake(path, registry=registry).receipt()
    assert result["identity_sidecars"] == 1
    assert result["identity_ready"] is True
    # Identity readiness does not fill unrelated disease metadata.  The
    # fixture deliberately leaves subtype and model-line fields unknown.
    assert result["status"] == "pending_metadata"
    assert "subtype" in result["missing"]
    assert result["biological_validation"] is False
    assert result["automatic_activation"] is False


def test_v2_missing_sidecar_stays_blocked(tmp_path):
    registry, row = _animal_fixture()
    row["projection_identity_sidecars"] = []
    path = tmp_path / "v2_missing.json"
    path.write_text(json.dumps(row), encoding="utf-8")
    result = load_subtype_intake(path, registry=registry).receipt()
    assert result["identity_sidecars"] == 0
    assert result["identity_ready"] is False
    assert "projection_identity_sidecars" in result["missing"]


@pytest.mark.parametrize("field,value", [
    ("source_sha256", "c" * 64),
    ("unit_id", "wrong-unit"),
    ("synaptic_component", "EPSC"),
])
def test_v2_sidecar_mismatch_is_rejected(tmp_path, field, value):
    registry, row = _animal_fixture()
    row["projection_identity_sidecars"][0][field] = value
    path = tmp_path / "v2_bad.json"
    path.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError):
        load_subtype_intake(path, registry=registry)


def test_v1_rejects_v2_only_field(tmp_path):
    registry, row = _animal_fixture()
    row["schema"] = "lcn-subtype-intake/1"
    path = tmp_path / "v1_extra.json"
    path.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError):
        load_subtype_intake(path, registry=registry)


def test_v2_malformed_sidecar_is_rejected_without_registry(tmp_path):
    row = json.loads(open(TEMPLATE, encoding="utf-8").read())
    row["projection_identity_sidecars"] = [{"sample_id": "unbound"}]
    path = tmp_path / "v2_malformed_pending.json"
    path.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid projection identity sidecar"):
        load_subtype_intake(path)
