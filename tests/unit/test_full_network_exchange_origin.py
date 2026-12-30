"""Intervention names are never evidence of a matched recording or an active drive."""
from dataclasses import replace

import pytest

from dn_sca_tus.full_network import (AcousticExposure, CurrentDrive, NetworkState,
    build_default_manifest, four_network_exchange, make_synthetic_waveform, replay_current)
from dn_sca_tus.full_network import mechanism


def cmd(owner="x", record="a", cell="c", holding=-60., receptor="EPSC", values=None):
    w=make_synthetic_waveform([-50.,-80.,0.,0.] if values is None else values,
        sample_interval_ms=.1, receptor=receptor, holding_mV=holding, animal_id=owner,
        cell_id=cell, recording_id=record)
    return CurrentDrive(replay_current(w, dt_ms=.1, duration_ms=.4), "Lat_E_L", 0)


def arm(drive=None):
    return NetworkState("axis", {}, {}, current_drive=drive)


def active(drive=None):
    exposure=AcousticExposure("direct_lcn",1.,480.,1000.,.5,"Lat_E_L")
    return replace(arm(drive),tus_route="direct_lcn",exposure=exposure,tus_gain_nS_per_pa=.01,
                   synthetic_opt_in=True)


def compare(d,u,mode=None,**kwargs):
    if mode is not None:
        kwargs["comparison_mode"]=mode
    return four_network_exchange(build_default_manifest(),duration_ms=1.,disease_input=d,tus_input=u,
        disease_intrinsic={},tus_intrinsic={},**kwargs)


def test_default_must_disclose_cross_source_and_double_sham():
    result=compare(arm(cmd()),arm(cmd("y",record="b",values=[-350.,-380.,-300.,-300.])))
    audit=result.input_comparison
    assert audit["mode"]=="engineering" and audit["both_sham"]
    assert {"animal_id","recording_id","command_sha256"} <= set(audit["replay_differences"])
    assert not audit["identical_replay"] and not audit["isolated_synthetic_exposure"]
    assert not audit["paired_animals"] and not audit["treatment_inference"]
    assert audit["arms"]["D"]["mean_outward_pA"]==-32.5
    assert audit["arms"]["U"]["mean_outward_pA"]==-332.5


def test_exact_same_replay_without_other_changes_closes_spike_digest():
    result=compare(arm(cmd()),arm(cmd()),"same_replay")
    assert result.input_comparison["identical_replay"]
    assert result.input_comparison["both_sham"]
    assert not result.input_comparison["treatment_inference"]
    assert len({r["spike_sha256"] for r in result.state_receipts.values()})==1
    assert [result.delta_input,result.delta_intrinsic,result.delta_total,result.interaction]==[0.]*4


@pytest.mark.parametrize("other",[
    None, cmd("y"),cmd(record="other"),cmd(cell="different"),cmd(holding=-45.),cmd(receptor="IPSC"),
    cmd(values=[-80.,-50.,0.,0.]),replace(cmd(),local_id=1),replace(cmd(),onset_ms=.1)])
def test_same_replay_refuses_unmatched_sources_or_schedules(other):
    with pytest.raises(ValueError):
        compare(arm(cmd()),arm(other),"same_replay")


@pytest.mark.parametrize("drive",[None,cmd()])
def test_only_active_exposure_changed(drive):
    result=compare(arm(drive),active(drive),"isolated_synthetic_exposure")
    audit=result.input_comparison
    assert audit["isolated_synthetic_exposure"] and not audit["both_sham"]
    assert audit["arms"]["U"]["integrated_peak_sum_nS_per_cell"]>0.
    assert not audit["treatment_inference"]


@pytest.mark.parametrize("fault",["sham","zero","pending","path","one_arm","other_target","natural","treatment"])
def test_refuse_unisolated_or_unearned_exposure_claim(fault):
    d=arm()
    u=active()
    mode="isolated_synthetic_exposure"
    if fault=="sham":
        u=d
    if fault=="zero":
        u=replace(u,tus_gain_nS_per_pa=0.)
    if fault=="pending":
        u=replace(u,exposure=replace(u.exposure,onset_ms=.9))
    if fault=="path":
        u=replace(u,pathway_overrides={"purkinje_to_dn_excitatory_glutamatergic":1.1})
    if fault=="one_arm":
        u=active(cmd())
    if fault=="other_target":
        d=arm(cmd())
        u=active(replace(cmd(),local_id=1))
    if fault=="natural":
        d=u
    if fault=="treatment":
        mode="paired_treatment"
    with pytest.raises(ValueError):
        compare(d,u,mode)


@pytest.mark.parametrize("fault",["hash","record","outside","delivery","route","firing"])
def test_inconsistent_receipt_cannot_pass_axis_check(fault,monkeypatch):
    original=mechanism._run_state
    def corrupt(manifest,state,**kw):
        row,dose=original(manifest,state,**kw)
        if state.name=="DU":
            r=row["receipt"]
            if fault=="hash":
                r["waveform_drive"]["command_sha256"]="0"*64
            if fault=="record":
                r["waveform_drive"]["recording"]["recording_id"]="changed"
            if fault=="outside":
                r["external_input_sha256"]="0"*64
            if fault=="delivery":
                r["exposure_delivery"]["integrated_peak_sum_nS_per_cell"]=1.
            if fault=="route":
                r["tus_route"]="direct_lcn"
            if fault=="firing":
                r["spike_sha256"]="0"*64
        return row,dose
    monkeypatch.setattr(mechanism,"_run_state",corrupt)
    with pytest.raises((ValueError,RuntimeError)):
        compare(arm(cmd()),arm(cmd()))
