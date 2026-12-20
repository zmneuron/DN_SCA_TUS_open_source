"""External annotations are tested independently of neural predictions and clinical claims."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from dn_sca_tus.full_network.beam import TrialSlot, beam_plan, evaluate_beam, read_schedule
from dn_sca_tus.full_network.cohort import Animal, Cohort, _sha
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes
from dn_sca_tus.full_network.beam_trial import TERMINALS
from scripts.research.audit_network_beam import fixture, TABLE, policy
from scripts.research.network_artifacts import fresh


def evaluate(folder,**kw):
    reg,args=fixture(folder,**kw)
    return evaluate_beam(reg,**args)


def test_mouse_first_and_missingness(tmp_path):
    report=evaluate(tmp_path)
    assert report["n_registered"]==6 and len(report["trials"])==24
    assert {t["terminal"] for t in report["trials"]}==set(TERMINALS)
    assert not report["generated"] and not report["neural_prediction"]
    assert not report["biological_validation"] and report["verified_origin"] is None
    a,b,c=report["animals"][:3]
    assert a["pre"]["metrics"]["affected_fraction"]==.1
    assert a["pre"]["valid_steps"]==10 and b["pre"]["valid_steps"]==1
    assert b["pre"]["metrics"]["affected_fraction"]==1.
    assert b["pre"]["metrics"]["fall_given_start"]==1.
    assert b["pre"]["metrics"]["refusal_fraction"]==.5
    assert b["post"]["n_missing"]==2 and not b["post"]["n_observed"]
    assert b["post"]["affected_steps"] is None and not b["post"]["valid_steps"]
    assert all(v is None for v in b["post"]["metrics"].values())
    assert b["missing"]["affected_fraction"]=={"post":"no_observed_trials"}
    assert b["change"]["affected_fraction"] is None
    assert c["pre"]["metrics"]["affected_fraction"]==.5
    assert c["pre"]["affected_bounds"]==pytest.approx([1/3,2/3])
    assert c["post"]["metrics"]["affected_fraction"] is None
    assert c["post"]["metrics"]["judgeable_fraction"]==0.
    assert c["post"]["affected_bounds"]==[0.,1.]
    assert c["affected_change_bounds"]==pytest.approx([-2/3,2/3])
    assert c["change"]["affected_fraction"] is None
    g=report["by_condition"]["H_sham"]["metrics"]["affected_fraction"]
    assert g["pre"]["mean"]==.55 and g["pre"]["paired_mean"]==.1
    assert g["n_paired"]==1 and g["n_unpaired"]==1
    assert g["mean_paired_change"]==pytest.approx(1/3-.1)
    assert report["contrasts"]["H"]["affected_fraction"]["active_minus_sham_change"] is None
    assert set(report["by_condition"])=={"H_TUS","H_sham","D_TUS","D_sham"}
    json.dumps(report,allow_nan=False)


def test_time_translation_and_front_steps_do_not_change_hind_score(tmp_path):
    a=evaluate(fresh(tmp_path/"a"),table=TABLE[:1])
    b=evaluate(fresh(tmp_path/"b"),table=TABLE[:1],shift=100,front=False)
    for left,right in zip(a["trials"],b["trials"]):
        for key in ("speed_cm_s","crossing_s","observed_s","valid_steps","affected_steps","trajectory",
                    "slip_events","pauses","pause_s","drags","drag_limb_s","drag_union_s","release_relative_s"):
            assert left[key]==right[key]
    first=a["trials"][0]
    assert first["speed_cm_s"]==25. and first["crossing_s"]==4. and first["observed_s"]==5.
    assert first["affected_steps"]==first["slipped_steps"]==1
    assert first["slip_events"]==2 and first["fore_candidates"]==1
    assert first["pauses"]==1 and first["pause_s"]==.5
    assert first["drags"]==2 and first["drag_limb_s"]==2 and first["drag_union_s"]==1.5
    assert first["trajectory"]["LH"]["contact_fraction"]==.25
    assert first["trajectory"]["LH"]["uncovered_s"]==4.6
    assert a["trials"][2]["speed_cm_s"] is a["trials"][2]["crossing_s"] is None
    assert a["trials"][2]["valid_steps"]==2


@pytest.mark.parametrize("change",[
    {"width_cm":0},{"height_cm":-1},{"nominal_fps":False},{"max_gap_s":0},
    {"max_sync_error_s":-1},{"refusal_s":0},{"post_trials":True},{"pre_trials":0},
    {"start_line_cm":106.},{"finish_line_cm":111.},{"annotation_manual_sha256":"bad"}])
def test_invalid_precommitment(change):
    with pytest.raises(ValueError):
        replace(policy(),**change)


@pytest.mark.parametrize("fault",["sample","unit","position","deleted","extra","alias","wrong_phase"])
def test_duplicate_or_missing_assignment_fails(fault,tmp_path):
    reg,opts=fixture(tmp_path,table=TABLE[:1])
    slots=list(read_schedule(tmp_path/"schedule.csv"))
    if fault=="sample": slots[0]=replace(slots[0],sample_id=slots[2].sample_id.lower())
    if fault=="unit": slots[2]=replace(slots[2],unit_id=slots[0].unit_id.upper())
    if fault=="position": slots[0]=replace(slots[0],ordinal=2)
    if fault=="deleted": slots.pop()
    if fault=="extra": slots.append(TrialSlot("A","new","new","post",3))
    if fault=="alias": slots[0]=replace(slots[0],animal_id="a")
    if fault=="wrong_phase": slots[0]=replace(slots[0],phase="post",ordinal=3)
    with pytest.raises(ValueError):
        beam_plan(reg.cohort,policy(),slots,split="pilot",action="synthetic_audit")


@pytest.mark.parametrize("where,key,bad",[
    ("record","animal_id","B"),("record","phase","post"),("record","ordinal",True),
    ("record","sample_id","other"),("record","unit_id","other"),("record","condition","D_TUS"),
    ("record","original_sha256","f"*64),("record","preparation","behavior"),("record","identity_status","pending"),
    ("record","end_s",8.),("record","start_s",None),("record","start_s",14.),
    ("record","release_s",11.),("record","sync_error_s",.2),("record","original_source","fake"),
    ("record","intervention_start_s",14.),("record","terminal","refused"),("record","terminal","timeout"),
    ("record","progress_cm",99.),("record","terminal","fall"),("record","blinded",False),
    ("record","plan_sha256","d"*64),("record","terminal","technical_failure"),
    ("record","evidence_label","animal-confirmatory"),("record","annotation_manual_sha256","d"*64),
    ("steps","step_id",2),("steps","step_id",True),("steps","limb","hind"),("steps","attempt_s",9.),
    ("steps","attempt_s",14.),("steps","contact_s",9.),("steps","off_s",15.),
    ("steps","slip_times_s",[10.1,10.1]),("steps","slip_times_s",[]),
    ("steps","slip_times_s",[10.25]),("steps","outcome","secure"),("steps","outcome","miss"),
    ("steps","missing_reason","blocked"),("frames","unit_id","other"),
    ("intervals","start_s",9.5),("intervals","stop_s",14.5),("intervals","limb","LF")])
def test_forged_trial_is_rejected_after_rehash(tmp_path,where,key,bad):
    def change(i,row):
        if i==0:
            dest=row if where=="record" else row[where][0]
            dest[key]=bad
    with pytest.raises(ValueError):
        evaluate(tmp_path,table=TABLE[:1],edit=change)


@pytest.mark.parametrize("kind",["refused_short","timeout_short","time_reversed","unseen_no_reason",
    "repeat_step","overlap","failure_no_reason","duplicate_pause","late_frame","mixed_clock",
    "post_too_early","contradict_start","missing_has_value","scorer_conflict"])
def test_invalid_partial_and_missing_records(tmp_path,kind):
    def change(i,row):
        if kind=="refused_short" and i==5: row["end_s"]-=1
        if kind=="timeout_short" and i==8: row["end_s"]-=1
        if kind=="time_reversed" and i==1: row["release_s"]=10.
        if kind=="unseen_no_reason" and i==8: row["steps"][2]["missing_reason"]=None
        if kind=="repeat_step" and i==0: row["steps"].append(row["steps"][0])
        if kind=="overlap" and i==1: row["steps"][1].update(limb="LH",attempt_s=10.+20.1)
        if kind=="failure_no_reason" and i==6: row["status_reason"]=None
        if kind=="duplicate_pause" and i==0: row["intervals"].append(row["intervals"][0])
        if kind=="late_frame" and i==4: row["frames"][-1]["time_s"]=90.
        if kind=="mixed_clock" and i==1: row["clock_id"]="unsynchronized"
        if kind=="post_too_early" and i==2: row["intervention_stop_s"]=row["release_s"]
        if kind=="contradict_start" and i==5: row["start_s"]=30.
        if kind=="missing_has_value" and i==7: row["progress_cm"]=0
        if kind=="scorer_conflict" and i==0: row["blinded"]=1
    with pytest.raises(ValueError):
        evaluate(tmp_path,table=TABLE[:3],edit=change)


@pytest.mark.parametrize("origin,split,action,condition",[
    ("synthetic","held_out","synthetic_audit","D_sham"),
    ("synthetic","final_confirmatory","synthetic_audit","D_TUS"),
    ("synthetic","pilot","pilot","D_TUS"),("animal","train","fit","D_TUS"),
    ("animal","pilot","synthetic_audit","H_sham"),("public-neighbor","held_out","fit","D_sham"),
    ("public-neighbor","train","fit","D_TUS"),("synthetic","pilot","fit","H_sham")])
def test_unauthorized_rosters_never_open_sample_files(tmp_path,monkeypatch,origin,split,action,condition):
    reg,args=fixture(tmp_path,table=TABLE[:1])
    cohort=Cohort((Animal("A","family-A",split,condition,"batch-1"),),origin)
    registry=cohort.register(tuple(replace(s,evidence_label=origin,
        preparation="synthetic" if origin=="synthetic" else "behavior") for s in reg.samples))
    args["plan"].update(split=split,action=action,origin=origin)
    args["plan_sha256"]=_sha(args["plan"])
    calls=[]
    prior=os.open
    def watched(path,*a,**kw):
        if Path(path) in args["files"].values():
            calls.append(path)
        return prior(path,*a,**kw)
    monkeypatch.setattr(os,"open",watched)
    with pytest.raises(ValueError):
        evaluate_beam(registry,**args)
    assert not calls


@pytest.mark.parametrize("kind",["missing","swapped","rewritten","extra","auth","digest","code","roster"])
def test_schedule_and_provenance_must_match(tmp_path,kind):
    reg,opts=fixture(tmp_path,table=TABLE[:1])
    paths=opts["files"]
    a,b=list(paths)[:2]
    if kind=="missing": paths.pop(a)
    if kind=="swapped": paths[a],paths[b]=paths[b],paths[a]
    if kind=="rewritten": paths[b].write_bytes(paths[b].read_bytes()+b" ")
    if kind=="extra": paths["extra"]=paths[a]
    if kind=="auth": opts["handoff"]=replace(opts["handoff"],content=b"{}")
    if kind=="digest": opts["plan"]["policy"]["timeout_s"]=11.
    if kind=="code":
        opts["plan"]["source_sha256"]["beam.py"]="0"*64
        opts["plan_sha256"]=_sha(opts["plan"])
    if kind=="roster":
        reg=reg.cohort.register(reg.samples[1:])
    with pytest.raises(ValueError):
        evaluate_beam(reg,**opts)


def test_unconfirmed_sample_cannot_count_as_measured(tmp_path):
    reg,opts=fixture(tmp_path,table=TABLE[:1])
    reg=reg.cohort.register((replace(reg.samples[0],identity_status="uncertain"),*reg.samples[1:]))
    inventory=handoff_bytes(reg,beam_files=opts["files"])
    opts["handoff"]=SourceHandoff(inventory,sha256(inventory).hexdigest())
    with pytest.raises(ValueError):
        evaluate_beam(reg,**opts)
