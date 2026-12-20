"""Synthetic adversarial hand-offs. No SCA parameter or animal data."""
from dataclasses import replace
from pathlib import Path
import json
import os
import pytest

from dn_sca_tus.full_network.cohort import Prediction, freeze_holdout, unblind_holdout
from dn_sca_tus.full_network.conditional import (
    ACCESS, BOUND, FEATURE_HEADER, ISSUED, Channel, freeze_inputs, issue_inputs,
    prediction_response, seal_predictions,
)
from dn_sca_tus.full_network.measurements import SealedSpikeFiles
from scripts.research.audit_network_conditional import fixture, digest, execute


def prepare(tmp_path, edit=None):
    r,opts,shared,files,artifacts,outcomes=fixture(tmp_path,edit=edit)
    plan=freeze_inputs(r,**shared,**opts)
    return r,opts,dict(**shared,plan_sha256=plan),files,artifacts,outcomes


def access_log(monkeypatch, blocked):
    opened=[]
    original=Path.read_bytes
    raw_open=os.open
    def spy(path):
        if path in blocked:
            opened.append(path)
        return original(path)
    def watch(path,*args,**kwargs):
        if Path(path) in blocked:
            opened.append(Path(path))
        return raw_open(path,*args,**kwargs)
    monkeypatch.setattr(Path,"read_bytes",spy)
    monkeypatch.setattr(os,"open",watch)
    return opened


def test_feature_path_swap_before_bytes(tmp_path,monkeypatch):
    r,_,kw,files,_,outcomes=prepare(tmp_path)
    forbidden=next(iter(outcomes["held_out"].files.values()))
    calls=access_log(monkeypatch,{forbidden})
    with pytest.raises(ValueError):
        issue_inputs(r,**kw,files={**files,"source-0-0":forbidden})
    assert calls==[]


def test_sibling_outcome_swap_before_bytes(tmp_path,monkeypatch):
    r,_,kw,files,artifacts,outcomes=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    tokens=seal_predictions(r,**kw,response=execute(packet,artifacts))
    kw.pop("plan_sha256")
    forbidden=next(iter(outcomes["final_confirmatory"].files.values()))
    calls=access_log(monkeypatch,{forbidden})
    wrong=SealedSpikeFiles({**outcomes["held_out"].files,"source-0-5":forbidden})
    with pytest.raises(ValueError):
        unblind_holdout(r,**kw,split="held_out",outcomes=wrong,freeze_sha256=tokens["held_out"])
    assert calls==[]


def test_blinded_rows_are_the_only_predictor_input(tmp_path,monkeypatch):
    r,opts,kw,files,artifacts,outcomes=prepare(tmp_path)
    calls=access_log(monkeypatch,{path for f in outcomes.values() for path in f.files.values()})
    packet=issue_inputs(r,**kw,files=files)
    assert set(packet)=={"schema","targets","units","rows","artifacts","seed","input_verification",
                         "declared_origin","verified_origin","biological_validation","algorithm_execution_verified"}
    assert packet["declared_origin"]=="synthetic" and packet["verified_origin"] is None
    assert len(packet["rows"])==4 and list(packet["rows"])==sorted(packet["rows"])
    assert all(len(k)==32 and int(k,16)>=0 for k in packet["rows"])
    assert sorted(row["EPSC.event_rate"] for row in packet["rows"].values())==[3,4,5,6]
    assert all(set(row)==set(packet["units"]) for row in packet["rows"].values())
    assert not any(text in json.dumps(packet) for text in
                   ["source-","BLIND-","held_out","final_confirmatory","D_TUS","H_sham","spike_count"])
    assert not calls
    response=execute(packet,artifacts)
    keys=seal_predictions(r,**kw,response=response)
    assert not calls
    with pytest.raises(ValueError):
        issue_inputs(r,**kw,files=files)
    with pytest.raises(ValueError):
        seal_predictions(r,**kw,response=response)
    kw.pop("plan_sha256")
    with pytest.raises(ValueError):
        unblind_holdout(r,**kw,split="final_confirmatory",outcomes=outcomes["final_confirmatory"],
                        freeze_sha256=keys["final_confirmatory"])
    assert not calls
    for split,scores in [("held_out",4.),("final_confirmatory",8.)]:
        result=unblind_holdout(r,**kw,split=split,outcomes=outcomes[split],freeze_sha256=keys[split])
        assert result["endpoints"]["firing_rate_hz"]["mae"]==scores
        assert result["prediction_type"]=="conditional_on_joint_anonymous_inputs"
        assert result["feature_roster"]=="joint_across_registered_splits"
        assert result["registered_holdout_overlap_checked"]
        assert not result["row_independence_verified"] and not result["derived_input_lineage_verified"]
        assert not result["biological_validation"] and not result["acoustic_prediction_verified"]
    assert set(calls)=={path for f in outcomes.values() for path in f.files.values()}


