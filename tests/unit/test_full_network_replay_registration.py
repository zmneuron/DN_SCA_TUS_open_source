"""Fictional development files. Test matching before declaration, plan and delivery."""
import csv
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    CurrentDrive, NetworkState, SynapticEvent, SynapticEventTable, event_times_for_replay,
    load_current_waveform, load_synaptic_events, replay_current, split_synaptic_events,
    synthesize_events,
)
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.exchange_origin import declare
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS, verify_delivery


def owners(label="synthetic"):
    return Cohort((Animal("mouse","litter","train","D_sham","batch",("known",)),),label)


def command(tmp_path, registered, **edits):
    path=tmp_path/"made.csv"
    prep,label=("terminal_slice","engineering") if registered else ("synthetic","synthetic")
    with path.open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow(WAVEFORM_COLUMNS)
        for i,v in enumerate([-24.,-36.,12.,18.]):
            w.writerow(["mouse","ＣＥＬＬ","rec","EPSC","D_sham","train",label,prep,"confirmed",
                        "voltage_clamp",-63.,"outward_positive",8.5,8.9,.1,8.5+i/10,v])
    s=Sample("wave","mouse","synaptic_current",prep,sha256(path.read_bytes()).hexdigest(),
             "confirmed",label,"cell","EPSC")
    second=replace(s,sample_id="other",source_sha256="d"*64,unit_id="next")
    reg=owners(label).register([replace(s,**edits),second])
    opts=(dict(registry=reg,sample_id="wave") if registered else dict(animal_splits={"mouse":"train"}))
    w=load_current_waveform(path,**opts)
    return CurrentDrive(replay_current(w,dt_ms=.1,start_ms=8.5,duration_ms=.2),"Lat_E_L",0,
                        registry=reg,sample_id="wave")


def pair(d, u=None):
    def arm(c):
        return NetworkState("axis",{}, {},current_drive=c)
    return declare("same_replay",arm(d),arm(d if u is None else u))


def backend():
    return SimpleNamespace(dt_ms=.1,_tick=5,_fp={(1582,5):.6},population_gids=lambda p:[1582])


def plan(d):
    return d.plan(backend(),"D_sham",.5)


@pytest.mark.parametrize("action",[pair,plan])
@pytest.mark.parametrize("change",[
    {"unit_id":"other"},{"component":"IPSC"},{"unit_id":"other","component":"IPSC"},
    {"component":None},{"identity_status":"unconfirmed"},{"preparation":"ex_vivo"},
    {"source_sha256":"c"*64}])
def test_synthetic_digest_alone_is_not_a_registration(tmp_path,change,action):
    d=command(tmp_path,False,**change)
    with pytest.raises(ValueError):
        action(d)


@pytest.mark.parametrize("action",[pair,plan])
@pytest.mark.parametrize("change",[
    {"sample_id":None},{"sample_id":"other"},{"sample_id":"absent"},{"registry":None},
    {"registry":None,"sample_id":None},{"onset_ms":True},{"onset_ms":.01},{"onset_ms":-.1},
    {"local_id":False},{"local_id":.5},{"local_id":-1},{"population":"Ia"}])
def test_two_equally_bad_declarations_must_fail(tmp_path,change,action):
    d=replace(command(tmp_path,True),**change)
    with pytest.raises(ValueError):
        action(d)


@pytest.mark.parametrize("registered",[True,False])
def test_request_alias_maps_to_official_registry_name(tmp_path,registered):
    d=command(tmp_path,registered)
    other=replace(d,sample_id="ＷＡＶＥ")
    declaration=pair(d,other)
    assert declaration["U"]==declaration["D"]
    for drive in [d,other]:
        gid,trace,info=plan(drive)
        assert gid==1582 and trace.tolist()==[0.,24.,36.,0.,0.]
        assert info["sample_id"]==declaration["U"]["sample_id"]=="wave"
        assert info["recording"]["original_rebinned"]==registered


@pytest.mark.parametrize("change",[{"sample_id":"other"},{"registry_sha256":"0"*64},
                                   {"sign":"outward_pA"},{"biological_validation":True}])
