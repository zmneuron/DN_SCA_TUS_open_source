"""Synthetic source files probing the biological path. No actual mouse recordings."""
import csv
from dataclasses import replace
from hashlib import sha256
import pytest

from dn_sca_tus.full_network import (CurrentDrive, event_times_for_replay, load_current_waveform,
    load_synaptic_events, make_synthetic_waveform, replay_current, split_synaptic_events, summarize_synaptic_events,
    SynapticEvent, SynapticEventTable)
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


class Backend:
    dt_ms=.1
    def population_gids(self,population):
        return [123]


def fixture(tmp_path, kind, *, label="animal", split="train", condition="D_sham", duplicate=False):
    cohort=Cohort((Animal("a","l",split,condition,"b",("alt",)),),label)
    path=tmp_path/f"{kind}.csv"
    if kind=="synaptic_current":
        with path.open("w",newline="") as handle:
            out=csv.writer(handle)
            out.writerow(WAVEFORM_COLUMNS)
            out.writerow(["alt","c1","rec","EPSC",condition,split,label,"terminal_slice",
                          "confirmed","voltage_clamp",-60.,"outward_positive",0.,.1,.1,0.,5.])
    else:
        content=("animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,evidence_label,recording_id\n"
                 f"alt,c1,1,5,.5,2,EPSC,{label},rec\n")
        if duplicate:
            content+=f"a,Ｃ１,1,5,.5,2,EPSC,{label},rec\n"
        path.write_text(content)
    sample=Sample("s","a",kind,"terminal_slice",sha(path),"confirmed",label,"c1","EPSC")
    return path,cohort.register((sample,))


@pytest.mark.parametrize("fault",["array_and_hash","cell_id","recording_id","receptor","holding_mV","origin",
                                   "changed_file","missing_file","synthetic_forgery"])
def test_drive_requires_rebinning_original(tmp_path,fault):
    path,registry=fixture(tmp_path,"synaptic_current",label="engineering")
    original=load_current_waveform(path,registry=registry,sample_id="s")
    r=replay_current(original,dt_ms=.1,duration_ms=.1)
    command=CurrentDrive(r,"Lat_E_L",0,registry=registry,sample_id="s")
    gid,trace,info=command.plan(Backend(),"D_sham",.2)
    assert gid==123 and trace.tolist()==[0.,-5.] and info["recording"]["original_rebinned"]
    other=replay_current(make_synthetic_waveform([-99.],sample_interval_ms=.1,receptor="EPSC",
                         holding_mV=-60.),dt_ms=.1,duration_ms=.1)
    if fault=="array_and_hash":
        r=replace(r,mean_current_pA=other.mean_current_pA,replay_sha256=other.replay_sha256)
    if fault in {"cell_id","recording_id"}:
        r=replace(r,**{fault:"other"})
    if fault=="receptor":
        r=replace(r,receptor="IPSC")
    if fault=="holding_mV":
        r=replace(r,holding_mV=-50.)
    if fault=="origin":
        r=replace(r,_source=None)
    if fault=="changed_file":
        path.write_bytes(path.read_bytes()+b"\n")
    if fault=="missing_file":
        path.rename(tmp_path/"moved.csv")
    if fault=="synthetic_forgery":
        r=replace(other,source_kind="raw_csv",animal_id="a",condition="D_sham",
                  evidence_label="animal",preparation="terminal_slice",source_sha256=original.source_sha256)
    with pytest.raises(ValueError):
        replace(command,replay=r).plan(Backend(),"D_sham",.2)


@pytest.mark.parametrize("kind", ["synaptic_current","synaptic_events"])
@pytest.mark.parametrize("split,condition", [
 ("train","D_TUS"), ("calibration","D_TUS"), ("held_out","H_sham"), ("final_confirmatory","D_sham")])
def test_access_refused_before_physical_open(tmp_path,kind,split,condition):
    path,registry=fixture(tmp_path,kind,split=split,condition=condition)
    path.rename(tmp_path/"hidden.csv")
    loader=load_current_waveform if kind=="synaptic_current" else load_synaptic_events
    with pytest.raises(ValueError,match="forbidden"):
        loader(path,registry=registry,sample_id="s")


@pytest.mark.parametrize("label",["public-neighbor","animal"])
def test_animal_events_bound_to_immutable_original(tmp_path,label):
    path,registry=fixture(tmp_path,"synaptic_events",label=label)
    with pytest.raises(ValueError):
        load_synaptic_events(path,animal_splits=registry.cohort)
    table=load_synaptic_events(path,registry=registry,sample_id="s")
    assert summarize_synaptic_events(table)["rows"][0]["peak_mean_pA"]==5.
    assert table.animals==("a",)
    assert split_synaptic_events(table,registry.cohort)["train"].events==table.events
    with pytest.raises(ValueError):
        split_synaptic_events(table,{"a":"train"})
    edited=replace(table,events=(replace(table.events[0],peak_pA=8.),))
    with pytest.raises(ValueError):
        summarize_synaptic_events(edited)
    path.write_text("wrong")
    with pytest.raises(ValueError):
        event_times_for_replay(table,animal_id="a",cell_id="c1",receptor="EPSC")


def test_aliased_duplicate_recording_cannot_inflate_counts(tmp_path):
    path,registry=fixture(tmp_path,"synaptic_events",duplicate=True)
    with pytest.raises(ValueError,match="duplicate"):
        load_synaptic_events(path,registry=registry,sample_id="s")


def test_waveform_identity_is_canonical_and_original_is_retained(tmp_path):
    path, registry = fixture(tmp_path, "synaptic_current")
    path.write_text(path.read_text().replace(",c1,", ",Ｃ１,"))
    sample = replace(registry.resolve("s"), source_sha256=sha(path))
    registry = registry.cohort.register([sample])
    waveform = load_current_waveform(path, registry=registry, sample_id="s")
    assert waveform.cell_id == "c1" and waveform.reported_cell_id == "Ｃ１"
    replay = replay_current(waveform, dt_ms=.1, duration_ms=.1)
    assert replay.receipt()["reported_cell_id"] == "Ｃ１"
    with pytest.raises(ValueError):
        replace(replay, reported_cell_id="c1").validate()


def test_pending_and_handcrafted_measurements_have_no_export(tmp_path):
    path=tmp_path/"unknown.csv"
    path.write_text("animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor\n"
                    "alt,c,1,SECRET,.2,2,EPSC\n")
    with pytest.raises(ValueError,match="registry"):
        load_synaptic_events(path)
    event=SynapticEvent("alt","c",1,30,.2,2,"EPSC",evidence_label="animal")
    table=SynapticEventTable((event,),"unknown","future_experiment","animal")
    with pytest.raises(ValueError):
        event_times_for_replay(table,animal_id="alt",cell_id="c",receptor="EPSC")
