"""Only synthetic metadata and dimensionless fixtures, never animal measurements."""
from dataclasses import replace
import hashlib
import json

import pytest

from dn_sca_tus.full_network.body import BodyTraceRecord
from dn_sca_tus.full_network.cohort import (
    SPLITS, Animal, Cohort, DevelopmentUse, Endpoint, Outcome, Prediction,
    Sample, freeze_holdout, unblind_holdout,
)


def sha(name):
    return hashlib.sha256(name.encode()).hexdigest()


def sample(name, owner="SYN-A", **changes):
    item = Sample(name, owner, "ephys", "terminal_slice", sha(name), "confirmed")
    return replace(item, **changes)


A = Animal("SYN-A", "L1", "train", "H_sham", "B1", ("SYN-X",))
B = Animal("SYN-B", "L2", "held_out", "D_TUS", "B1", ("SYN-Y",))
C = Animal("SYN-C", "L2", "held_out", "D_sham", "B2")
D = Animal("SYN-D", "L3", "held_out", "H_sham", "B1")
E = Animal("SYN-E", "L4", "held_out", "H_TUS", "B2")
F = Animal("SYN-F", "L5", "held_out", "H_sham", "B2")
COHORT = Cohort((A, B, C, D, E, F))
ENDPOINT = Endpoint("score", "ephys", "terminal_slice", "1")
PRED = tuple(Prediction(a.animal_id, "score", 0.) for a in (B, C, D, E, F))
REGISTRY = COHORT.register((
    sample("a", "SYN-X"), sample("b", "SYN-Y"), sample("b2", "SYN-B"),
    sample("b3", "SYN-B"), sample("c", "SYN-C"), sample("d", "SYN-D"),
    sample("e", "SYN-E", identity_status="uncertain"),
    sample("f", "SYN-F", preparation="in_vivo"),
))


def freeze(folder, registry=REGISTRY, **changes):
    args = dict(ledger=folder, split="held_out", endpoints=(ENDPOINT,), predictions=PRED,
                uses=(DevelopmentUse("fit", ("a",)), DevelopmentUse("preprocess", ("a",))),
                model_sha256=sha("model"), preprocessing_sha256=sha("standardization"))
    return freeze_holdout(registry, **{**args, **changes})


def reveal(folder, digest, outcomes=(), registry=REGISTRY):
    return unblind_holdout(registry, ledger=folder, split="held_out",
                           freeze_sha256=digest, outcomes=outcomes)


@pytest.mark.parametrize("bad", [
    replace(B, animal_id="syn-a "), replace(B, aliases=(" ＳＹＮ-X ",)),
    replace(B, aliases=("syn-b",)), replace(B, litter_id=" l1 "),
    replace(B, litter_id="unknown"), replace(B, batch_id=" "),
    replace(B, split="test"), replace(B, condition="U"), replace(B, animal_id=""),
])
def test_registry_refuses_ambiguous_or_unknown_assignments(bad):
    with pytest.raises(ValueError):
        Cohort((A, bad))


def test_pending_evidence_and_no_self_upgrade(tmp_path):
    with pytest.raises(ValueError, match="evidence"):
        Cohort((A,), evidence_label="animal-confirmatory")
    pending = Cohort((), "pending")
    assert pending.balance()["held_out"]["n_animals"] == 0
    with pytest.raises(ValueError, match="waiting"):
        freeze(tmp_path, registry=pending.register(()))
    with pytest.raises(ValueError, match="evidence"):
        COHORT.register((sample("a", evidence_label="animal"),))
    with pytest.raises(ValueError, match="relabelled"):
        Cohort((A,), "animal").register((sample("a", evidence_label="animal", preparation="synthetic"),))


def test_one_crosswalk_routes_body_and_other_modalities_without_mutating_rows():
    body = BodyTraceRecord("SYN-X", 0., "LF", 1., 1., 1)
    assert COHORT.partition([body])["train"][0].animal_id == "SYN-A"
    assert body.animal_id == "SYN-X"
    other = {"mouse_id": "syn-X", "split": "train", "evidence_label": "synthetic"}
    assert COHORT.partition([other], key="mouse_id")["train"][0]["mouse_id"] == "SYN-A"
    assert other["mouse_id"] == "syn-X"
    assert COHORT["SYN-X"] == COHORT.split_for("SYN-A") == "train"
    assert COHORT.animal_splits()["SYN-Y"] == "held_out"
    assert COHORT.require("SYN-Y", split="held_out", condition="D_TUS") == "SYN-B"
    assert REGISTRY.resolve("b").animal_id == "SYN-B"
    with pytest.raises(ValueError, match="unregistered"):
        COHORT.resolve("SYN-MISSING")


