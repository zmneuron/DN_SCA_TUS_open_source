"""Synthetic provenance cases for replay preparation. No animal measurements."""
import csv
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    CurrentDrive, NetworkState, SynapticEvent, SynapticEventTable, event_times_for_replay,
    load_current_waveform, make_synthetic_waveform, replay_current, split_synaptic_events,
    summarize_synaptic_events, synthesize_events,
)
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.exchange_origin import declare
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS

BACKEND = SimpleNamespace(dt_ms=.1,population_gids=lambda p:[1582])
VALUES = [-24.,-36.,12.,18.]


def source():
    return make_synthetic_waveform(VALUES,sample_interval_ms=.1,receptor="EPSC",holding_mV=-63.,start_ms=8.5)


def window(w, start=8.5):
    return replay_current(w,start_ms=start,duration_ms=.2,dt_ms=.1)


def plan(r, **options):
    return CurrentDrive(r,"Lat_E_L",0,**options).plan(BACKEND,"D_sham",.5)


def same(r):
    d = NetworkState("check",{}, {},current_drive=CurrentDrive(r,"Lat_E_L",0))
    return declare("same_replay",d,d)


def csv_wave(tmp_path, registered):
    path = tmp_path/"synthetic.csv"
    label,prep = ("engineering","terminal_slice") if registered else ("synthetic","synthetic")
    with path.open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow(WAVEFORM_COLUMNS)
        for i,x in enumerate(VALUES):
            w.writerow(["a","c","r","EPSC","D_sham","train",label,prep,"confirmed","voltage_clamp",
                        -63.,"outward_positive",8.5,8.9,.1,8.5+i/10,x])
    if registered:
        sample=Sample("s","a","synaptic_current",prep,sha256(path.read_bytes()).hexdigest(),
                      "confirmed",label,"c","EPSC")
        reg=Cohort((Animal("a","l","train","D_sham","b"),),label).register((sample,))
        options=dict(registry=reg,sample_id="s")
        return load_current_waveform(path,**options),options
    return load_current_waveform(path,animal_splits={"a":"train"}),{}


@pytest.mark.parametrize("kind",["samples","csv","registered"])
def test_regenerate_on_window_change(tmp_path,kind):
    w,opts=(source(),{}) if kind=="samples" else csv_wave(tmp_path,kind=="registered")
    a,b=window(w),window(w,8.7)
    for rep,total,ticks in ((a,6.,[0.,24.,36.,0.,0.]),(b,-3.,[0.,-12.,-18.,0.,0.])):
        gid,cmd,info=plan(rep,**opts)
        assert cmd.tolist()==ticks and gid==1582
        assert info["scheduled_inward_pA_ms"]==total
        assert info["recording"]["original_rebinned"]==bool(opts)
        assert "synthetic.csv" not in str(info)
    with pytest.raises(ValueError):
        plan(replace(a,start_ms=8.7),**opts)


@pytest.mark.parametrize("fn",[lambda r:r.validate(),lambda r:r.receipt(),plan,same])
@pytest.mark.parametrize("fault",["start","receptor","channel","metadata","bins","clock","digest"])
def test_stale_object_rejected_before_plan(fault,fn):
    w=source()
    a,b=window(w),window(w,8.7)
    edits={"start":{"start_ms":8.7},"receptor":{"receptor":"IPSC"},
           "channel":{"holding_mV":0.},"metadata":{"cell_id":"wrong"},
           "bins":{"mean_current_pA":b.mean_current_pA,"replay_sha256":b.replay_sha256},
           "clock":{"dt_ms":.05,"duration_ms":.1},"digest":{"source_sha256":"d"*64}}
    with pytest.raises(ValueError):
        fn(replace(a,**edits[fault]))


@pytest.mark.parametrize("fault",["receptor","holding_mV","animal_id","recording_id","condition","sample_interval_ms",
                                   "source_sha256","array"])
