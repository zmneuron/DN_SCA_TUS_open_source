"""Synthetic command delivery, blind numeric payload and event-boundary controls."""
from dataclasses import replace
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import (CurrentDrive, FullNetworkRunner, SynapticEvent, SynapticEventTable,
    build_default_manifest, make_synthetic_waveform, replay_current, synthesize_events)
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.conditional import freeze_inputs, issue_inputs
from scripts.research.audit_network_conditional import fixture


def drive(values):
    w=make_synthetic_waveform(values,sample_interval_ms=.1,receptor="IPSC",holding_mV=0.)
    r=replay_current(w,dt_ms=.1,duration_ms=len(values)/10)
    return CurrentDrive(r,"Lat_E_L",0)


@pytest.mark.parametrize("amplitude",[100.,100.1,100.01,100.001])
def test_compensated_constant(amplitude):
    runner=FullNetworkRunner(build_default_manifest())
    info=runner.run("D_sham",duration_ms=500.5,current_drive=drive(np.full(5000,amplitude))).waveform_drive
    assert info["pending_ticks"]==0 and info["scheduled_ticks"]==5000
    assert abs(info["charge_balance_residual_pA_ms"])<=1e-9
    assert abs(info["absolute_charge_residual_pA_ms"])<=1e-9
    assert info["native_drive_verified"] and info["refractory_raster_verified"]
    assert info["native_waveform_sha256"]==info["command_sha256"]
    assert math.isclose(info["scheduled_inward_pA_ms"],-amplitude*500,abs_tol=1e-10,rel_tol=0.)


def test_cancelling_current_has_nonzero_absolute_integral_and_verified_refractory():
    x=np.tile([-10000.1,10000.1],100)
    info=FullNetworkRunner(build_default_manifest()).run("D_sham",duration_ms=20.5,
        current_drive=drive(x)).waveform_drive
    assert info["scheduled_inward_pA_ms"]==0.
    assert info["refractory_excluded_absolute_pA_ms"]>0.
    assert info["scheduled_absolute_pA_ms"]==pytest.approx(200002.,abs=1e-9,rel=0)
    assert abs(info["absolute_charge_residual_pA_ms"])<=1e-9
    assert info["scheduled_ticks"]==info["applied_ticks"]+info["refractory_excluded_ticks"]


@pytest.mark.parametrize("fault",["permutation","lost_zero","absent","wrong_cell","refractory",
                                  "absolute_sign","split_swap"])
def test_no_balanced_delivery_forgery(fault, monkeypatch, tmp_path):
    original=NeuralCircuit.advance
    old_charge=NeuralCircuit.waveform_charge

    def change(net,*args,**kw):
        gid,values=kw["step_current_pA"]
        if net._tick==0:
            if fault=="permutation":
                kw["step_current_pA"]=(gid,values[::-1].copy())
            if fault=="absent":
                kw["step_current_pA"]=None
            if fault=="wrong_cell":
                kw["step_current_pA"]=(gid+1,values)
        if fault=="lost_zero" and net._tick==5:
            kw["step_current_pA"]=None
        return original(net,*args,**kw)

    def charge(net):
        result=old_charge(net)
        if fault=="absolute_sign":
            result["applied_absolute_pA_ms"]*=-1.
        elif fault=="split_swap":
            result["applied_absolute_pA_ms"]-=1.
            result["refractory_excluded_absolute_pA_ms"]+=1.
        elif fault=="refractory":
            result["applied_inward_pA_ms"]-=1.
            result["refractory_excluded_inward_pA_ms"]+=1.
        return result

    monkeypatch.setattr(NeuralCircuit,"advance",change)
    monkeypatch.setattr(NeuralCircuit,"waveform_charge",charge)
    output=tmp_path/"bad.json"
    with pytest.raises((RuntimeError,ArithmeticError,ValueError)):
        FullNetworkRunner(build_default_manifest()).run("H_sham",duration_ms=1.,
            current_drive=drive([-4.,2.,2.,0.,0.,0.,0.,0.,0.]),output=output)
    assert not output.exists()


@pytest.mark.parametrize("values",[[True,1.,0.],np.ma.masked_array([1.,2.],mask=[False,True])])
def test_no_boolean_or_missing_measurements(values):
    with pytest.raises(ValueError):
        drive(values)


def test_zero_peak_does_not_enter_frequency():
    e=SynapticEvent("a","b",.5,0.,.2,2.,"EPSC")
    with pytest.raises(ValueError):
        e.validate()


@pytest.mark.parametrize("start,span",[(0.,2.),(.1,1.),(-.1,1.)])
def test_declared_window_no_silent_extrapolation(start,span):
    e=SynapticEvent("a","b",.5,12.,.2,2.,"EPSC","synthetic","synthetic","r","train","D_sham",0.,1.)
    table=SynapticEventTable((e,),"synthetic","synthetic","synthetic")
    with pytest.raises(ValueError):
        synthesize_events(table,animal_splits={"a":"train"},sample_interval_ms=.01,start_ms=start,
                          duration_ms=span,holding_mV=-60.,polarity=-1)


@pytest.mark.parametrize("offset",[5e-9,-5e-9,2e-8])
def test_rate_is_reconstructed_from_counts_and_cannot_carry_a_group_code(tmp_path,offset):
    def edit(i,n,rows):
        if n==1 and i%2==0:
            for row in rows:
                if row["feature"]=="event_rate":
                    row["value"]+=offset
    reg,options,shared,files,_,_=fixture(tmp_path,edit=edit)
    pin=freeze_inputs(reg,**options,**shared)
    if abs(offset)>1e-8:
        with pytest.raises(ValueError):
            issue_inputs(reg,**shared,plan_sha256=pin,files=files)
    else:
        packet=issue_inputs(reg,**shared,plan_sha256=pin,files=files)
        assert sorted(row["EPSC.event_rate"] for row in packet["rows"].values())==[3.,4.,5.,6.]
