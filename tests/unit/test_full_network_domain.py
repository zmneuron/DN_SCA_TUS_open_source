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

@pytest.mark.parametrize("origin", ["source_sha256", "original_sha256"])
@pytest.mark.parametrize("train,test", [("in_vivo", "terminal_slice"), ("terminal_slice", "in_vivo")])
@pytest.mark.parametrize("route,role", [
    ("ordinary","model_sha256"), ("ordinary","preprocessing_sha256"), ("ordinary","detector_sha256"),
    ("conditional","code_sha256"), ("conditional","parameters_sha256"), ("conditional","detector_sha256"),
    ("conditional","model_sha256"), ("conditional","preprocessing_sha256")])
def test_cross_preparation_cannot_masquerade_as_algorithm(tmp_path, origin, train, test, route, role):
    r, opt, kw, *_ = study(tmp_path, train, test, "spontaneous")
    opt["uses"] = ()
    # Keep preprocessing's own identity parseable by changing the registered source, not its bytes.
    key = opt["measurement_policy"].detector_sha256 if role == "detector_sha256" else opt[role]
    r = r.cohort.register(replace(s, **{origin:key.upper()}) if s.sample_id=="dev" else s
                          for s in r.samples)
    other = replace(r.resolve("dev"), preparation=test, sample_id="honest", modality="fi_response",
                    source_sha256=digest("honest"), original_sha256=digest("honest-raw"))
    r = r.cohort.register((*r.samples, other))
    opt["uses"] = (DevelopmentUse("fit", ("honest",)),)
    with pytest.raises(ValueError, match="preparation"):
        if route == "ordinary":
            direct(r,opt,kw)
        else:
            freeze_inputs(r, **opt, **kw)
    assert not kw["ledger"].exists() and not kw["custody"].location.exists()


@pytest.mark.parametrize("origin", ["source_sha256", "original_sha256"])
def test_cross_preparation_filter_cannot_be_hidden(tmp_path, origin):
    from scripts.research.audit_network_clamp import fixture as clamp
    r, opt, kw, *_ = clamp(tmp_path)
    source = opt["clamp_rules"][1].acquisition_filter_sha256
    sample = Sample("dev", "train", "synaptic_current", "in_vivo", digest("acquisition"), "confirmed",
                    component="IPSC", original_sha256=digest("source"))
    x = Cohort((*r.cohort.animals, Animal("train", "train-litter", "train", "D_sham", "lab")))
    reg = x.register([*r.samples, replace(sample, **{origin:source})])
    with pytest.raises(ValueError, match="preparation"):
        freeze_inputs(reg, **opt, **kw)
    assert not kw["ledger"].exists()


@pytest.mark.parametrize("declared", [True, False])
@pytest.mark.parametrize("conditional", [True, False])
def test_matched_source_overlap_needs_an_explicit_use_and_a_receipt(tmp_path, declared, conditional):
    r, opt, kw, files, art, out = study(tmp_path, "synthetic", "synthetic", "spontaneous")
    role = "parameters_sha256" if conditional else "model_sha256"
    r = r.cohort.register(replace(s, original_sha256=opt[role]) if s.sample_id=="dev" else s
                          for s in r.samples)
    if not declared:
        opt["uses"] = ()
        with pytest.raises(ValueError, match="undeclared"):
            if conditional:
                freeze_inputs(r, **opt, **kw)
            else:
                direct(r, opt, kw)
        return
    opt["uses"] += (DevelopmentUse("preprocess", ("dev",)),)
    if conditional:
        key = freeze_inputs(r, **opt, **kw)
        packet = issue_inputs(r, **kw, plan_sha256=key, files=files)
        keys = seal_predictions(r, **kw, plan_sha256=key, response=execute(packet, art))
    else:
        keys = direct(r,opt,kw)
    for split in ("held_out", "final_confirmatory"):
        score = unblind_holdout(r, **kw, split=split, freeze_sha256=keys[split], outcomes=out[split])
        assert score["declared_ephys_development_samples"] == 1
        assert score["algorithm_overlap_with_declared_samples"] == 1
        assert score["preparation_check"] == "matched_declared_ephys_only"
        assert not score["algorithm_execution_verified"]


@pytest.mark.parametrize("where", ["issue", "submit", "sealed", "direct"])
def test_migrated_algorithm_roles_do_not_get_next_permit(tmp_path, where, monkeypatch):
    r, opt, kw, files, art, out = study(tmp_path, "in_vivo", "synthetic", "spontaneous")
    role = "model_sha256" if where == "direct" else "parameters_sha256"
    r = r.cohort.register(replace(s, original_sha256=opt[role]) if s.sample_id=="dev" else s
                          for s in r.samples)
    opt["uses"] = ()
    with monkeypatch.context() as previous:
        previous.setattr(SpikePolicy, "development_algorithm_matches", lambda *args:0, raising=False)
        if where=="direct":
            keys = direct(r,opt,kw)
        else:
            plan = freeze_inputs(r, **kw, **opt)
            if where != "issue":
                packet = issue_inputs(r, **kw, plan_sha256=plan, files=files)
                response = execute(packet, art)
                if where == "sealed":
                    keys = seal_predictions(r, **kw, plan_sha256=plan, response=response)
    with pytest.raises(ValueError, match="preparation"):
        if where == "issue":
            issue_inputs(r, **kw, plan_sha256=plan, files=files)
        elif where == "submit":
            seal_predictions(r, **kw, plan_sha256=plan, response=response)
        else:
            unblind_holdout(r, **kw, split="held_out", freeze_sha256=keys["held_out"], outcomes=out["held_out"])
    root = kw["custody"].location
    if where == "issue":
        assert not (root/ACCESS).exists()
    if where == "submit":
        assert not (root/"inputs.submitted.json").exists()
    assert not (kw["ledger"]/"held_out.opened.json").exists()


def test_free_synthetic_outcomes_explicitly_unchecked(tmp_path):
    from dn_sca_tus.full_network.cohort import Endpoint, Outcome
    reg = Cohort((Animal("t","first","train","D_sham","lab"),
                  Animal("r","last","held_out","D_sham","lab"))).register((
        Sample("fit", "t", "spontaneous", "in_vivo", digest("t"), "confirmed"),
        Sample("end", "r", "spontaneous", "terminal_slice", digest("r"), "confirmed")))
    settings = dict(ledger=tmp_path/"synthetic",split="held_out")
    code = freeze_holdout(reg, **settings, endpoints=[Endpoint("rate","spontaneous","terminal_slice","Hz")],
        predictions=[Prediction("r","rate",0.)], uses=(DevelopmentUse("fit",("fit",)),),
        model_sha256=digest("free"), preprocessing_sha256=digest("unchecked"))
    score = unblind_holdout(reg, **settings, freeze_sha256=code, outcomes=[Outcome("end","rate",0.)])
    assert score["declared_ephys_development_samples"] is None
    assert score["algorithm_overlap_with_declared_samples"] is None
    assert score["preparation_check"] == "no_measurement_policy_unchecked"
    assert not score["biological_validation"]
