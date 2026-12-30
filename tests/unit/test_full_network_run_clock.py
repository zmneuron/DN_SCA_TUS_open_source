"""Adversarial one- and two-block checks for the runner and native clock."""
from dataclasses import replace
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.tus import ExposureSchedule

M=build_default_manifest()
SPEC=next(route for route in M.tus_routes if route.route=="direct_lcn")
EXP=AcousticExposure("direct_lcn",500.,480.,1000.,1.,"Lat_E_L")
GAIN=1e-5


@pytest.mark.parametrize("key,value",[
    ("dt_ms",.05),("exchange_ms",1.),("mode","MR"),("seed",999),
    ("ticks_per_block",3),("membrane_solver","exponential_midpoint"),("manifest",None)])
def test_public_settings_cannot_change_between_runs(key,value):
    runner=FullNetworkRunner(M,dt_ms=.1,seed=321082)
    with pytest.raises(AttributeError):
        setattr(runner,key,value)


@pytest.mark.parametrize("tamper",["seed","mode","dt_ms"])
def test_mutating_callback_cannot_create_receipt(tmp_path,tamper):
    runner=FullNetworkRunner(M,seed=321082)
    path=tmp_path/"contradiction.json"
    def command(t):
        setattr(runner,tamper,{"seed":999,"mode":"MR","dt_ms":.05}[tamper])
        return np.zeros(4),0.,np.zeros((4,4)),np.zeros(4)
    with pytest.raises((AttributeError,ValueError,RuntimeError)):
        runner.run("D_sham",duration_ms=.5,output=path,input_provider=command)
    assert not path.exists()


@pytest.mark.parametrize("dt", [.1,.05,.025])
@pytest.mark.parametrize("mode", ["M0","MR","MP"])
def test_consistent_interval_and_delivered_ticks(dt,mode):
    r=FullNetworkRunner(M,dt_ms=dt,mode=mode,seed=321082).run(
        "D_TUS",duration_ms=1.,record_inputs=True,observation_start_ms=.5,
        exposure=EXP,tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True)
    n=round(1./dt)
    assert r.exposure_delivery["integrated_events_per_cell"]==n-1
    assert r.exposure_delivery["pending_events_per_cell"]==1
    assert r.exposure_delivery["complete_block_sequence"] is True
    assert r.command_clock["native_run_verified"] is True
    assert r.command_clock["native_end_tick"]==n
    assert r.command_clock["native_start_window_tick"]==n//2
    assert r.port_observation["source_split"]["start_tick"]==n//2
    assert r.exposure_delivery["declared_bins_verified"] is True


@pytest.mark.parametrize("fault",["dt","exchange","seed","solver","mode","reset","reset_twice","transient_mode"])
def test_incompatible_native_execution_does_not_produce_success(monkeypatch,tmp_path,fault):
    original=FullNetworkRunner._backend
    runner=FullNetworkRunner(M,seed=321082)
    applied=[]
    def setup(self,*args,**kwargs):
        other={"dt":dict(dt_ms=.05),"exchange":dict(exchange_ms=1.),"seed":dict(seed=2),
               "mode":dict(mode="MR"),"solver":dict(membrane_solver="exponential_midpoint")}
        if fault in other:
            alt=FullNetworkRunner(M,**{"seed":321082,**other[fault]})
            return original(alt,*args,**kwargs)
        net=original(self,*args,**kwargs)
        reset=net.begin_terminal_window
        if fault=="reset":
            net.begin_terminal_window=lambda:None
        if fault=="reset_twice":
            net.begin_terminal_window=lambda:(reset(),reset())
        if fault=="transient_mode":
            real=net.advance
            def advance(*args,**kwargs):
                net.mode="MR" if net._tick==2 else "MP"
                applied.append(net.mode)
                return real(*args,**kwargs)
            net.advance=advance
        return net
    monkeypatch.setattr(FullNetworkRunner,"_backend",setup)
    path=tmp_path/"bad.json"
    with pytest.raises((ValueError,RuntimeError)):
        runner.run("D_sham",duration_ms=1.,observation_start_ms=.5,output=path,
                   input_provider=lambda t:(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4)))
    if fault=="transient_mode":
        assert applied==["MP","MP","MR"]+["MP"]*7
    assert not path.exists()