@pytest.mark.parametrize("extra", [
    {"mouse_id": "SYN-B"}, {"condition": "H_TUS"}, {"split": "pilot"},
    {"litter_id": None}, {"batch_id": "B2"}, {"evidence_label": "animal"},
])
def test_rows_cannot_reassign_metadata(extra):
    with pytest.raises(ValueError, match="conflict"):
        COHORT.partition([{"animal_id": "SYN-X", **extra}])


@pytest.mark.parametrize("other", [
    sample(" A ", "SYN-B"), sample("z", "SYN-B", source_sha256=sha("a").upper()),
    sample("z", source_sha256="not-a-hash"), sample("z", identity_status="unspecified"),
    sample("z", preparation="other"), sample("z", "SYN-MISSING"),
])
def test_duplicate_or_invalid_samples_are_refused_across_modalities(other):
    with pytest.raises(ValueError):
        COHORT.register((sample("a"), replace(other, modality="video")))


@pytest.mark.parametrize("action,required", [
    ("pilot", "pilot"), ("fit", "train"), ("preprocess", "train"),
    ("calibrate", "calibration"), ("select", "internal_validation"),
])
def test_use_matrix_and_u_blindness(action, required):
    for split in SPLITS:
        roster = Cohort((replace(A, split=split),))
        if split == required:
            assert roster.authorize(action, ("SYN-X",)) == ("SYN-A",)
        else:
            with pytest.raises(ValueError, match="forbidden"):
                roster.authorize(action, ("SYN-X",))
    with pytest.raises(ValueError, match="D_TUS"):
        Cohort((replace(A, split=required, condition="D_TUS"),)).authorize(action, ("SYN-X",))


def test_unknown_identity_and_preparation_are_kept_but_not_fit():
    registry = COHORT.register((
        sample("a"), sample("b", identity_status="pending"),
        sample("c", preparation="in_vivo"), sample("d", preparation="pending"),
    ))
    assert len(registry.samples) == 4
    for ids in (("b",), ("a", "c"), ("d",), ("a", "a"), ()):
        with pytest.raises(ValueError):
            registry.authorize("fit", ids)


@pytest.mark.parametrize("change", [
    {"split": "train"}, {"predictions": PRED[:-1]},
    {"predictions": PRED + (Prediction("SYN-Y", "score", 1.),)},
    {"predictions": PRED + (Prediction("SYN-A", "score", 1.),)},
    {"predictions": (replace(PRED[0], value=float("nan")),) + PRED[1:]},
    {"endpoints": (ENDPOINT, ENDPOINT)}, {"endpoints": ()},
    {"uses": (DevelopmentUse("preprocess", ("b",)),)},
    {"uses": (DevelopmentUse("fit", ("a",)),) * 2},
    {"preprocessing_sha256": "missing"}, {"model_sha256": "missing"},
])
def test_freeze_requires_complete_predictions_and_valid_lineage(tmp_path, change):
    with pytest.raises(ValueError):
        freeze(tmp_path, **change)
    assert not list(tmp_path.iterdir())


def test_mouse_mae_not_cell_mae_missing_denominators_and_zero(tmp_path):
    digest = freeze(tmp_path)
    result = reveal(tmp_path, digest, (
        Outcome("b", "score", 0.), Outcome("b2", "score", 2.), Outcome("b3", "score", 30.),
        Outcome("c", "score", 0.), Outcome("d", "score", status="silent"),
        Outcome("e", "score", 9.),
    ))
    score = result["endpoints"]["score"]
    assert not result["biological_validation"] and not result["animal_confirmatory"]
    assert score["n_registered"] == 5 and score["n_estimable"] == 2 and score["n_missing"] == 3
    assert score["mae"] == 1.  # (median(0, 2, 30) + 0) / 2, never a pooled sample mean
    assert score["by_condition"]["H_sham"]["mae"] is None
    assert score["by_condition"]["H_TUS"]["mae"] is None
    assert [r["observed"] for r in score["animals"]] == [2., 0., None, None, None]
    assert [r["missing_reasons"] for r in score["animals"]][2:] == [
        {"silent": 1}, {"identity_uncertain": 1}, {"no_registered_sample": 1},
    ]
    assert result["registered_balance"]["batch_adjusted_identifiable"]
    assert score["estimable_balance"]["status"] == "missing_conditions"
    assert json.loads((tmp_path / "held_out.scores.json").read_text()) == result


