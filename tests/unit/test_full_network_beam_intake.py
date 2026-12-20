"""Synthetic masked-form boundaries, roster gates, corruption and temporal replay."""
from dataclasses import fields, replace
import json
import os
from pathlib import Path

import pytest

from dn_sca_tus.full_network import beam_intake as intake
from dn_sca_tus.full_network.beam import BeamPolicy, read_schedule
from dn_sca_tus.full_network.cohort import Cohort, _sha
from scripts.research.audit_network_observer import TEMPLATES, complete, prepare, retain


def test_blank_forms_are_not_observations(tmp_path):
    assert read_schedule(TEMPLATES/"beam_schedule.csv") == ()
    def template(name):
        return json.loads((TEMPLATES/("beam."+name+".template.json")).read_bytes())
    settings = template("policy")
    assert set(settings) == {f.name for f in fields(BeamPolicy)}
    assert set(settings.values()) == {None}
    with pytest.raises(ValueError):
        intake.read_policy(TEMPLATES/"beam.policy.template.json")
    group, args, _ = prepare(tmp_path)
    assembly = intake.assemble_forms(group, **args)
    private = json.loads(next(iter(assembly.documents.values())))
    observer = json.loads(next(iter(args["form_files"].values())).read_bytes())
    link = json.loads(args["crosswalk"].content)
    for name, raw in (("observer",observer),("trial",private),("crosswalk",link)):
        empty = template(name)
        assert empty.keys() == raw.keys() and empty["schema"] == raw["schema"]
        for k, value in empty.items():
            if isinstance(value, list):
                assert len(value) == 1 and value[0].keys() == raw[k][0].keys()
                assert all(v is None or v == [] for v in value[0].values())
            elif k != "schema":
                assert value is None
    assert set(observer) == intake.FORM
    assert set(observer["frames"][0]).isdisjoint(intake.FRAME_ID)
    assert not {"condition","phase","clock_id","original_sha256","intervention_start_s"} & observer.keys()


@pytest.mark.parametrize("shift",[37,20000])
def test_full_custodian_roundtrip_from_local_clips(tmp_path,shift):
    group, args, truth = prepare(tmp_path,shift=shift)
    out, report = complete(tmp_path,group,args)
    assert {k:json.loads(v) for k,v in out.documents.items()} == truth
    assert out.audit["n_forms"] == 6 and out.audit["assigned"] == 8
    assert not out.audit["scored"] and not out.audit["blinding_verified"]
    assert not report["generated"] and not report["blinding_verified"]
    assert report["trials"][0]["crossing_s"] == 4.
    assert report["trials"][0]["slip_events"] == 2
    assert report["trials"][0]["trajectory"]["LH"]["contact_fraction"] == .25
    assert report["animals"][0]["post"]["n_missing"] == 1


@pytest.mark.parametrize("fault",["duplicate","missing","noncanonical","old_version","tamper","lost_precision"])
def test_plan_and_policy_files(tmp_path,fault):
    _, args, _ = prepare(tmp_path)
    original = tmp_path/"plan.json"
    if fault in {"old_version","tamper","noncanonical"}:
        data = original.read_bytes()
        if fault == "old_version":
            data = data.replace(b"beam-plan/2",b"beam-plan/1")
        else:
            data += b" "
        path = tmp_path/"other.json"
        path.write_bytes(data)
        digest = args["plan_sha256"] if fault=="tamper" else retain(data).expected_sha256
        with pytest.raises(ValueError):
            intake.read_plan(path,digest)
        return
    raw = (tmp_path/"policy.json").read_text()
    if fault == "duplicate":
        raw = raw.replace("{",'{"pre_trials":2,',1)
    if fault == "lost_precision":
        raw = raw.replace('0.31,','0.3100000000000000001,')
    if fault == "missing":
        raw = "{}"
    bad = tmp_path/"new.json"
    bad.write_text(raw)
    with pytest.raises(ValueError):
        intake.read_policy(bad)


