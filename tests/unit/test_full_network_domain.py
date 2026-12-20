"""Cross-preparation faults must stop before a study permit is spent. All cases synthetic."""
from dataclasses import replace

import pytest

from dn_sca_tus.full_network.cohort import (Animal, Cohort, DevelopmentUse, Prediction, Sample,
                                           freeze_holdout, unblind_holdout)
from dn_sca_tus.full_network.conditional import (ACCESS, freeze_inputs, issue_inputs, seal_predictions)
from dn_sca_tus.full_network.measurements import SealedSpikeFiles, SpikePolicy
from scripts.research.audit_network_conditional import digest, execute, fixture

EPHYS = ("spontaneous", "passive_intrinsic", "spike_threshold", "fi_response",
         "synaptic_current", "synaptic_events", "synaptic_summary")


def study(folder, training, testing, modality="passive_intrinsic", action="fit"):
    r, opts, kw, files, artifacts, outcomes = fixture(folder)
    owner = Animal("t", "tt", {"fit":"train", "preprocess":"train", "select":"internal_validation",
                               "calibrate":"calibration", "pilot":"pilot"}[action], "D_sham", "demo")
    component = "EPSC" if modality.startswith("synaptic") else None
    obs = Sample("dev", "t", modality, training, digest("demo-sample"), "confirmed", component=component)
    # Changing metadata alone is intentional. Incompatible preflight must never read these files.
    cohort = Cohort((*r.cohort.animals, owner))
    reg = cohort.register([*(replace(s, preparation=testing) for s in r.samples), obs])
    opts["measurement_policy"] = replace(opts["measurement_policy"], preparation=testing)
    opts["uses"] = (DevelopmentUse(action, ("dev",)),)
    return reg, opts, kw, files, artifacts, outcomes


def direct(reg, opts, kw):
    policy = opts["measurement_policy"]
    return {split:freeze_holdout(reg, **kw, split=split, uses=opts["uses"], measurement_policy=policy,
        endpoints=policy.endpoints(("firing_rate_hz",)), model_sha256=opts["model_sha256"],
        preprocessing_sha256=opts["preprocessing_sha256"], sealed_files=SealedSpikeFiles(opts["outcome_files"]),
        predictions=[Prediction("BLIND-"+str(i), "firing_rate_hz", 0.) for i in ids])
        for split, ids in (("held_out", (0,1)), ("final_confirmatory", (2,3)))}


@pytest.mark.parametrize("train,test", [("in_vivo", "terminal_slice"), ("terminal_slice", "in_vivo")])
@pytest.mark.parametrize("modality", EPHYS)
@pytest.mark.parametrize("conditional", [True, False])
def test_freeze_requires_same_preparation(tmp_path, train, test, modality, conditional):
    r, opt, kw, *_ = study(tmp_path, train, test, modality)
    with pytest.raises(ValueError, match="preparation"):
        if conditional:
            freeze_inputs(r, **opt, **kw)
        else:
            direct(r, opt, kw)
    assert not kw["ledger"].exists() and not kw["custody"].location.exists()


@pytest.mark.parametrize("action", ["pilot", "preprocess", "calibrate", "select"])
def test_nonfit_ephys_uses(tmp_path, action):
    r, opt, kw, *_ = study(tmp_path, "ex_vivo", "terminal_slice", action=action)
    with pytest.raises(ValueError, match="preparation"):
        freeze_inputs(r, **opt, **kw)


@pytest.mark.parametrize("mode", ["same", "not_used", "behavior"])
def test_admissible_inputs_still_seal_and_score(tmp_path, mode):
    r, opt, kw, files, art, out = study(tmp_path, {"same":"synthetic", "not_used":"in_vivo",
        "behavior":"behavior"}[mode], "synthetic", "beam_trial" if mode=="behavior" else "fi_response")
    if mode == "not_used":
        opt["uses"] = ()
    plan = freeze_inputs(r, **opt, **kw)
    packet = issue_inputs(r, **kw, plan_sha256=plan, files=files)
    response = execute(packet, art)
    keys = seal_predictions(r, **kw, plan_sha256=plan, response=response)
    for split in ("held_out", "final_confirmatory"):
        score = unblind_holdout(r, **kw, split=split, outcomes=out[split], freeze_sha256=keys[split])
        assert score["biological_validation"] is False
        assert score["declared_ephys_development_samples"] == int(mode == "same")
        assert score["training_acquisition_verified"] is False


@pytest.mark.parametrize("where", ["issue", "seal", "unblind", "direct"])
def test_recheck_unconsumed_legacy_paths(tmp_path, monkeypatch, where):
    r, opt, kw, files, art, out = study(tmp_path, "in_vivo", "synthetic")
    with monkeypatch.context() as previous:
        previous.setattr(SpikePolicy, "validate_development", lambda *args: 0, raising=False)
        if where == "direct":
            keys = direct(r, opt, kw)
        else:
            plan = freeze_inputs(r, **opt, **kw)
            if where != "issue":
                packet = issue_inputs(r, **kw, plan_sha256=plan, files=files)
                reply = execute(packet, art)
                if where == "unblind":
                    keys = seal_predictions(r, **kw, plan_sha256=plan, response=reply)
    with pytest.raises(ValueError, match="preparation"):
        if where == "issue":
            issue_inputs(r, **kw, plan_sha256=plan, files=files)
        elif where == "seal":
            seal_predictions(r, **kw, plan_sha256=plan, response=reply)
        else:
            unblind_holdout(r, **kw, split="held_out", outcomes=out["held_out"], freeze_sha256=keys["held_out"])
    root = kw["custody"].location
    if where == "issue":
        assert not (root/ACCESS).exists()
    if where == "seal":
        assert not (root/"inputs.submitted.json").exists()
    assert not (kw["ledger"]/"held_out.opened.json").exists()
