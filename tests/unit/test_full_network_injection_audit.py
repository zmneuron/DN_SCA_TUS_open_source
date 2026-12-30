"""Raw queue receipts count native calls, not just desired gate times."""
from dataclasses import replace
from fractions import Fraction as Q

import pytest

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.tus import ExposureSchedule
from scripts.research.audit_network_delivery import expected

BASE=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L")


def run(exp=BASE, duration=2., gain=1e-5, **kw):
    return FullNetworkRunner(build_default_manifest()).run("D_TUS",duration_ms=duration,
        exposure=exp,tus_gain_nS_per_pa=gain,synthetic_opt_in=True,**kw).exposure_delivery


@pytest.mark.parametrize("freq,duty,onset,stop",[
    (1000.,.5,0.,2.),(1000.,1.,.025,1.05),(1370.,.075,.01,1.6),
    (30700.,.3,0.,1.55),(1000.,.1,1.9,2.),(700.,.5,.35,1.943)])
def test_physical_onsets_and_observed_native_arrivals_are_distinct(freq,duty,onset,stop):
    exp=replace(BASE,pulse_repetition_hz=freq,duty_cycle=duty,onset_ms=onset,stop_ms=stop)
    r=run(exp)
    duration=Q(1000)/Q(str(freq))
    x=Q(str(onset))
    times=[]
    while x<Q(str(stop)):
        times.append((x,min(x+duration*Q(str(duty)),Q(str(stop)))))
        x+=duration
    assert r["cycle_starts"]==len(times)
    assert r["gate_onsets"]==(1 if duty==1 else len(times))
    centroid=sum((b*b-a*a)/2 for a,b in times)/sum(b-a for a,b in times)
    assert r["continuous_time_centroid_ms"]==pytest.approx(float(centroid),rel=1e-13,abs=0.)
    assert r["native_queue_verified"] is True
    bins=expected(2.,.1,exp,1e-5)
    assert r["native_injection_count"]==225*len(bins)
    assert r["integrated_events_per_cell"]==sum(t<20 for t in bins)
    for field,limit in (("scheduled_peak_centroid_ms",21),("integrated_peak_centroid_ms",20)):
        kept={t:x for t,x in bins.items() if t<limit}
        if kept:
            assert r[field]==pytest.approx(sum(t*.1*x for t,x in kept.items())/sum(kept.values()),abs=1e-13)
        else:
            assert r[field] is None


def test_no_gain_cannot_be_conflated_with_no_periods():
    r=run(gain=0.)
    assert r["cycle_starts"]==r["gate_onsets"]==2
    assert r["native_injection_count"]==r["integrated_events_per_cell"]==0
    assert r["scheduled_peak_centroid_ms"] is None and r["continuous_time_centroid_ms"]==.75
    r=FullNetworkRunner(build_default_manifest()).run("H_sham",duration_ms=1.).exposure_delivery
    assert r["gate_onsets"]==0 and r["continuous_time_centroid_ms"] is None and r["native_queue_verified"]


def test_analytic_scheduler_has_no_native_confirmation():
    manifest=build_default_manifest()
    spec=next(s for s in manifest.tus_routes if s.route=="sham")
    r=ExposureSchedule(spec,None,0.,.1,5,1).receipt()
    assert not r["native_queue_verified"] and r["native_injection_count"] is None


@pytest.mark.parametrize("fault",["first","wrong_id","receptor","time","weight","twice","pending","false_gid"])
def test_forged_injection_receipt_rejected(fault,monkeypatch,tmp_path):
    real=NeuralCircuit.inject
    def replace_call(net,pop,i,ahead,receptor,w):
        gid=int(net._lookup[pop][i])
        if net._tick==0 and i==0 and ahead==1:
            if fault=="first":
                return gid
            if fault=="wrong_id":
                real(net,pop,1,ahead,receptor,w)
                return gid
            if fault=="receptor":
                receptor=1
            if fault=="time":
                ahead+=1
            if fault=="weight":
                w*=2
            if fault=="twice":
                real(net,pop,i,ahead,receptor,w)
            if fault=="false_gid":
                real(net,pop,i,ahead,receptor,w)
                return gid+1
        if fault=="pending" and net._tick==15 and i==224 and ahead==5:
            return gid
        return real(net,pop,i,ahead,receptor,w)
    monkeypatch.setattr(NeuralCircuit,"inject",replace_call)
    output=tmp_path/"forged.json"
    with pytest.raises((ValueError,RuntimeError)):
        run(replace(BASE,duty_cycle=1.),output=output)
    assert not output.exists()


def test_unexpected_gate_without_exposure_detected(monkeypatch):
    advance=NeuralCircuit.advance
    def extra(net,*args,**kw):
        if not net._tick:
            net.inject("Lat_E_L",0,1,0,.05)
        return advance(net,*args,**kw)
    monkeypatch.setattr(NeuralCircuit,"advance",extra)
    with pytest.raises(RuntimeError):
        FullNetworkRunner(build_default_manifest()).run("D_sham",duration_ms=1.)


def test_positive_pressure_times_positive_gain_may_not_silently_underflow_to_zero():
    with pytest.raises(ValueError):
        run(replace(BASE,pressure_pa=1e-200),gain=1e-200)


@pytest.mark.parametrize("roster",["empty","cut"])
def test_scheduled_population_cannot_be_its_own_only_address_reference(monkeypatch,roster):
    gids=NeuralCircuit.population_gids
    def drop(net,pop):
        values=gids(net,pop)
        return values[:0 if roster=="empty" else -1] if pop=="Lat_E_L" else values
    monkeypatch.setattr(NeuralCircuit,"population_gids",drop)
    with pytest.raises((RuntimeError,ValueError)):
        run()


def test_incomplete_target_after_graph_verification(monkeypatch):
    verified=FullNetworkRunner._backend
    def setup(*args,**kw):
        net=verified(*args,**kw)
        gids=net.population_gids
        def truncate(pop):
            return gids(pop)[:-1] if pop=="Lat_E_L" else gids(pop)
        net.population_gids=truncate
        return net
    monkeypatch.setattr(FullNetworkRunner,"_backend",setup)
    with pytest.raises((RuntimeError,ValueError)):
        run()
