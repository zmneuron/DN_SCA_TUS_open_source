from dataclasses import replace
from hashlib import sha256
import json

import pytest

from dn_sca_tus.full_network import check_subtype_pair, subtype_inventory_bytes
from dn_sca_tus.full_network.file_access import SourceHandoff
from scripts.research.audit_network_subtype_pair import FAULTS, alter, demo, encode, issue, run


def test_pair_receipt_is_not_an_outcome_or_a_model(tmp_path):
    r, row, policy, h = demo(tmp_path)
    inventory = json.loads(h.content)
    assert inventory["schema"] == "lcn-subtype-source-inventory/1"
    assert {s["sample_id"] for s in inventory["training_sources"]} == {"pass", "fi", "thr", "exc", "inh"}
    assert inventory["holdout_splits"] == {"b":"held_out"}
    assert all(r.resolve("held").source_sha256 not in str(value) for value in inventory.values())
    result = check_subtype_pair(encode(row), registry=r, policy=policy, handoff=h)
    assert result["scope"] == "matched_metadata_and_spike_policy_only"
    assert result["source_inventory_sha256"] == sha256(h.content).hexdigest() == row["source_sha256"]
    assert result["training_units"] == 2 and result["measurement_rows"] == 7
    assert result["source_inventory_matched"] and result["spike_policy_matched"]
    assert result["holdout_animals_estimable"] is None
    assert all(not result[k] for k in ("recording_method_verified", "model_fit_verified", "selection_eligible",
                                        "independent_origin_verified", "measurement_values_verified",
                                        "original_payloads_verified", "holdout_outcomes_read",
                                        "biological_validation", "automatic_activation"))
    assert result["runtime_profile"] == "SCA_unspecified"


@pytest.mark.parametrize("fault", FAULTS)
def test_unchanged_inventory_forbids_changed_inputs(tmp_path, fault):
    r, row, policy, h = demo(tmp_path)
    other, candidate, strategy = alter(r, row, policy, fault)
    with pytest.raises(ValueError):
        check_subtype_pair(encode(candidate), registry=other, policy=strategy, handoff=h)


@pytest.mark.parametrize("fault", ["class", "side", "no_measurement", "omit_animal", "cross_domain",
                                   "holdout_preparation"])
def test_even_new_inventory_cannot_claim_matched_design(tmp_path, fault):
    r, row, policy, _ = demo(tmp_path)
    other, candidate, strategy = alter(r, row, policy, fault)
    with pytest.raises(ValueError):
        issue(candidate, other, strategy)


def test_independently_held_bytes_are_necessary_but_not_sufficient(tmp_path):
    reg, row, policy, initial = demo(tmp_path)
    other, updated, policy = alter(reg, row, policy, "unit")
    handoff = issue(updated, other, policy)
    updated["source_sha256"] = handoff.expected_sha256
    with pytest.raises(ValueError):
        check_subtype_pair(encode(updated), registry=other, policy=policy,
                           handoff=replace(handoff, expected_sha256=initial.expected_sha256))
    result = check_subtype_pair(encode(updated), registry=other, policy=policy, handoff=handoff)
    assert result["training_units"] == 3
    assert not result["independent_origin_verified"]


def test_failed_holdout_is_kept_and_not_assumed_estimable(tmp_path):
    r, row, policy, _ = demo(tmp_path)
    study = r.cohort.register(replace(s, identity_status="failed") if s.sample_id == "held"
                              else s for s in r.samples)
    row["registry_sha256"] = study.sha256
    h = issue(row, study, policy)
    row["source_sha256"] = h.expected_sha256
    result = check_subtype_pair(encode(row), registry=study, policy=policy, handoff=h)
    assert result["holdout_ids"] == result["registered_holdout_records"] == 1
    assert result["holdout_records_without_confirmed_identity"] == 1
    assert result["holdout_animals_estimable"] is None


def test_typed_inputs_and_duplicate_fields(tmp_path):
    r, row, policy, h = demo(tmp_path)
    payload = encode(row)
    path = tmp_path/"not-a-payload"
    for invalid in (path, bytearray(payload), b'{"subtype":null,'+payload[1:]):
        with pytest.raises(ValueError):
            check_subtype_pair(invalid, registry=r, policy=policy, handoff=h)
    for invalid in (None, SourceHandoff(path, h.expected_sha256), SourceHandoff(h.content+b" ", h.expected_sha256)):
        with pytest.raises(ValueError):
            check_subtype_pair(payload, registry=r, policy=policy, handoff=invalid)
    with pytest.raises(ValueError):
        subtype_inventory_bytes(payload, registry=r, policy=policy)


def test_audit_retains_policy_and_all_faults(tmp_path):
    assert run(tmp_path) == 0
    assert set(tmp_path.glob("fault_*.json")) == {tmp_path/f"fault_{k}.json" for k in FAULTS}
    base = json.loads((tmp_path/"policy.json").read_text())
    fault = json.loads((tmp_path/"fault_policy.json").read_text())["policy"]
    assert base["stop_ms"] == 1000 and fault["stop_ms"] == 2000