@pytest.mark.parametrize("name",["isi_cv","cv2","frequency","firing_rate_hz","condition","spike_count",
                                 "recovery","dose","pathway","disease","animal_id","batch","seed"])
def test_no_foreign_predictors(name):
    with pytest.raises(ValueError):
        Channel("EPSC",(name,),1000,-60,sampling_rate_hz=20000)
    with pytest.raises(ValueError):
        Channel("passive",(name,),1000,sampling_rate_hz=20000)


@pytest.mark.parametrize("key,value",[
    ("condition","H_sham"),("split","train"),("sample_id","source-0-1"),("animal_id","BLIND-2"),
    ("preparation","in_vivo"),("identity_status","unknown"),("cell_class","gabaergic"),
    ("temperature_C",31),("recording_mode","current_clamp"),("component","IPSC"),
    ("original_sha256",digest("foreign")),("feature","isi_cv"),("unit","kHz"),("value",-3),
    ("preprocessing_sha256",digest("v2")),("value",float("inf")),("holding_mV",0),
    ("duration_ms",500),("value",1.05),("value",0),("value","NaN"),("nucleus","other"),
])
def test_bad_measurement_consumes_input_access_without_prediction(tmp_path,key,value):
    def edit(i,n,rows):
        if i==n==0:
            rows[0][key]=value
    r,_,kw,files,_,_=prepare(tmp_path,edit)
    for _ in range(2):
        with pytest.raises(ValueError):
            issue_inputs(r,**kw,files=files)
    root=kw["custody"].location
    assert (root/ACCESS).is_file() and (root/"inputs.failed.json").is_file()
    assert not (root/ISSUED).exists()


@pytest.mark.parametrize("change",["missing","plan","registry","custody","file"])
def test_reject_unregistered_or_altered_source_before_export(tmp_path,change):
    r,opts,kw,files,artifacts,outcomes=prepare(tmp_path)
    if change=="missing":
        files.pop("source-0-1")
    if change=="plan":
        kw["plan_sha256"]=digest("other")
    if change=="registry":
        r=r.cohort.register(r.samples[1:])
    if change=="custody":
        kw["custody"]=replace(kw["custody"],study_id="other")
    if change=="file":
        files["source-0-0"].write_text("wrong")
    with pytest.raises(ValueError):
        issue_inputs(r,**kw,files=files)
    assert not (kw["custody"].location/ISSUED).exists()


@pytest.mark.parametrize("change",["unknown","extra","missing","seed","code","packet","identity","outcome","negative"])
def test_first_bad_submission_is_retained(tmp_path,change):
    r,_,kw,files,artifacts,_=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    response=execute(packet,artifacts)
    first=next(iter(response["predictions"]))
    if change=="unknown":
        response["unapproved"]=True
    if change=="extra":
        response["predictions"]["BLIND-10"]={"firing_rate_hz":1.}
    if change=="missing":
        response["predictions"].pop(first)
    if change=="seed":
        response["seed"]+=1
    if change=="code":
        response["artifacts"]["code_sha256"]=digest("other")
    if change=="packet":
        response["packet_sha256"]=digest("other")
    if change=="identity":
        response["predictions"]["BLIND-2"]=response["predictions"].pop(first)
    if change=="outcome":
        response["predictions"][first]["isi_cv"]=1.
    if change=="negative":
        response["predictions"][first]["firing_rate_hz"]=-1.
    with pytest.raises(ValueError):
        seal_predictions(r,**kw,response=response)
    with pytest.raises(ValueError):
        seal_predictions(r,**kw,response=execute(packet,artifacts))
    root=kw["custody"].location
    assert (root/"inputs.prediction_failed.json").exists()
    assert not (root/BOUND).exists()


def test_cannot_deny_conditional_access_or_change_artifact(tmp_path):
    r,opts,kw,files,artifacts,_=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    artifacts["parameters_sha256"]=b"different"
    with pytest.raises(ValueError):
        prediction_response(packet,{},artifacts=artifacts)
    kw.pop("plan_sha256")
    with pytest.raises(ValueError):
        freeze_holdout(r,**kw,split="held_out",uses=(),model_sha256=opts["model_sha256"],
           measurement_policy=opts["measurement_policy"],preprocessing_sha256=opts["preprocessing_sha256"],
           endpoints=opts["measurement_policy"].endpoints(("firing_rate_hz",)),
           predictions=[Prediction(f"BLIND-{i}","firing_rate_hz",0) for i in range(2)])


