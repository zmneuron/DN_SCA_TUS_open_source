"""Cross the CSV boundary and check the dossier vocabulary, origins and denominators."""
from dataclasses import replace

import pytest

from dn_sca_tus.full_network import load_subtype_intake
from dn_sca_tus.full_network.conditional import Channel
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from scripts.research.audit_network_dossier import (CASES, TEMPLATE, dossier, files, policy,
                                                     register, review, token)


def subset(tmp_path, *names):
    animals, samples = register(tmp_path)
    ids = {CASES[name][0] for name in names} | {"held", "response", "held-input", "outcome"}
    return files(tmp_path, animals, [row for row in samples if row["sample_id"] in ids])


@pytest.mark.parametrize("metric", CASES)
def test_individual_constraint_from_csv(tmp_path, metric):
    reg = subset(tmp_path, metric)
    policy().validate_roster(reg)
    summary = review(tmp_path, reg, dossier(reg, [metric]))
    assert summary["status"] == "synthetic_interface_only"
    assert summary["training_samples"] == summary["holdout_ids"] == 1
    assert not summary["automatic_activation"]


def test_seven_constraints_from_two_units_one_subject(tmp_path):
    reg = subset(tmp_path, *CASES)
    policy().validate_roster(reg)
    result = review(tmp_path, reg, dossier(reg))
    assert [result[name] for name in ("training_subjects", "training_units", "training_samples",
                                      "measurement_rows", "holdout_ids")] == [1, 2, 5, 7, 1]
    assert reg.cohort.resolve("alias-b").split == "held_out"
    for row in (load_subtype_intake(TEMPLATE).receipt(), result):
        assert row["runtime_profile"] == "SCA_unspecified"
        assert row["disease_status"] == "unparameterized_neutral"
        for key in ("automatic_activation", "biological_validation", "holdout_outcomes_read",
                    "original_payloads_verified", "animal_effect_estimated"):
            assert row[key] is False


def test_same_local_cell_name_in_distinct_animals(tmp_path):
    animals, samples = register(tmp_path)
    animals.append(dict(animals[0], animal_id="d", aliases_json="[]"))
    samples.append(dict(samples[0], animal_id="d", sample_id="other",
                        source_sha256=token("d"), original_sha256=token("d-raw")))
    reg = files(tmp_path, animals, samples)
    row = dossier(reg, ["capacitance", "time_constant"])
    row["training_subjects"].append(dict(row["training_subjects"][0], animal_id="d"))
    row["input_measurements"].append(dict(row["input_measurements"][0], animal_id="d",
                                          sample_id="other", source_sha256=token("d")))
    result = review(tmp_path, reg, row)
    assert result["training_units"] == result["training_subjects"] == 2


@pytest.mark.parametrize("metric", CASES)
@pytest.mark.parametrize("field", ["unit", "constraint", "modality"])
def test_each_constraint_rejects_mismatch(tmp_path, metric, field):
    # Eliminate unrelated CSV fields. A failure to load the one valid sample is a test failure.
    reg = subset(tmp_path, metric)
    row = dossier(reg, [metric])
    entry = row["input_measurements"][0]
    if field == "modality":
        reg = reg.cohort.register(
            replace(s, modality="spontaneous", component=None) if s.sample_id == entry["sample_id"]
            else s for s in reg.samples)
        row["registry_sha256"] = reg.sha256
    else:
        entry[field] = "nS" if field == "unit" else "conductance_change"
    with pytest.raises(ValueError, match="measurement|constraint|component"):
        review(tmp_path, reg, row)


@pytest.mark.parametrize("name", ["threshold", "capacitance", "input_resistance", "time_constant", "fi_curve",
                                  "epsc", "ipsc"])
def test_no_ambiguous_in_memory_shortcut(tmp_path, name):
    # Legacy constructors accepted generic intrinsic and untyped synthetic current.
    cohort = Cohort((Animal("a", "one", "train", "D_sham", "demo", ("alias-a",)),
                     Animal("b", "two", "held_out", "D_sham", "demo", ("alias-b",))))
    key = CASES[name][0]
    kind = "synaptic_current" if name in {"epsc", "ipsc"} else "intrinsic"
    reg = cohort.register([Sample(key, "a", kind, "synthetic", token(key+":export"), "confirmed")])
    with pytest.raises(ValueError, match="measurement|constraint|component"):
        review(tmp_path, reg, dossier(reg, [name]))


@pytest.mark.parametrize("name,other", [("epsc", "inh"), ("ipsc", "exc"), ("threshold", "pass"),
                                         ("threshold", "fi"), ("fi_curve", "thr"), ("time_constant", "fi"),
                                         ("time_constant", "held-input"), ("time_constant", "response"),
                                         ("time_constant", "outcome")])
def test_rebinding_valid_digest_is_insufficient(tmp_path, name, other):
    reg = subset(tmp_path, *CASES)
    row = dossier(reg)
    index = tuple(CASES).index(name)
    row["input_measurements"][index].update(sample_id=other, source_sha256=reg.resolve(other).source_sha256)
    with pytest.raises(ValueError):
        review(tmp_path, reg, row)


@pytest.mark.parametrize("fault", ["identity", "shared_original", "shared_export", "preparation", "reuse",
                                   "age", "roster", "origin", "invalid_split", "new_target"])
def test_sources_and_preparation(tmp_path, fault):
    animals, samples = register(tmp_path)
    if fault.startswith("shared"):
        key = "original_sha256" if fault == "shared_original" else "source_sha256"
        samples[4][key] = samples[3][key].upper()
        with pytest.raises(ValueError, match="duplicate source"):
            files(tmp_path, animals, samples)
        return
    if fault == "identity":
        samples[1]["identity_status"] = "uncertain"
    if fault == "preparation":
        for s in samples:
            s["preparation"] = "terminal_slice"
        samples[3]["preparation"] = "in_vivo"
    reg = files(tmp_path, animals, samples)
    row = dossier(reg)
    if fault == "preparation":
        row["preparation"] = "terminal_slice"
    if fault == "reuse":
        row["input_measurements"].append(dict(row["input_measurements"][0], sample_id="PASS"))
    if fault == "roster":
        row["holdout_animal_ids"] = ["ALIAS-A"]
    if fault == "age":
        row["training_subjects"][0].update(age=0, age_unit="months")
    if fault == "origin":
        row["input_measurements"][0]["source_sha256"] = token("made_up")
    if fault == "invalid_split":
        row["training_subjects"][0].update(animal_id="alias-b")
    if fault == "new_target":
        row["input_measurements"][0]["measurement"] = "isi_cv"
    with pytest.raises(ValueError):
        review(tmp_path, reg, row)


def test_passive_alias_is_local_to_summary():
    channel = Channel("passive", ("tau", "input_resistance", "capacitance"), 50, sampling_rate_hz=2000)
    assert dict(channel.units) == {"tau": "ms", "input_resistance": "MOhm", "capacitance": "pF"}
    assert channel.pair == ("passive_intrinsic", None)
    with pytest.raises(ValueError):
        Channel("passive", ("time_constant",), 50, sampling_rate_hz=2000)