@pytest.mark.parametrize("override", [dict(duration_ms=1.-1e-10),dict(observation_start_ms=.5-1e-10)])
def test_fractional_ticks_not_mislabelled(override):
    with pytest.raises(ValueError):
        FullNetworkRunner(M).run("H_sham",**{"duration_ms":1.,**override})


def mock():
    return SimpleNamespace(_tick=0,population_gids=lambda _:np.array([0]),inject=lambda *args:0)


@pytest.mark.parametrize("blocks",[(0,0,2),(0,1,1,2),(1,0,2),(0,1),(0,1,2,3),(-1,0,1,2),(False,1,2)])
@pytest.mark.parametrize("exposure",[None,replace(EXP,stop_ms=1.)])
def test_duplicate_skipped_extra_or_unobserved_block_fails(blocks,exposure):
    s=ExposureSchedule(SPEC,exposure,GAIN if exposure else 0.,.1,5,3)
    net=mock()
    with pytest.raises((ValueError,RuntimeError)):
        for block in blocks:
            net._tick=block*5
            s.deliver(net,block)
        s.receipt()


def test_partial_failure_consumes_schedule():
    net=mock()
    schedule=ExposureSchedule(SPEC,EXP,GAIN,.1,5,1)
    net.inject=lambda *args:(_ for _ in ()).throw(RuntimeError("failed injection"))
    with pytest.raises(RuntimeError):
        schedule.deliver(net,0)
    net.inject=lambda *args:0
    with pytest.raises(RuntimeError):
        schedule.deliver(net,0)


@pytest.mark.parametrize("fault",["arrival","peak","centroid","pending","first","onset"])
def test_history_must_match_declared_gate(fault):
    net=mock()
    schedule=ExposureSchedule(SPEC,EXP,GAIN,.1,5,1)
    schedule.deliver(net,0)
    if fault=="arrival": schedule.arrival_ticks[1]=3
    if fault=="peak": schedule.peaks[0]=.0011
    if fault=="centroid": schedule.weighted_ticks=0
    if fault=="pending": schedule.pending=0.
    if fault=="first": schedule.first_arrival=2
    if fault=="onset": schedule.onset=1
    with pytest.raises((ValueError,RuntimeError)):
        schedule.receipt()


@pytest.mark.parametrize("tau",[5e-5,1e50])
@pytest.mark.parametrize("field",["tau_ex_ms","tau_in_ms","tau_mf_slow_ms"])
@pytest.mark.parametrize("solver",["euler","exponential_midpoint"])
def test_unrepresentable_alpha_shape_rejected_early(tau,field,solver):
    with pytest.raises(ValueError,match="alpha"):
        net=NeuralCircuit(intrinsic_overrides={"Lat_E_L":{field:tau}},membrane_solver=solver)
        net.close()


def test_positive_weight_zero_sampled_area_is_not_effective():
    with pytest.raises((ValueError,FloatingPointError)):
        FullNetworkRunner(M).run("D_TUS",duration_ms=.5,
            exposure=replace(EXP,pressure_pa=1.),tus_gain_nS_per_pa=5e-323,
            synthetic_opt_in=True)


@pytest.mark.parametrize("t0,t1",[(.3,.1+.2),(0.,.1+.2),(0.,math.nextafter(.3,0.)),
                                    (math.nextafter(.3,0.),.4)])
def test_unresolvable_positive_sliver_or_gap_is_rejected(t0,t1):
    with pytest.raises(ValueError):
        s=ExposureSchedule(SPEC,replace(EXP,onset_ms=t0,stop_ms=t1),GAIN,.1,5,1)
        s.deliver(mock(),0)
        s.receipt()


@pytest.mark.parametrize("t0,t1,n",[(0.,.3,3),(.3,.300001,1),(.3,.5,2)])
def test_resolvable_declarations_retained(t0,t1,n):
    s=ExposureSchedule(SPEC,replace(EXP,onset_ms=t0,stop_ms=t1),GAIN,.1,5,1)
    s.deliver(mock(),0)
    assert s.receipt()["scheduled_events_per_cell"]==n