@pytest.mark.parametrize("fault",["repeat","clip","original","same","missing","unconfirmed","prelabel","clock",
    "new_link","extra_clip","invalid_code","origin","tamper","other_plan","assignment","bad_file","swap",
    "source","protected","state","mode"])
def test_no_unapproved_clip_reads(tmp_path,monkeypatch,fault):
    def edit(rows):
        a,b=rows[:2]
        if fault=="repeat": b["clip_code"]=a["clip_code"]
        if fault=="clip": b["clip_sha256"]=a["clip_sha256"]
        if fault=="original": b["original_sha256"]=a["original_sha256"]
        if fault=="same": a["original_sha256"]=b["clip_sha256"]
        if fault=="missing": rows.pop()
        if fault=="unconfirmed": b["identity_status"]="pending"
        if fault=="prelabel": b["status_reason"]="bad"
        if fault=="clock": a["sync_error_s"]=.02
        if fault=="new_link": rows.append(dict(a))
        if fault=="extra_clip": rows[3]["clip_code"]=a["clip_code"]
        if fault=="invalid_code": a["clip_code"]="revealing"
        if fault=="origin": a["clip_origin_s"]=-1
        if fault=="assignment": a["sample_id"]="absent"
    group, args, _ = prepare(tmp_path,change_links=edit)
    files = args["form_files"]
    x,y = list(files)[:2]
    if fault=="tamper": args["crosswalk"] = replace(args["crosswalk"],expected_sha256="0"*64)
    if fault=="other_plan": args["plan_sha256"]="0"*64
    if fault=="bad_file": files[y].write_bytes(files[y].read_bytes()+b" ")
    if fault=="swap": files[x],files[y]=files[y],files[x]
    if fault=="source":
        args["plan"]["source_sha256"]["beam_intake.py"]="0"*64
        args["plan_sha256"]=_sha(args["plan"])
    if fault=="protected": group=Cohort(tuple(replace(a,split="held_out") for a in group.animals))
    if fault=="state":
        group=Cohort(tuple(replace(a,condition="D_TUS") for a in group.animals),"animal")
        args["plan"]["action"]="pilot"
        args["plan_sha256"]=_sha(args["plan"])
    if fault=="mode": group=Cohort(group.animals,"public-neighbor")
    old=os.open
    touched=[]
    def track(path,*a,**kw):
        if Path(path) in files.values():
            touched.append(str(path))
        return old(path,*a,**kw)
    monkeypatch.setattr(os,"open",track)
    with pytest.raises(ValueError):
        intake.assemble_forms(group,**args)
    assert not touched


@pytest.mark.parametrize("fault",["id","clock","phase","unknown","support","span","frame","origin","blinded",
                                   "trial","clip","early","precision","slip","missing"])
def test_reinventoried_observer_content(tmp_path,fault):
    def edit(i,form):
        if i:
            return
        if fault=="id": form["animal_id"]="unknown"
        if fault=="clock": form["intervention_start_s"]=60
        if fault=="phase": form["phase"]="pre"
        if fault=="unknown": form["extra"]=None
        if fault=="support": form["steps"][0]["condition"]="H_sham"
        if fault=="span": form["intervals"][0]["ordinal"]=1
        if fault=="frame": form["frames"][0]["sample_id"]="forbidden"
        if fault=="origin": form["original_sha256"]="b"*64
        if fault=="blinded": form["blinded"]=False
        if fault=="trial": form["clip_code"]="0"*32
        if fault=="clip": form["clip_sha256"]="1"*64
        if fault=="early": form["release_s"]=-.01
        if fault=="precision": form["release_s"]=1e-17
        if fault=="slip": form["steps"][0]["slip_times_s"]="2.1"
        if fault=="missing": form["terminal"]="not_collected"
    group,args,_=prepare(tmp_path,change_form=edit)
    with pytest.raises(ValueError):
        intake.assemble_forms(group,**args)
