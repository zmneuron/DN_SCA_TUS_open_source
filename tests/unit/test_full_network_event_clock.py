"""Synthetic event binning must be separable from exchange and membrane clocks."""
from dataclasses import replace
from fractions import Fraction as Q
from types import SimpleNamespace
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.tus import ExposureSchedule
from scripts.research.audit_network_delivery import expected


MANIFEST=build_default_manifest()
SPEC=next(r for r in MANIFEST.tus_routes if r.route=="direct_lcn")
EXP=AcousticExposure("direct_lcn",500.,480.,1370.,.37,"Lat_E_L",.015,1.975)
GAIN=1e-5


def isolated(dt,bin_ms=.1,exchange=.5,exp=EXP,gain=GAIN,gid=3):
    steps=round(exchange/dt)
    blocks=round(2/exchange)
    net=SimpleNamespace(population_gids=lambda _:np.array([gid]))
    history=[]
    def inject(pop,local,ahead,port,weight):
        assert pop==exp.target_population and local==port==0 and 0<ahead<=steps
        history.append((Q(str(dt))*(net._tick+ahead),weight))
        return gid
    net.inject=inject
    schedule=ExposureSchedule(SPEC,exp,gain,dt,steps,blocks,event_step_ms=bin_ms)
    for i in range(blocks):
        net._tick=i*steps
        schedule.deliver(net,i)
    return history,schedule


@pytest.mark.parametrize("exchange",[.1,.5,1.,2.])
@pytest.mark.parametrize("exp",[EXP,replace(EXP,pulse_repetition_hz=1000.,duty_cycle=1.),
    replace(EXP,pulse_repetition_hz=14090.,duty_cycle=.07,onset_ms=.2,stop_ms=2.)])
def test_absolute_arrival_times_and_peaks_on_three_neural_grids(exchange,exp):
    reference=expected(2.,.1,exp,GAIN)
    calls,hashes=[],[]
    for dt in (.1,.05,.025):
        seen,s=isolated(dt,exchange=exchange,exp=exp)
        report=s.receipt()
        assert [t for t,w in seen]==[Q(k,10) for k in reference]
        assert [w for t,w in seen]==pytest.approx(list(reference.values()),rel=1e-13,abs=0)
        clock=report["event_clock"]
        assert clock["step_ms"]==.1 and clock["neural_steps_per_bin"]==round(.1/dt)
        assert clock["mode"]=="explicit" and report["pending_events_per_cell"]==int(20 in reference)
        assert report["pending_peak_nS_per_cell"]==pytest.approx(reference.get(20,0),rel=1e-13,abs=0)
        assert report["integrated_events_per_cell"]==len(reference)-int(20 in reference)
        calls.append(seen)
        hashes.append(clock["physical_event_sha256"])
    assert calls[0]==calls[1]==calls[2] and len(set(hashes))==1


@pytest.mark.parametrize("bin_ms",[True,".1",0,-.1,math.nan,math.inf,.01,.07,.15,.6,.1+1e-16])
def test_bad_clock_fails_before_backend(bin_ms,monkeypatch):
    def forbidden(*args,**kwargs):
        pytest.fail("invalid clock reached backend")
    monkeypatch.setattr(FullNetworkRunner,"_backend",forbidden)
    with pytest.raises(ValueError,match="event"):
        FullNetworkRunner(MANIFEST,dt_ms=.025).run("D_TUS",duration_ms=2.,exposure=EXP,
            tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True,tus_event_step_ms=bin_ms)


def test_clock_requires_an_exposure_and_zero_gain_is_not_a_pulse():
    with pytest.raises(ValueError):
        FullNetworkRunner(MANIFEST,dt_ms=.05).run("D_sham",duration_ms=.5,tus_event_step_ms=.1)
    calls,schedule=isolated(.05,gain=0.)
    r=schedule.receipt()
    assert not calls and r["on_ms"]>0 and not r["scheduled_events_per_cell"]


