"""Delimited synthetic spike files and negative controls for the blinded scoring path."""
from dataclasses import replace
import csv
import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, Custody, Endpoint, Prediction, Sample, freeze_holdout, unblind_holdout,
)
from dn_sca_tus.full_network.measurements import (
    ANIMAL_HEADER, SAMPLE_HEADER, SPIKE_HEADER, SPIKE_UNITS, SealedSpikeFiles, SpikePolicy,
    _spike_metrics, exact_rows, load_registry,
)
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes


def h(value):
    return hashlib.sha256(value.encode()).hexdigest()


def policy(**changes):
    return replace(SpikePolicy("terminal_slice","Lat","left","glutamatergic","cell_attached",
                               33.,35.,0.,1000.,h("detector"),sampling_rate_hz=20000.), **changes)


def write_csv(path, fields, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def fixture(folder, *, label="synthetic", specs=None, mutate=None):
    specs = specs or [("one","c1",[100,200,400]), ("two","c2",[50,150,250])]
    animals, samples, paths = {}, [], {}
    for index, (owner,unit,times) in enumerate(specs):
        name=f"s{index}"
        condition="D_TUS"
        split="held_out"
        animals[owner]=dict(animal_id=owner,litter_id="l"+owner,split=split,
                            condition=condition,batch_id="b",aliases_json="[]",evidence_label=label)
        meta=dict(sample_id=name,animal_id=owner,unit_id=unit,identity_status="confirmed",
                  preparation="terminal_slice",evidence_label=label)
        origin=h(name+" recording")
        row=dict(**meta,split=split,condition=condition,nucleus="Lat",laterality="left",
                 cell_class="glutamatergic",recording_mode="cell_attached",temperature_C=34,
                 start_ms=0,stop_ms=1000,qc_status="valid",spike_count=len(times),
                 spike_times_ms_json=json.dumps(times))
        extra=dict(detector_sha256=h("detector"),original_sha256=origin,
                   sampling_rate_hz=20000,valid_duration_ms=1000,time_unit="ms")
        row.update({k:v for k,v in extra.items() if k in SPIKE_HEADER})
        if mutate is not None:
            mutate(index,row)
        path=folder/f"{name}.csv"
        paths[name]=path
        write_csv(path,SPIKE_HEADER,[row])
        samples.append(dict(**meta,modality="spontaneous",component="",
                            original_sha256=origin,source_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    write_csv(folder/"animals.csv",ANIMAL_HEADER,list(animals.values()))
    write_csv(folder/"samples.csv",SAMPLE_HEADER,samples)
    return (load_registry(folder/"animals.csv",folder/"samples.csv",evidence_label=label),
            SealedSpikeFiles(paths))


def freeze(folder,r, **changes):
    p=policy()
    staged=SealedSpikeFiles({s.sample_id:folder/(s.sample_id+".csv") for s in r.samples})
    args=dict(ledger=folder/"ledger",split="held_out",measurement_policy=p,endpoints=p.endpoints(),
              sealed_files=staged,
              predictions=[Prediction(a.animal_id,k,0.) for a in r.cohort.animals for k in SPIKE_UNITS],
              uses=(), model_sha256=h("zero"),preprocessing_sha256=h("proc"),
              custody=Custody(folder/"secure","test"))
    return freeze_holdout(r,**{**args,**changes})


def unblind(folder,r,files,token):
    return unblind_holdout(r,ledger=folder/"ledger",split="held_out",outcomes=files,
                           freeze_sha256=token,custody=Custody(folder/"secure","test"))


def test_exact_template_columns():
    templates=Path("models/full_network/animal_data_templates")
    for stem,header in [("spontaneous",SPIKE_HEADER),("animals",ANIMAL_HEADER),("samples",SAMPLE_HEADER)]:
        assert list(exact_rows((templates/f"{stem}.csv").read_bytes(),header))==[]
    assert {"detector_sha256","original_sha256","sampling_rate_hz","valid_duration_ms","time_unit"}<=set(SPIKE_HEADER)
    assert not load_registry(templates/"animals.csv",templates/"samples.csv",evidence_label="pending").samples


@pytest.mark.parametrize("label",["synthetic","public-neighbor","animal"])
def test_sealed_file_score_and_preflight_before_file_read(tmp_path,monkeypatch,label):
    r,files=fixture(tmp_path,label=label)
    calls=[]
    original=os.open
    def read(path,*args,**kwargs):
        if path in files.files.values():
            calls.append(path)
            assert (tmp_path/"ledger"/"held_out.opened.json").exists()
        return original(path,*args,**kwargs)
    monkeypatch.setattr(os,"open",read)
    manifest=handoff_bytes(r,outcome_files=files.files)
    key=freeze(tmp_path,r,handoff=SourceHandoff(manifest,hashlib.sha256(manifest).hexdigest()))
    with pytest.raises(ValueError):
        unblind(tmp_path,r,files,h("bad"))
    with pytest.raises(ValueError):
        unblind(tmp_path,r,iter(()),key)
    assert not calls
    result=unblind(tmp_path,r,files,key)
    assert len(calls)==2
    assert not result["biological_validation"] and not result["animal_confirmatory"]
    assert result["measurement"]["settings"]["detector_sha256"]==h("detector")
    for metric,expected in dict(firing_rate_hz=(3,3),isi_cv=(math.sqrt(2)/3,0),
             cv2=(2/3,0),long_pause_fraction=(.5,0),long_pause_time_fraction=(2/3,0)).items():
        rows=result["endpoints"][metric]["animals"]
        assert [x["observed"] for x in rows]==pytest.approx(expected,abs=1.e-12)
        assert result["endpoints"][metric]["mae"]==pytest.approx(sum(expected)/2)
    with pytest.raises(ValueError):
        unblind(tmp_path,r,files,key)
    assert len(calls)==2


def test_incomplete_and_short_trains_preserved_at_unit_level(tmp_path):
    def fail(i,row):
        if i==4:
            row.update(qc_status="qc_failed",spike_count="",spike_times_ms_json="")
            if "valid_duration_ms" in row:
                row["valid_duration_ms"]=""
    r,files=fixture(tmp_path,specs=[("A","c1",[]),("A","c2",[100,200,400]),("B","c1",[1000]),
                                     ("C","c1",[1,101]),("D","c1",[])],mutate=fail)
    score=unblind(tmp_path,r,files,freeze(tmp_path,r))["endpoints"]
    assert [row["observed"] for row in score["firing_rate_hz"]["animals"]]==[1.5,1,2,None]
    assert score["isi_cv"]["n_estimable"]==1
    assert score["long_pause_fraction"]["n_estimable"]==2
    assert [row["missing_reasons"] for row in score["isi_cv"]["animals"]]==[
            {"silent":1},{"not_estimable":1},{"not_estimable":1},{"qc_failed":1}]


@pytest.mark.parametrize("field,value",[
    ("split","train"),("condition","H_sham"),("animal_id","two"),("unit_id","x"),
    ("identity_status","uncertain"),("cell_class","gabaergic"),("nucleus","IPN"),
    ("laterality","right"),("recording_mode","extracellular"),("temperature_C",float("nan")),
    ("temperature_C",35.01),("stop_ms",990),("start_ms",.1),("preparation","in_vivo"),
    ("spike_count",4),("spike_times_ms_json","[100,200,200]"),("spike_times_ms_json","[100,200,NaN]"),
    ("spike_times_ms_json","[0,100,200]"),("spike_times_ms_json","[true,100,200]"),
    ("spike_times_ms_json","[10,1001,1002]"),("spike_times_ms_json","[10,100,99]"),
    ("qc_status","failed"),("qc_status","silent"),("qc_status","refused"),
    ("valid_duration_ms",999),("time_unit","s"),("detector_sha256",h("altered")),
    ("original_sha256",h("other raw")),("sampling_rate_hz",0),("sampling_rate_hz","NaN")])
def test_malformed_cell_spends_access_and_cannot_be_retried(tmp_path,field,value):
    def edit(i,row):
        if i==0 and field in SPIKE_HEADER:
            row[field]=value
    r,files=fixture(tmp_path,mutate=edit)
    key=freeze(tmp_path,r)
    with pytest.raises(ValueError):
        unblind(tmp_path,r,files,key)
    assert (tmp_path/"ledger"/"held_out.failed.json").exists()
    with pytest.raises(ValueError):
        unblind(tmp_path,r,files,key)


@pytest.mark.parametrize("change",["missing","extra","changed","replaced"])
def test_require_all_registered_sources(tmp_path,change):
    r,files=fixture(tmp_path)
    key=freeze(tmp_path,r)
    paths=dict(files.files)
    if change=="missing":
        paths.pop("s0")
    if change=="extra":
        paths["other"]=paths["s0"]
    if change=="changed":
        paths["s0"].write_text("changed")
    if change=="replaced":
        paths["s0"]=paths["s1"]
    with pytest.raises(ValueError):
        unblind(tmp_path,r,SealedSpikeFiles(paths),key)


def test_separate_cross_checks_on_unit_and_raw_source(tmp_path):
    r,_=fixture(tmp_path)
    first=r.samples[0]
    other=replace(first,sample_id="different",source_sha256=h("edited"))
    with pytest.raises(ValueError,match="duplicate independent unit"):
        r.cohort.register((*r.samples,replace(other,unit_id="Ｃ１",original_sha256=h("other"))))
    for digest in [first.source_sha256,first.original_sha256]:
        with pytest.raises(ValueError,match="shared original"):
            r.cohort.register((*r.samples,replace(other,unit_id="c9",original_sha256=digest,
                                               modality="passive_intrinsic")))
    with pytest.raises(ValueError,match="duplicate independent unit"):
        r.cohort.register((*r.samples,other))


def test_wrong_preparation_or_unit_cannot_be_hidden(tmp_path):
    r,_=fixture(tmp_path)
    wrong=r.cohort.register((r.samples[0],replace(r.samples[1],preparation="in_vivo")))
    with pytest.raises(ValueError):
        freeze(tmp_path,wrong)
    with pytest.raises(ValueError):
        freeze(tmp_path,r,endpoints=[Endpoint("isi_cv","spontaneous","terminal_slice","Hz")],
               predictions=[Prediction(a.animal_id,"isi_cv",1.) for a in r.cohort.animals])


@pytest.mark.parametrize("change",[dict(stop_ms=0), dict(pause_threshold_ms=50), dict(start_ms=-1),
                                     dict(max_temperature_C=30),dict(detector_sha256="bad")])
def test_policy_rejects_altered_or_ambiguous_protocol(change):
    with pytest.raises(ValueError):
        policy(**change).endpoints()


def test_decimal_boundaries_and_short_window():
    x=_spike_metrics([28.1,128.1,228.1,328.1001],policy())
    assert x["long_pause_fraction"]==1/3
    assert _spike_metrics([1,100],policy(stop_ms=100))["long_pause_fraction"] is None
    assert _spike_metrics([],policy())["isi_cv"] is None
    assert _spike_metrics([],policy())["firing_rate_hz"]==0


@pytest.mark.parametrize("wrong",["sample_id,sample_id\na,a\n","a,b\n0,1,\n","a,b\n0, 1\n"])
def test_bad_csv(wrong):
    with pytest.raises(ValueError):
        list(exact_rows(wrong.encode(),("a","b")))


def test_mistyped_modality_cannot_exclude_recorded_cell(tmp_path):
    fixture(tmp_path)
    p=tmp_path/"samples.csv"
    p.write_text(p.read_text().replace("spontaneous","spontaneuos",1))
    with pytest.raises(ValueError):
        load_registry(tmp_path/"animals.csv",p,evidence_label="synthetic")


@pytest.mark.parametrize("field,value",[("sampling_rate_hz",0.5),("sampling_rate_hz",22000),
       ("spike_times_ms_json","[9.951,9.96,100]"),("spike_times_ms_json","[0.001,0.002,5]")])
def test_clock_frozen_and_duplicate_sample_slot_rejected(tmp_path,field,value):
    def edit(i,row):
        if i==0:
            row[field]=value
    r,files=fixture(tmp_path,mutate=edit)
    with pytest.raises(ValueError):
        unblind(tmp_path,r,files,freeze(tmp_path,r))


def test_no_implicit_drop_of_outcome_subject(tmp_path):
    r,files=fixture(tmp_path)
    other=Animal("lost","l3","held_out","D_TUS","b")
    bigger=Cohort((*r.cohort.animals,other)).register(r.samples)
    with pytest.raises(ValueError):
        freeze(tmp_path,bigger)


@pytest.mark.parametrize("text,expected",[("[28.1,128.100000000000001,228.1]",.5),
                                             ("[28.1,128.1,228.1]",0.)])
def test_literal_precision_at_the_pause_boundary(tmp_path,text,expected):
    def edit(i,row):
        row["spike_times_ms_json"]=text
    r,files=fixture(tmp_path,mutate=edit)
    score=unblind(tmp_path,r,files,freeze(tmp_path,r))
    assert score["endpoints"]["long_pause_fraction"]["animals"][0]["observed"]==expected
    assert score["endpoints"]["long_pause_time_fraction"]["animals"][0]["observed"]==pytest.approx(expected)


@pytest.mark.parametrize("field,text", [
    ("valid_duration_ms","1000.00000000001"), ("valid_duration_ms","999.999999999999999999"),
    ("start_ms","1e-400"), ("stop_ms","1000.00000000000001"),
    ("sampling_rate_hz","19999.99999999999999999999"), ("temperature_C","32.9999999999999999999"),
    ("spike_times_ms_json","[1e-400,100,200]"),
    ("spike_times_ms_json","[10."+"0"*76+"1,10.01,200]")])
def test_acquisition_boundary_failure_spends_only_one_attempt(tmp_path,field,text):
    def edit(i,row):
        if i==0:
            row[field]=text
    r,files=fixture(tmp_path,mutate=edit)
    key=freeze(tmp_path,r)
    for _ in range(2):
        with pytest.raises(ValueError):
            unblind(tmp_path,r,files,key)
    assert (tmp_path/"ledger"/"held_out.failed.json").is_file()


@pytest.mark.parametrize("times,long", [
    ("[10,110."+"0"*76+"1,210]",.5), ("[10,10."+"0"*76+"1,110]",0.)])
def test_full_ledger_preserves_subslot_and_pause_decisions(tmp_path,times,long):
    def edit(i,row):
        row.update(start_ms="-0.00",stop_ms="1.0e3",sampling_rate_hz="2e4",
                   valid_duration_ms="1000.0000",temperature_C="3.4e1",spike_times_ms_json=times)
    r,files=fixture(tmp_path,mutate=edit)
    score=unblind(tmp_path,r,files,freeze(tmp_path,r))["endpoints"]
    assert [row["observed"] for row in score["long_pause_fraction"]["animals"]]==[long,long]


@pytest.mark.parametrize("case",["long","truncated","nan","same_slot","text","nested","bad_token"])
def test_large_json_values_still_must_be_a_spike_train(tmp_path,case):
    text={"long":"10,20,30","truncated":"10,20,","nan":"10,NaN,30","same_slot":"10,10,30",
          "text":'10,"20",30',"nested":"10,[20],30","bad_token":"10,2.0.0,30"}[case]
    def edit(i,row):
        row.update(spike_times_ms_json="["+" "*140000+text+"]")
    reg, files=fixture(tmp_path,specs=[("one","cell",[10,20,30])],mutate=edit)
    token=freeze(tmp_path,reg)
    if case=="long":
        score=unblind(tmp_path,reg,files,token)
        assert score["endpoints"]["firing_rate_hz"]["animals"][0]["observed"]==3
        assert score["measurement"]["csv_schema"]=="spike-train-csv/2"
    else:
        with pytest.raises(ValueError):
            unblind(tmp_path,reg,files,token)
        assert (tmp_path/"ledger"/"held_out.failed.json").exists()
    with pytest.raises(ValueError):
        unblind(tmp_path,reg,files,token)