def test_multiple_endpoints_one_unblinding_and_all_missing(tmp_path):
    second = Endpoint("other", "ephys", "in_vivo", "1")
    digest = freeze(tmp_path, endpoints=(ENDPOINT, second),
                    predictions=PRED + tuple(replace(p, endpoint="other") for p in PRED))
    scores = reveal(tmp_path, digest, (Outcome("f", "other", 0.25),))["endpoints"]
    assert scores["other"]["mae"] == 0.25
    assert scores["score"]["n_estimable"] == 0 and scores["score"]["mae"] is None


def test_recheck_batch_rank_after_missingness(tmp_path):
    data = COHORT.register(tuple(sample(a.animal_id, a.animal_id) for a in (B, C, D, E, F)))
    digest = freeze(tmp_path, registry=data, uses=())
    measured = tuple(Outcome(a.animal_id, "score", 1.) for a in (B, C, D, E))
    result = reveal(tmp_path, digest, measured, registry=data)
    assert result["registered_balance"]["status"] == "connected"
    balance = result["endpoints"]["score"]["estimable_balance"]
    assert balance["status"] == "batch_confounded"
    assert not balance["batch_adjusted_identifiable"] and not balance["missing_conditions"]


def test_freeze_tamper_or_registry_switch_stops_before_access(tmp_path):
    calls = []

    def load():
        calls.append(True)
        yield Outcome("b", "score", 0.)

    digest = freeze(tmp_path)
    with pytest.raises(ValueError, match="already exists"):
        freeze(tmp_path, model_sha256=sha("refit"))
    changed = COHORT.register((sample("new"),))
    with pytest.raises(ValueError, match="registry"):
        reveal(tmp_path, digest, load(), registry=changed)
    with pytest.raises(ValueError, match="digest"):
        reveal(tmp_path, sha("wrong"), load())
    path = tmp_path / "held_out.freeze.json"
    path.write_bytes(path.read_bytes().replace(b'"SYN-B":0.0', b'"SYN-B":1.0'))
    with pytest.raises(ValueError, match="digest"):
        reveal(tmp_path, digest, load())
    assert not calls and not (tmp_path / "held_out.opened.json").exists()


@pytest.mark.parametrize("bad", [
    (Outcome("f", "score", 2.),), (Outcome("b", "wrong", 1.),),
    (Outcome("a", "score", 2.),), (Outcome("b", "score", float("inf")),),
    (Outcome("b", "score", 1.), Outcome("B", "score", 0.)),
    (Outcome("b", "score", 0., "failed"),), (Outcome("b", "score", True),),
])
def test_failed_access_still_spends_holdout(tmp_path, bad):
    digest = freeze(tmp_path)
    with pytest.raises(ValueError):
        reveal(tmp_path, digest, bad)
    assert (tmp_path / "held_out.failed.json").exists()
    with pytest.raises(ValueError, match="already exists"):
        reveal(tmp_path, digest)


def test_distinct_holdouts_must_be_precommitted(tmp_path):
    final = Animal("SYN-G", "L6", "final_confirmatory", "D_TUS", "B3")
    registry = Cohort(COHORT.animals + (final,)).register(REGISTRY.samples)
    held = freeze(tmp_path, registry)
    args = dict(split="final_confirmatory", predictions=(Prediction("SYN-G", "score", 2.),))
    digest = freeze(tmp_path, registry, **args)
    reveal(tmp_path, held, (Outcome("b","score",0.),), registry=registry)
    with pytest.raises(ValueError, match="after unblinding"):
        freeze(tmp_path, registry, **args)
    final_score = unblind_holdout(registry, ledger=tmp_path, split="final_confirmatory",
                                  freeze_sha256=digest, outcomes=())
    assert final_score["endpoints"]["score"]["n_registered"] == 1
    assert not final_score["animal_confirmatory"]


def test_one_registry_across_holdout_and_final_confirmatory(tmp_path):
    switched = Cohort(COHORT.animals + (
        Animal("SYN-G", "L6", "final_confirmatory", "D_TUS", "B3"),
    )).register(REGISTRY.samples)
    freeze(tmp_path)
    with pytest.raises(ValueError, match="ledger registry mismatch"):
        freeze(tmp_path, switched, split="final_confirmatory", predictions=(Prediction("SYN-G","score",0.),))
    assert not (tmp_path / "final_confirmatory.freeze.json").exists()


def test_ledger_cannot_open_if_custody_pin_missing_or_locked(tmp_path):
    digest = freeze(tmp_path)
    lock = tmp_path / ".cohort-lock"
    lock.mkdir()
    with pytest.raises(ValueError, match="busy"):
        reveal(tmp_path, digest)
    lock.rmdir()
    (tmp_path / "registry.json").unlink()
    with pytest.raises(ValueError, match="registry mismatch"):
        reveal(tmp_path, digest)
    assert not (tmp_path / "held_out.opened.json").exists()
