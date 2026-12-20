from dataclasses import replace
import json
import pytest

from dn_sca_tus.full_network import (DiseaseProfile, FullNetworkRunner, build_default_manifest,
                                     load_subtype_intake)
from dn_sca_tus.full_network.backend.neural import NeuralCircuit
from scripts.research.audit_network_disease import PC, IO, PROFILE, probe
from scripts.research.audit_subtype_intake import TEMPLATE, fixture, corruptions


def test_live_hypothesis_ports():
    results=probe()
    assert all(row["pass_check"] for row in results.values()), results


def test_inactive_electrical_address_has_no_chemical_proxy():
    with pytest.raises(ValueError, match="inactive"):
        NeuralCircuit(overrides={IO: .15})


def test_no_profile_or_injected_implicit_source():
    m=build_default_manifest()
    registry, _ =fixture()
    for record in (load_subtype_intake(TEMPLATE),registry, {PC:1.1},None):
        with pytest.raises(ValueError):
            FullNetworkRunner(m,disease_profiles={PROFILE:record})
    runner=FullNetworkRunner(m)
    for row in m.conditions:
        if row.name.startswith("D"):
            row.parameter_overrides[PC]=1.1
    with pytest.raises(ValueError):
        runner.run("D_sham",duration_ms=1.)


def test_both_arms_use_frozen_hypothesis():
    hz={"Lat_E_L":{"bias_pA":190.}}
    runner=FullNetworkRunner(build_default_manifest(),disease_profiles={
        PROFILE:DiseaseProfile("scaled_input",{PC:1.1},"hypothesis",hz)})
    first=runner.run("D_sham",duration_ms=1.)
    first.overrides["intrinsic"]["Lat_E_L"]["bias_pA"]=210.
    second=runner.run("D_TUS",duration_ms=1.)
    assert first.graph==second.graph
    assert second.overrides["intrinsic"]==hz
    assert second.overrides["source"]=="named_hypothesis"
    assert second.disease_status=="profiled_hypothesis" and not second.biological_validation


def test_unknown_intake_keeps_defaults_and_no_automatic_activation(tmp_path):
    blank=load_subtype_intake(TEMPLATE).receipt()
    assert blank["status"]=="pending_metadata" and blank["runtime_profile"]==PROFILE
    registry, row=fixture()
    path=tmp_path/"metadata.json"
    path.write_text(json.dumps(row))
    result=load_subtype_intake(path,registry=registry).receipt()
    assert result["training_samples"]==result["training_subjects"]==result["holdout_ids"]==1
    assert result["disease_status"]=="unparameterized_neutral"
    assert not any(result[k] for k in ("automatic_activation","biological_validation","holdout_outcomes_read"))
    with pytest.raises(ValueError):
        load_subtype_intake(path)
    path.write_text('{"evidence_label":"animal",'+json.dumps(row)[1:])
    with pytest.raises(ValueError,match="duplicate JSON"):
        load_subtype_intake(path,registry=registry)


@pytest.mark.parametrize("case", list(corruptions(fixture()[1])))
def test_reject_bad_records(tmp_path,case):
    registry,row=fixture()
    path=tmp_path/"metadata.json"
    path.write_text(json.dumps(corruptions(row)[case]))
    with pytest.raises(ValueError):
        load_subtype_intake(path,registry=registry)


def test_inputs_have_identity_evidence(tmp_path):
    registry,row=fixture()
    path=tmp_path/"metadata.json"
    first,*others=registry.samples
    uncertain=registry.cohort.register([replace(first,identity_status="unconfirmed"),*others])
    row["registry_sha256"]=uncertain.sha256
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="identity"):
        load_subtype_intake(path, registry=uncertain)