def test_delivery_rechecks_declared_metadata(tmp_path,change):
    d=command(tmp_path,True)
    _,trace,info=plan(d)
    b=backend()
    b.waveform_samples=lambda:(trace.copy(),np.zeros(5,dtype=np.uint8))
    b.waveform_charge=lambda:{"applied_inward_pA_ms":6.,"applied_absolute_pA_ms":6.,
                              "refractory_excluded_inward_pA_ms":0.,"refractory_excluded_absolute_pA_ms":0.}
    verify_delivery(d,b,np.empty((0,2),dtype=np.int32),trace,info.copy())
    with pytest.raises((ValueError,RuntimeError)):
        verify_delivery(d,b,np.empty((0,2),dtype=np.int32),trace,{**info,**change})


def stream():
    e=SynapticEvent("mouse","cell",.05,35.,.1,.8,"EPSC","synthetic","synthetic","rec",
                    "train","D_sham",0.,1.)
    return SynapticEventTable((e,replace(e,event_time_ms=.4)),"generated","synthetic","synthetic")


@pytest.mark.parametrize("screen",["synthetic","engineering"])
@pytest.mark.parametrize("user,cell,record",[
    ("known","cell","rec"),("mouse","ＣＥＬＬ","rec"),("ＭＯＵＳＥ","cell","ＲＥＣ"),
    ("ＫＮＯＷＮ","ＣＥＬＬ",None)])
def test_known_event_alias_does_not_drop_record(tmp_path,screen,user,cell,record):
    path=tmp_path/"events.csv"
    path.write_text("animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,recording_id,evidence_label\n"
                    f"known,cell,.05,35,.1,.8,EPSC,rec,{screen}\n"
                    f"mouse,cell,.4,35,.1,.8,EPSC,rec,{screen}\n")
    if screen=="engineering":
        s=Sample("s","mouse","synaptic_events","terminal_slice",sha256(path.read_bytes()).hexdigest(),
                 "confirmed",screen,"cell","EPSC")
        table=load_synaptic_events(path,registry=owners(screen).register([s]),sample_id="s")
    else:
        table=load_synaptic_events(path,source_kind="synthetic",animal_splits=owners())
    for kind,result in [("EPSC",[.05,.4]),("IPSC",[])]:
        x=event_times_for_replay(table,animal_id=user,cell_id=cell,receptor=kind,recording_id=record)
        assert x.tolist()==result


@pytest.mark.parametrize("alias",["ＭＯＵＳＥ","known","ＫＮＯＷＮ"])
def test_only_shared_owners_can_disambiguate_animal_aliases(alias):
    t=stream()
    a,b=t.events
    t=replace(t,events=(a,replace(b,animal_id=alias)))
    s=split_synaptic_events(t,owners())["train"]
    assert s.animals==("mouse",)
    assert event_times_for_replay(s,animal_id="known",cell_id="cell",receptor="EPSC").tolist()==[.05,.4]
    for edits in [dict(event_time_ms=.05),dict(split="calibration"),dict(condition="H_sham")]:
        bad=replace(t,events=(a,replace(t.events[1],**edits)))
        with pytest.raises(ValueError):
            split_synaptic_events(bad,owners())
    if alias=="ＭＯＵＳＥ":
        with pytest.raises(ValueError):
            split_synaptic_events(t,{"mouse":"train",alias:"train"})


@pytest.mark.parametrize("value",[
    1,-1,1.,np.int64(-1),np.float64(1.),Fraction(1),True,np.bool_(True),float("nan"),"1",
    Fraction(1)+(Fraction(1,2**60)),Fraction(-1)-Fraction(1,2**60),np.nextafter(1.,2.)])
def test_unit_polarity_before_conversion(value):
    def build():
        return synthesize_events(stream(),animal_splits={"mouse":"train"},sample_interval_ms=.05,
                                 duration_ms=1.,holding_mV=-63.,polarity=value)
    if value in (-1,1) and not isinstance(value,(bool,np.bool_)):
        assert build().event_polarity==value
    else:
        with pytest.raises(ValueError):
            build()
