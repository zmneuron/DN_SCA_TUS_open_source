"""Only synthetic studies. Keep algorithm and evaluation identities disjoint before opening."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from dn_sca_tus.full_network import load_subtype_intake
from dn_sca_tus.full_network.cohort import (Prediction, Registry, Sample, freeze_holdout, unblind_holdout)
from dn_sca_tus.full_network.conditional import (
    ACCESS, ALGORITHMS, PLAN, freeze_inputs, issue_inputs, prediction_response, seal_predictions,
)
from dn_sca_tus.full_network.measurements import SealedSpikeFiles
from scripts.research.audit_network_conditional import fixture, digest
from scripts.research.audit_subtype_intake import fixture as subtype


def track_reads(monkeypatch, protected):
    log = []
    prior_path,prior_fd = Path.open,os.open
    def monitor_path(p,*args,**kwargs):
        if p in protected:
            log.append(p)
        return prior_path(p,*args,**kwargs)
    def monitor_fd(p,*args,**kwargs):
        if Path(p) in protected:
            log.append(Path(p))
        return prior_fd(p,*args,**kwargs)
    monkeypatch.setattr(Path,"open",monitor_path)
    monkeypatch.setattr(os,"open",monitor_fd)
    return log


@pytest.mark.parametrize("role",[*ALGORITHMS,"detector_sha256"])
@pytest.mark.parametrize("origin",["source_sha256","original_sha256"])
@pytest.mark.parametrize("sample_id",["source-0-5","source-2-5","source-1-0","source-3-4"])
def test_conditional_role_reuse_never_reaches_ledger(tmp_path,monkeypatch,role,origin,sample_id):
    reg,opts,kw,files,_,_ = fixture(tmp_path)
    held = getattr(reg.resolve(sample_id),origin).upper()
    calls = track_reads(monkeypatch,set(files.values())|set(opts["outcome_files"].values()))
    if role=="detector_sha256":
        opts["measurement_policy"] = replace(opts["measurement_policy"],detector_sha256=held)
    else:
        opts[role] = held
    with pytest.raises(ValueError,match="holdout"):
        freeze_inputs(reg,**kw,**opts)
    assert not calls and not kw["ledger"].exists() and not (kw["custody"].location/PLAN).exists()


def test_matching_preprocessor_can_still_be_a_held_original(tmp_path):
    reg,opts,kw,*_ = fixture(tmp_path)
    selected = reg.resolve("source-2-5")
    revised = reg.cohort.register([replace(s,original_sha256=opts["preprocessing_sha256"])
                                   if s==selected else s for s in reg.samples])
    with pytest.raises(ValueError,match="holdout"):
        freeze_inputs(revised,**kw,**opts)


def ordinary(opts):
    return dict(split="held_out",uses=(),measurement_policy=opts["measurement_policy"],
        endpoints=opts["measurement_policy"].endpoints(("firing_rate_hz",)),
        model_sha256=opts["model_sha256"],preprocessing_sha256=opts["preprocessing_sha256"],
        sealed_files=SealedSpikeFiles(opts["outcome_files"]),
        predictions=[Prediction("BLIND-"+str(i),"firing_rate_hz",0.) for i in (0,1)])


@pytest.mark.parametrize("role",["model_sha256","preprocessing_sha256","detector_sha256"])
@pytest.mark.parametrize("sample_id",["source-0-5","source-2-5"])
@pytest.mark.parametrize("origin",["source_sha256","original_sha256"])
def test_direct_freeze_protects_both_splits(tmp_path,role,sample_id,origin):
    reg,opts,kw,*_ = fixture(tmp_path)
    opts = ordinary(opts)
    forbidden = getattr(reg.resolve(sample_id),origin)
    if role=="detector_sha256":
        opts["measurement_policy"]=replace(opts["measurement_policy"],detector_sha256=forbidden)
    else:
        opts[role] = forbidden
    with pytest.raises(ValueError,match="holdout"):
        freeze_holdout(reg,**kw,**opts)
    assert not kw["ledger"].exists()


@pytest.mark.parametrize("origin",["source_sha256","original_sha256"])
def test_disease_dossier_cannot_name_held_record_as_origin(tmp_path,origin):
    reg,record = subtype()
    held = Sample("reserved","sim-reserve","spontaneous","synthetic",digest("out"),"confirmed",
                  original_sha256=digest("original-out"))
    reg = reg.cohort.register([*reg.samples,held])
    record.update(registry_sha256=reg.sha256,source_sha256=getattr(held,origin).upper())
    path = tmp_path/"intake.json"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError,match="holdout"):
        load_subtype_intake(path,registry=reg)


def predictions(packet):
    return {token:{"firing_rate_hz":0.} for token in packet["rows"]}


@pytest.mark.parametrize("key",ALGORITHMS)
def test_predictor_does_not_open_a_file_even_when_an_artifact_is_misplaced(tmp_path,monkeypatch,key):
    reg,opts,kw,files,_,_ = fixture(tmp_path)
    plan = freeze_inputs(reg,**kw,**opts)
    packet = issue_inputs(reg,**kw,plan_sha256=plan,files=files)
    wrong = {role:tmp_path/"algorithms"/role.removesuffix("_sha256") for role in ALGORITHMS}
    wrong[key] = opts["outcome_files"]["source-2-5"]
    calls = track_reads(monkeypatch,set(wrong.values()))
    with pytest.raises(ValueError):
        prediction_response(packet,predictions(packet),artifacts=wrong)
    assert calls==[]


def encoded(folder):
    return {role:(folder/"algorithms"/role.removesuffix("_sha256")).read_bytes() for role in ALGORITHMS}


@pytest.mark.parametrize("key",ALGORITHMS)
def test_anonymous_algorithm_bytes_locked(tmp_path,key):
    reg,opts,kw,files,_,_ = fixture(tmp_path)
    approved = encoded(tmp_path)
    plan = freeze_inputs(reg,**kw,**opts)
    packet = issue_inputs(reg,**kw,plan_sha256=plan,files=files)
    good = prediction_response(packet,predictions(packet),artifacts=approved)
    assert good["artifacts"][key]==sha256(approved[key]).hexdigest()
    for altered in (approved[key]+b" ",bytearray(approved[key]),Path("not-approved"),None):
        with pytest.raises(ValueError):
            prediction_response(packet,predictions(packet),artifacts={**approved,key:altered})


@pytest.mark.parametrize("position",["export","submission","unblind","direct_unblind"])
def test_previous_plan_conflict_detected_before_next_access(tmp_path,monkeypatch,position):
    # Emulate an already sealed old plan without altering its ledger or opening any outcomes.
    reg,opts,kw,files,_,outcomes = fixture(tmp_path)
    opts["parameters_sha256"]=reg.resolve("source-2-5").source_sha256
    with monkeypatch.context() as legacy:
        legacy.setattr(Registry,"exclude_holdout_payloads",lambda *args:None,raising=False)
        if position=="direct_unblind":
            args = ordinary(opts)
            args["model_sha256"]=opts["parameters_sha256"]
            keys = {split:freeze_holdout(reg,**kw,**{
                      **args,"split":split,"predictions":[Prediction("BLIND-"+str(i),"firing_rate_hz",0.)
                          for i in indices]}) for split,indices in (("held_out",(0,1)),("final_confirmatory",(2,3)))}
        else:
            plan = freeze_inputs(reg,**kw,**opts)
            if position!="export":
                packet = issue_inputs(reg,**kw,plan_sha256=plan,files=files)
                # A response representing a legacy envelope. Never read a protected file as algorithm bytes.
                from dn_sca_tus.full_network.cohort import _sha
                reply = dict(schema="conditional-response/2",packet_sha256=_sha(packet),
                            input_verification=packet["input_verification"],seed=packet["seed"],
                            artifacts=packet["artifacts"],predictions=predictions(packet))
                if position=="unblind":
                    keys = seal_predictions(reg,**kw,plan_sha256=plan,response=reply)
    opened = track_reads(monkeypatch,set(files.values())|set(opts["outcome_files"].values()))
    with pytest.raises(ValueError,match="holdout"):
        if position=="export":
            issue_inputs(reg,**kw,plan_sha256=plan,files=files)
        elif position=="submission":
            seal_predictions(reg,**kw,plan_sha256=plan,response=reply)
        else:
            unblind_holdout(reg,**kw,split="held_out",outcomes=outcomes["held_out"],freeze_sha256=keys["held_out"])
    assert not opened
    if position=="export":
        assert not (kw["custody"].location/ACCESS).exists()
    elif position=="submission":
        assert not (kw["custody"].location/"inputs.submitted.json").exists()
    else:
        assert not (kw["ledger"]/"held_out.opened.json").exists()

@pytest.mark.parametrize("origin",["source_sha256","original_sha256"])
def test_acquisition_filter_cannot_reference_other_split_payload(tmp_path,origin):
    from dn_sca_tus.full_network.clamp import preprocessing_bytes
    from scripts.research.audit_network_clamp import fixture as clamp_fixture
    r,opts,kw,*_ = clamp_fixture(tmp_path)
    first,second = opts["clamp_rules"]
    key = getattr(r.resolve("fixture-2-2"),origin)
    opts["clamp_rules"] = (replace(first,acquisition_filter_sha256=key),second)
    content = preprocessing_bytes(opts["channels"],opts["clamp_rules"])
    opts["preprocessing_sha256"] = sha256(content).hexdigest()
    with pytest.raises(ValueError,match="holdout"):
        freeze_inputs(r,**kw,**opts)
    assert not kw["ledger"].exists()


def test_training_hash_does_not_implicate_other_records():
    registry,_ = subtype()
    held = Sample("held","sim-reserve","spontaneous","synthetic",digest("observations"),"confirmed")
    both = registry.cohort.register([*registry.samples,held])
    both.exclude_holdout_payloads(registry.samples[0].source_sha256)
    with pytest.raises(ValueError,match="holdout"):
        both.exclude_holdout_payloads(held.source_sha256)

@pytest.mark.parametrize("split",["train","pilot","calibration","internal_validation"])
@pytest.mark.parametrize("identity",["source_sha256","original_sha256"])
def test_prospective_tus_sources_cannot_become_algorithm_inputs(tmp_path,split,identity):
    from dn_sca_tus.full_network.cohort import Animal,Cohort
    reg,opts,kw,*_ = fixture(tmp_path)
    owner = Animal("extra","litter-extra",split,"D_TUS","synthetic")
    sample = Sample("additional-treatment","extra","spontaneous","synthetic",digest("treated"),
                    "confirmed",original_sha256=digest("original-treated"))
    ext = Cohort((*reg.cohort.animals,owner)).register([*reg.samples,sample])
    action = {"train":"fit","pilot":"pilot","internal_validation":"select","calibration":"calibrate"}[split]
    with pytest.raises(ValueError,match="D_TUS"):
        ext.authorize(action,[sample.sample_id])
    opts["parameters_sha256"] = getattr(sample,identity).upper()
    with pytest.raises(ValueError,match="D_TUS"):
        freeze_inputs(ext,**kw,**opts)
    assert not kw["ledger"].exists()


@pytest.mark.parametrize("with_current",[True,False])
def test_version_preflight_does_not_consume_measurement_access(tmp_path,monkeypatch,with_current):
    from dn_sca_tus.full_network import clamp
    if with_current:
        from scripts.research.audit_network_clamp import fixture as current_fixture
        r,opts,kw,_,_ = current_fixture(tmp_path)
    else:
        r,opts,kw,*_ = fixture(tmp_path)
    plan = freeze_inputs(r,**kw,**opts)
    requests = dict(**kw,plan_sha256=plan,files=opts["feature_files"],clamp_files=opts.get("clamp_files"))
    roles = ["feature_files","outcome_files","clamp_files"]
    reads = track_reads(monkeypatch,{p for role in roles for p in opts.get(role,{}).values()})
    root = kw["custody"].location
    with monkeypatch.context() as changed:
        changed.setattr(clamp,"_source_files",lambda:{"conditional.py":digest("changed")})
        with pytest.raises(ValueError,match="preprocessing artifact"):
            issue_inputs(r,**requests)
    assert not reads and not (root/ACCESS).exists() and not (root/"inputs.failed.json").exists()
    assert issue_inputs(r,**requests)["rows"]
    assert reads and set(reads).isdisjoint(opts["outcome_files"].values())
    with pytest.raises(ValueError,match="attempted"):
        issue_inputs(r,**requests)