@pytest.mark.parametrize("file",[ISSUED,BOUND,"inputs.plan.json","inputs.submitted.json","inputs.opened.json"])
def test_post_freeze_tampering_blocks_before_disclosure(tmp_path,monkeypatch,file):
    r,_,kw,files,artifacts,outcomes=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    keys=seal_predictions(r,**kw,response=execute(packet,artifacts))
    kw.pop("plan_sha256")
    calls=access_log(monkeypatch,set(outcomes["held_out"].files.values()))
    p=kw["custody"].location/file
    x=json.loads(p.read_bytes())
    x["extra"]=1
    p.write_text(json.dumps(x))
    with pytest.raises(ValueError):
        unblind_holdout(r,**kw,split="held_out",outcomes=outcomes["held_out"],freeze_sha256=keys["held_out"])
    assert not calls


def test_locked_template_columns():
    with Path("models/full_network/animal_data_templates/conditional.csv").open() as f:
        assert tuple(f.read().strip().split(","))==FEATURE_HEADER


def test_mapping_changed_after_issue_before_return(tmp_path):
    r,_,kw,files,artifacts,_=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    response=execute(packet,artifacts)
    path=kw["custody"].location/ISSUED
    x=json.loads(path.read_bytes())
    a,b=[next(k for k,v in x["mapping"].items() if v==target) for target in ("BLIND-0","BLIND-3")]
    x["mapping"][a],x["mapping"][b]=x["mapping"][b],x["mapping"][a]
    path.write_text(json.dumps(x,sort_keys=True,separators=(",",":")))
    with pytest.raises(ValueError):
        seal_predictions(r,**kw,response=response)
    assert not (kw["ledger"]/"held_out.freeze.json").exists()


def test_same_cell_cannot_be_both_feature_and_target(tmp_path):
    r,opts,shared,*_=fixture(tmp_path)
    bad=r.cohort.register(tuple(replace(s,unit_id="cell-0") if s.sample_id=="source-0-5" else s
                             for s in r.samples))
    with pytest.raises(ValueError):
        freeze_inputs(bad,**shared,**opts)


@pytest.mark.parametrize("include_rate",[True,False])
def test_iei_cv_cannot_exceed_its_positive_sample_bound(tmp_path,include_rate):
    def edit(i,n,rows):
        if n<3:
            rows[0]["value"]=3
            rows[1].update(feature="iei_cv",unit="1",value=1000)
            for row in rows:
                if "event_count" in row:
                    row["event_count"]=3
            if not include_rate:
                rows.pop(0)
    r,opts,shared,files,*_=fixture(tmp_path,edit=edit)
    ch=replace(opts["channels"][0],features=("event_rate","iei_cv") if include_rate else ("iei_cv",))
    opts["channels"]=(ch,*opts["channels"][1:])
    plan=freeze_inputs(r,**shared,**opts)
    with pytest.raises(ValueError):
        issue_inputs(r,**shared,files=files,plan_sha256=plan)


@pytest.mark.parametrize("change",["count","rate","convention","no_count","slot_conflict"])
def test_channel_count_and_sample_provenance(tmp_path,change):
    def edit(i,n,rows):
        if i==n==0:
            for row in rows:
                field,value={"count":("event_count","8"),"rate":("sampling_rate_hz",1),
                       "convention":("iei_sd","population"),"no_count":("event_count",""),
                       "slot_conflict":("event_count","20001")}[change]
                if field in FEATURE_HEADER:
                    row[field]=value
                    if change=="slot_conflict" and row["feature"]=="event_rate":
                        row["value"]=20001
    r,_,kw,files,*_=prepare(tmp_path,edit)
    with pytest.raises(ValueError):
        issue_inputs(r,**kw,files=files)


@pytest.mark.parametrize("method",["symlink","hardlink","copy"])
def test_file_replacement_caught_before_decoding(tmp_path,method):
    r,_,kw,files,_,outcomes=prepare(tmp_path)
    dest=files["source-0-0"]
    src=next(iter(outcomes["held_out"].files.values()))
    dest.rename(tmp_path/"archived.csv")
    if method=="symlink":
        dest.symlink_to(src)
    elif method=="hardlink":
        os.link(src,dest)
    else:
        dest.write_bytes((tmp_path/"archived.csv").read_bytes())
    with pytest.raises(ValueError):
        issue_inputs(r,**kw,files=files)
    assert not (kw["custody"].location/ACCESS).exists()


def test_self_reported_numbers_never_attest_prediction_execution(tmp_path):
    r,_,kw,files,artifacts,outcomes=prepare(tmp_path)
    packet=issue_inputs(r,**kw,files=files)
    predictions={name:{"firing_rate_hz":0.} for name in packet["rows"]}
    response=prediction_response(packet,predictions,artifacts=artifacts)
    keys=seal_predictions(r,**kw,response=response)
    kw.pop("plan_sha256")
    score=unblind_holdout(r,**kw,split="held_out",outcomes=outcomes["held_out"],
                          freeze_sha256=keys["held_out"])
    for doc in (packet,score):
        assert doc.get("algorithm_execution_verified") is False
        assert doc["verified_origin"] is None and doc["declared_origin"]=="synthetic"
        assert not doc["biological_validation"]