@pytest.mark.parametrize("dt",[.1,.05,.025])
@pytest.mark.parametrize("solver",["euler","exponential_midpoint"])
def test_unset_and_equal_event_steps_preserve_every_native_field(dt,solver):
    engine=FullNetworkRunner(MANIFEST,dt_ms=dt,mode="MP",membrane_solver=solver)
    args=dict(duration_ms=2.,exposure=EXP,tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True,record_inputs=True,
              observation_start_ms=.5)
    a,_=engine.run_raw("D_TUS",**args)
    b,_=engine.run_raw("D_TUS",**args,tus_event_step_ms=dt)
    assert a.exposure_delivery["event_clock"]["mode"]=="neural_step"
    clock=dict(a.exposure_delivery["event_clock"],mode="explicit")
    assert dict(a.exposure_delivery,event_clock=clock)==b.exposure_delivery
    assert replace(a,exposure_delivery=b.exposure_delivery)==b


@pytest.mark.parametrize("solver",["euler","exponential_midpoint"])
def test_actual_isolated_alpha_and_boundaries(solver):
    calls=expected(2.,.1,EXP,GAIN)
    values=[]
    for dt in (.1,.05,.025):
        engine=FullNetworkRunner(MANIFEST,dt_ms=dt,mode="MP",exchange_ms=.1,membrane_solver=solver)
        backend=engine._backend({p.backend_name:0. for p in MANIFEST.pathways})
        try:
            gid=backend.population_gids("Lat_E_L")[0]
            tau=backend._fp[gid,7]
            s=ExposureSchedule(SPEC,EXP,GAIN,dt,round(.1/dt),20,
                               event_step_ms=.1,verify_native=True)
            points=[]
            for i in range(20):
                s.deliver(backend,i)
                backend.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
                actual=backend.state(gid)["g_ex_nS"]
                xs=[(w,(i+1-t)*.1/tau) for t,w in calls.items() if t<=i+1]
                ref=math.fsum(w*x*math.exp(1-x) for w,x in xs)
                assert abs(actual-ref)<=1e-10
                points.append(actual)
            assert s.receipt(backend)["native_injection_count"]==225*len(calls)
            values.append(points)
        finally:
            backend.close()
    np.testing.assert_allclose(values[1:],np.tile(values[0],(2,1)),rtol=0,atol=1e-10)


@pytest.mark.parametrize("fault",["early","late","weight","port","target"])
def test_changed_native_call_rejected_on_coarse_event_clock(monkeypatch,fault):
    real=NeuralCircuit.inject
    def changed(self,pop,i,ahead,port,w):
        if self._tick==0 and i==0 and ahead==4:
            ahead+=int(fault=="late")-int(fault=="early")
            w*=2 if fault=="weight" else 1
            i+=int(fault=="target")
            port+=int(fault=="port")
        return real(self,pop,i,ahead,port,w)
    monkeypatch.setattr(NeuralCircuit,"inject",changed)
    with pytest.raises((ValueError,RuntimeError)):
        FullNetworkRunner(MANIFEST,dt_ms=.025).run("D_TUS",duration_ms=2.,exposure=EXP,
            tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True,tus_event_step_ms=.1)


@pytest.mark.parametrize("fault",["stride","peak","tick"])
def test_history_cannot_be_relabelled(fault):
    _,s=isolated(.025)
    if fault=="stride":
        s.event_stride=2
    elif fault=="peak":
        s.peaks[0]=math.nextafter(s.peaks[0],math.inf)
    else:
        s.arrival_ticks[0]-=1
    with pytest.raises(RuntimeError):
        s.receipt()


def test_identity_is_driven_by_the_actual_spatial_event_list():
    def fingerprint(**kw):
        return isolated(.025,**kw)[1].receipt()["event_clock"]["physical_event_sha256"]
    x=fingerprint()
    assert x==fingerprint(exchange=.1)==fingerprint(exp=replace(EXP,carrier_frequency_khz=999.))
    assert x!=fingerprint(gid=4) and x!=fingerprint(gain=2*GAIN) and x!=fingerprint(bin_ms=.05)
