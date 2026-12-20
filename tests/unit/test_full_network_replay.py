"""Clock, polarity, provenance and pre-replay exclusion tests for a single voltage clamp."""
import csv
from dataclasses import replace
from hashlib import sha256

import numpy as np
import pytest

from dn_sca_tus.full_network import (SynapticEvent,SynapticEventTable,load_synaptic_events,
                                    split_synaptic_events,summarize_synaptic_events)
from dn_sca_tus.full_network.cohort import Animal,Cohort
from dn_sca_tus.full_network.replay import (WAVEFORM_COLUMNS,load_current_waveform,
    make_synthetic_waveform,replay_current,synthesize_events)


def make_records():
    return [dict(animal_id="a",cell_id="c",recording_id="r",receptor="EPSC",condition="D_sham",
                 split="train",evidence_label="synthetic",preparation="synthetic",identity_status="confirmed",
                 clamp_mode="voltage_clamp",holding_mV=-60.,sign_convention="outward_positive",
                 record_start_ms=0.,record_stop_ms=.12,sample_interval_ms=.03,time_ms=i*.03,current_pA=x)
            for i,x in enumerate((10.,-30.,0.,20.))]


def write(tmp_path,rows,*,header=WAVEFORM_COLUMNS):
    file=tmp_path/"trace.csv"
    with file.open("w",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(header)
        for row in rows:
            writer.writerow([row[k] for k in header])
    return file


def events():
    a=SynapticEvent("a","c",.1,10.,.2,2.,"EPSC","synthetic","synthetic","r","train","D_sham")
    b=replace(a,event_time_ms=.5,peak_pA=30.)
    return SynapticEventTable((a,b),"generated","synthetic","synthetic")


def synth(table):
    return synthesize_events(table,animal_splits={"a":"train"},sample_interval_ms=.01,
                             duration_ms=2.,holding_mV=-60.,polarity=-1)


def test_load_hash_integrate_and_preserve_signed_charge(tmp_path):
    path=write(tmp_path,make_records())
    w=load_current_waveform(path,animal_splits={"a":"train"})
    assert w.source_sha256==sha256(path.read_bytes()).hexdigest()
    assert not w.current_pA.flags.writeable
    r=replay_current(w,dt_ms=.04,duration_ms=.12)
    np.testing.assert_allclose(r.mean_current_pA,[0.,-15.,15.],atol=1e-12)
    assert r.charge_pA_ms==pytest.approx(0.)
    with pytest.raises(ValueError):
        r.mean_current_pA.setflags(write=True)
    with pytest.raises(ValueError):
        replace(r,replay_sha256="0"*64).validate()


@pytest.mark.parametrize("fault",["duplicate_header","width","identity","duplicate_time","gap","changed_clock",
                                  "sign","mode","holding","mixed_animal","units","short","nonfinite","order"])
def test_malformed_raw_recording_rejected(tmp_path,fault):
    rows=make_records()
    header=WAVEFORM_COLUMNS
    if fault=="duplicate_header":
        header+=("current_pA",)
    if fault=="identity":
        for r in rows:
            r["identity_status"]="unknown"
    if fault=="duplicate_time":
        rows[1]["time_ms"]=0
    if fault=="gap":
        rows[2]["time_ms"]+=1.e-7
    if fault=="changed_clock":
        rows[2]["recording_id"]="r2"
    if fault=="sign":
        for r in rows:
            r["sign_convention"]="inward_positive"
    if fault=="mode":
        for r in rows:
            r["clamp_mode"]="current_clamp"
    if fault=="holding":
        for r in rows:
            r["holding_mV"]=""
    if fault=="mixed_animal":
        rows[-1]["animal_id"]="b"
    if fault=="units":
        header=tuple(k for k in header if k!="current_pA")
    if fault=="short":
        rows.pop()
    if fault=="nonfinite":
        rows[0]["current_pA"]=float("nan")
    if fault=="order":
        rows.reverse()
    path=write(tmp_path,rows,header=header)
    if fault=="width":
        with path.open("a") as f:
            f.write("a,b\n")
    with pytest.raises(ValueError):
        load_current_waveform(path,animal_splits={"a":"train","b":"train"})


@pytest.mark.parametrize("split",["held_out","pilot","internal_validation","final_confirmatory"])
def test_pre_decode_holdout_quarantine(tmp_path,split):
    rows=make_records()
    for r in rows:
        r.update(split=split,current_pA="never_decode")
    with pytest.raises(ValueError,match="forbidden"):
        load_current_waveform(write(tmp_path,rows),animal_splits={"a":split})


def test_cohort_rejects_hidden_condition_and_canonicalizes_alias(tmp_path):
    path=write(tmp_path,make_records())
    cohort=Cohort((Animal("mouse","litter","train","D_sham","batch",("a",)),))
    assert load_current_waveform(path,animal_splits=cohort).animal_id=="mouse"
    tus=Cohort((replace(cohort.animals[0],condition="D_TUS"),))
    with pytest.raises(ValueError,match="D_TUS"):
        load_current_waveform(path,animal_splits=tus)


def test_synaptic_table_cannot_retain_duplicate_events_or_fabricated_evidence():
    t=events()
    for bad in (replace(t,events=(t.events[0],)*2),
                replace(t,events=tuple(replace(e,evidence_label="animal-confirmatory") for e in t.events),
                        evidence_label="animal-confirmatory"),
                replace(t,events=tuple(replace(e,evidence_label="animal") for e in t.events),
                        evidence_label="animal")):
        with pytest.raises(ValueError):
            bad.validate()


def test_separate_clocks_never_implicitly_concatenated():
    t=events()
    a,b=t.events
    for changed in (replace(b,recording_id="next"),replace(b,receptor="IPSC"),
                    replace(b,event_time_ms=.1),replace(b,event_time_ms=2.),
                    replace(b,rise_ms=2.),replace(b,cell_id="c2"),replace(b,animal_id="a2")):
        with pytest.raises(ValueError):
            synth(replace(t,events=(a,changed)))
    heldout=split_synaptic_events(replace(t,events=tuple(replace(e,split=None) for e in t.events)),
                                  {"a":"held_out"})
    with pytest.raises(ValueError,match="forbidden"):
        summarize_synaptic_events(heldout["held_out"])


def test_synthetic_kernel_is_causal_additive_and_labelled():
    t=events()
    w=synth(t)
    x,y=[synth(replace(t,events=(e,))) for e in t.events]
    assert np.all(w.current_pA[:11]==0.)
    assert np.min(w.current_pA)<0.
    np.testing.assert_allclose(w.current_pA,x.current_pA+y.current_pA,atol=1e-12)
    assert w.source_kind=="synthetic_events" and w.event_count==2
    for polarity in (0,True,2):
        with pytest.raises(ValueError):
            synthesize_events(t,animal_splits={"a":"train"},sample_interval_ms=.01,
                              duration_ms=2.,holding_mV=-60.,polarity=polarity)


def test_future_samples_cannot_affect_finished_bins():
    waves=[make_synthetic_waveform([5.,-2.,0.,3.,x],sample_interval_ms=.03,
          receptor="IPSC",holding_mV=0.) for x in (-1000.,1000.)]
    outputs=[replay_current(w,dt_ms=.04,duration_ms=.12) for w in waves]
    assert outputs[0].replay_sha256==outputs[1].replay_sha256
    for duration in (.11,.16,0.,float("inf")):
        with pytest.raises(ValueError):
            replay_current(waves[0],dt_ms=.04,duration_ms=duration)


def test_real_data_cannot_be_authorized_by_an_unscoped_split_map(tmp_path):
    rows=make_records()
    for r in rows:
        r.update(evidence_label="animal",preparation="terminal_slice")
    with pytest.raises(ValueError,match="registry"):
        load_current_waveform(write(tmp_path,rows),animal_splits={"a":"train"})


def test_ingestion_conflict_cannot_be_hidden_by_absent_event_condition(tmp_path):
    e=tmp_path/"e.csv"
    e.write_text("animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,split,evidence_label\n"
                 "a,c,0.5,1,1,2,EPSC,train,synthetic\n")
    c=Cohort((Animal("a","l","train","H_sham","b"),))
    table=load_synaptic_events(e,source_kind="synthetic",evidence_label="synthetic",animal_splits=c)
    assert table.events[0].condition=="H_sham"
    assert table.source_sha256==sha256(e.read_bytes()).hexdigest()


def test_real_raw_drive_requires_registered_digest_and_matching_preparation(tmp_path):
    from dn_sca_tus.full_network import CurrentDrive,FullNetworkRunner,build_default_manifest
    from dn_sca_tus.full_network.cohort import Sample
    rows=make_records()
    for row in rows:
        row.update(evidence_label="animal",preparation="terminal_slice")
    cohort=Cohort((Animal("a","l","train","D_sham","b"),),"animal")
    path=write(tmp_path,rows)
    with pytest.raises(ValueError,match="registry"):
        load_current_waveform(path,animal_splits=cohort)
    sample=Sample("s","a","synaptic_current","terminal_slice",sha256(path.read_bytes()).hexdigest(),
                  "confirmed","animal","c","EPSC")
    waveform=load_current_waveform(path,registry=cohort.register((sample,)),sample_id="s")
    command=CurrentDrive(replay_current(waveform,dt_ms=.1,duration_ms=.1),"Lat_E_L",0,
                         registry=cohort.register((sample,)),sample_id="s")
    runner=FullNetworkRunner(build_default_manifest())
    r=runner.run("D_sham",current_drive=command,duration_ms=.5)
    assert not r.biological_validation and r.disease_status=="unparameterized_neutral"
    assert r.waveform_drive["registry_sha256"]==command.registry.sha256
    for alt in (replace(sample,source_sha256="e"*64),replace(sample,preparation="in_vivo"),
                replace(sample,identity_status="uncertain")):
        with pytest.raises(ValueError):
            runner.run("D_sham",current_drive=replace(command,registry=cohort.register((alt,))),duration_ms=.5)
    with pytest.raises(ValueError):
        runner.run("H_sham",current_drive=command,duration_ms=.5)


def test_delayed_replay_sign_pending_and_controlled_refractory_exclusion():
    from dn_sca_tus.full_network import CurrentDrive,FullNetworkRunner,build_default_manifest
    w=make_synthetic_waveform([-100000.]*10,sample_interval_ms=.1,receptor="EPSC",holding_mV=-60.)
    cmd=CurrentDrive(replay_current(w,dt_ms=.1,duration_ms=1.),"Lat_E_L",0)
    runner=FullNetworkRunner(build_default_manifest())
    r=runner.run("D_sham",duration_ms=1.,current_drive=cmd)
    info=r.waveform_drive
    assert info["scheduled_ticks"]==9 and info["pending_ticks"]==1
    assert info["pending_outward_pA_ms"]==-10000.
    assert info["refractory_excluded_inward_pA_ms"]>0
    assert info["applied_inward_pA_ms"]+info["refractory_excluded_inward_pA_ms"]==90000.
    for bad in (replace(cmd,onset_ms=.01),replace(cmd,population="Skin"),replace(cmd,local_id=1.5),
                replace(cmd,onset_ms=.1)):
        with pytest.raises(ValueError):
            runner.run("D_sham",duration_ms=1.,current_drive=bad)


def test_event_summary_duration_is_explicit_and_clock_is_unique():
    a=events()
    assert summarize_synaptic_events(a)["rows"][0]["event_frequency_hz"] is None
    b=replace(a,events=tuple(replace(e,record_start_ms=0.,record_stop_ms=100.) for e in a.events))
    summary=summarize_synaptic_events(b)["rows"][0]
    assert summary["event_frequency_hz"]==20.
    assert summary["interval_mean_ms"]==.4
    assert summary["interval_cv"] is None
    with pytest.raises(ValueError):
        replace(b,events=(b.events[0],replace(b.events[1],record_stop_ms=80.))).validate()


def test_alias_bridge_cannot_duplicate_same_event_after_partition():
    a,b=events().events
    table=replace(events(),events=(a,replace(a,animal_id="alt")))
    cohort=Cohort((Animal("a","l","train","D_sham","b",("alt",)),))
    with pytest.raises(ValueError,match="duplicate"):
        split_synaptic_events(table,cohort)


def test_obscured_later_holdout_blocks_entire_file_before_numeric_parsing(tmp_path):
    p=tmp_path/"mixed.csv"
    p.write_text("animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,split\n"
                 "a,c,SECRET,1,1,2,IPSC,train\nb,c,SECRET,1,1,2,IPSC,held_out\n")
    with pytest.raises(ValueError,match="forbidden"):
        load_synaptic_events(p,animal_splits={"a":"train","b":"held_out"})