def test_cannot_relabel_original_waveform(fault):
    w=source()
    altered=make_synthetic_waveform(list(reversed(VALUES)),sample_interval_ms=.1,receptor="EPSC",
                                    holding_mV=-63.,start_ms=8.5)
    patch={"receptor":"IPSC","holding_mV":10.,"animal_id":"hidden","recording_id":"other",
           "condition":"D_sham","sample_interval_ms":.2,"source_sha256":"2"*64}
    change=({fault:patch[fault]} if fault!="array" else
            dict(current_pA=altered.current_pA,waveform_sha256=altered.waveform_sha256))
    with pytest.raises(ValueError):
        window(replace(w,**change))


def test_unchanged_bins_do_not_authorize_swapping_time_labels():
    w=make_synthetic_waveform([10.]*4,sample_interval_ms=.1,receptor="IPSC",holding_mV=0.,start_ms=8.5)
    a,b=window(w),window(w,8.7)
    assert a.replay_sha256==b.replay_sha256
    assert same(a)["D"]==same(a)["U"]
    assert a.receipt()["start_ms"]!=b.receipt()["start_ms"]
    with pytest.raises(ValueError):
        same(replace(a,start_ms=8.7))


def events():
    e=SynapticEvent("mouse","cell",.05,35.,.1,.8,"EPSC","synthetic","synthetic","rec",
                    "train","D_sham",0.,1.)
    return SynapticEventTable((e,replace(e,event_time_ms=.4)),"generated","synthetic","synthetic")


def synth(t,polarity):
    return synthesize_events(t,animal_splits={"mouse":"train"},sample_interval_ms=.05,
                             duration_ms=1.,holding_mV=-63.,polarity=polarity)


@pytest.mark.parametrize("invalid",[True,np.bool_(True),np.bool_(False),False])
def test_boolean_is_not_an_explicit_current_polarity(invalid):
    with pytest.raises(ValueError):
        synth(events(),invalid)


@pytest.mark.parametrize("fault",[dict(event_count=1),dict(event_polarity=1),dict(event_polarity=True)])
def test_relabel_synthetic_recipe(fault):
    w=synth(events(),-1)
    r=window(w,0.)
    assert np.min(r.mean_current_pA)<0
    with pytest.raises(ValueError):
        plan(replace(r,**fault))
    with pytest.raises(ValueError):
        window(replace(w,**fault),0.)


@pytest.mark.parametrize("change",[
    {"cell_id":"ＣＥＬＬ"},{"animal_id":"MOUSE"},{"recording_id":"ＲＥＣ"},
    {"animal_id":"ＭＯＵＳＥ","split":"calibration"},{"cell_id":"CELL","recording_id":"next"},
    {"recording_id":"REC","receptor":"IPSC"}])
@pytest.mark.parametrize("action",["check","summary","query","split"])
def test_mixed_unregistered_spelling_must_not_change_denominator(change,action):
    t=events()
    a,b=t.events
    invalid=replace(t,events=(a,replace(b,**change)))
    with pytest.raises(ValueError):
        if action=="check":
            invalid.validate()
        elif action=="summary":
            summarize_synaptic_events(invalid)
        elif action=="query":
            event_times_for_replay(invalid,animal_id="mouse",cell_id="cell",receptor="EPSC")
        else:
            split_synaptic_events(invalid,{"mouse":"train","MOUSE":"train","ＭＯＵＳＥ":"calibration"})


@pytest.mark.parametrize("change",[{},{"animal_id":"other"},{"cell_id":"other"},
                                   {"recording_id":"next"},{"receptor":"IPSC"}])
def test_independent_streams_keep_their_own_clocks(change):
    t=events()
    a,b=t.events
    t=replace(t,events=(a,replace(b,**change)))
    rows=summarize_synaptic_events(t)["rows"]
    assert len(rows)==(2 if change else 1)
    assert sum(r["event_count"] for r in rows)==2
    if not change:
        assert rows[0]["interval_mean_ms"]==pytest.approx(.35)
