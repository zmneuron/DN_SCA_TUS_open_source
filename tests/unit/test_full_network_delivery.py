"""Independent rational reference and analytical alpha kernel under isolation."""
import math
import numpy as np
import pytest

from dn_sca_tus.full_network import (AcousticExposure, FullNetworkRunner, build_default_manifest,
                                      pulse_overlap_fraction, NetworkState)
from dn_sca_tus.full_network.tus import ExposureSchedule
from dn_sca_tus.full_network.mechanism import _run_state
from scripts.research.audit_network_delivery import expected, trial


@pytest.mark.parametrize("dt,exchange,prf,duty", [(.1,.1,370.,.01),(.05,.5,1370.,.3),
    (.025,1.,1000.,1.),(.1,2.,1000.,1e-6),(.1,20.,22000.,.7)])
def test_causal_alpha_endpoints_at_each_block(dt,exchange,prf,duty):
    duration=max(10.,exchange)
    exposure=AcousticExposure("direct_lcn",500.,480.,prf,duty,"Lat_E_L")
    manifest=build_default_manifest()
    spec=next(r for r in manifest.tus_routes if r.route==exposure.route)
    runner=FullNetworkRunner(manifest,dt_ms=dt,exchange_ms=exchange)
    net=runner._backend({p.backend_name:0. for p in manifest.pathways})
    try:
        gid=net.population_gids(exposure.target_population)[0]
        tau=net._fp[gid,7]
        blocks=round(duration/exchange)
        schedule=ExposureSchedule(spec,exposure,1.e-5,dt,round(exchange/dt),blocks)
        pulses=expected(duration,dt,exposure,1.e-5)
        for b in range(blocks):
            schedule.deliver(net,b)
            net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
            estimate=math.fsum(peak*((net._tick-t)*dt/tau)*math.exp(1-(net._tick-t)*dt/tau)
                                for t,peak in pulses.items() if t<net._tick)
            assert net.state(gid)["g_ex_nS"]==pytest.approx(estimate,rel=0,abs=1e-10)
            assert net.state(gid)["g_in_nS"]==0.
            assert net.state(net.population_gids("Lat_I_local_L")[0])["g_ex_nS"]==0.
        data=schedule.receipt()
        assert data["pending_peak_nS_per_cell"]==pytest.approx(pulses.get(net._tick,0.),abs=1e-12)
        assert data["integrated_peak_sum_nS_per_cell"]==pytest.approx(
            math.fsum(w for t,w in pulses.items() if t<net._tick),abs=1e-12)
    finally:
        net.close()


def test_real_calls_are_independent_of_exchange_granularity():
    exp=AcousticExposure("direct_lcn",500.,480.,370.,.01,"Lat_E_L")
    rows=[trial(ms,exp,1e-5) for ms in (.1,.5,1.)]
    assert all(r["passed"] for r in rows)
    for field in ("observed_gid0","readout","spikes_sha256"):
        assert all(row[field]==rows[0][field] for row in rows)


def test_one_step_horizon_separates_pending_peak_and_response():
    exp=AcousticExposure("direct_lcn",500.,480.,1000.,1.,"Lat_E_L")
    runner=FullNetworkRunner(build_default_manifest(),exchange_ms=.1)
    delivery=runner.run("D_TUS",duration_ms=.1,exposure=exp,tus_gain_nS_per_pa=1e-5,
                        synthetic_opt_in=True)
    assert delivery.exposure_delivery["pending_events_per_cell"]==1
    assert delivery.exposure_delivery["integrated_peak_sum_nS_per_cell"]==0.
    assert delivery.spike_sha256==runner.run("D_sham",duration_ms=.1).spike_sha256


def test_exchange_and_condition_execute_identical_native_calls():
    exp=AcousticExposure("direct_lcn",500.,480.,1370.,.3,"Lat_E_L")
    m=build_default_manifest()
    cfg=dict(seed=20261219,dt_ms=.1,exchange_ms=.5)
    receipt=FullNetworkRunner(m,**cfg).run("D_TUS",duration_ms=20.,exposure=exp,
                                          tus_gain_nS_per_pa=1e-5,synthetic_opt_in=True)
    state=NetworkState("UD",{},{},exp.route,exp,1e-5,synthetic_opt_in=True)
    raw,_=_run_state(m,state,duration_ms=20.,**cfg)
    for key in ("graph","spike_sha256","exposure_delivery","population_spike_counts","terminal_dose"):
        assert raw["receipt"][key]==getattr(receipt,key)


def test_envelope_near_zero_start_and_extreme_prf():
    exp=AcousticExposure("direct_lcn",1.,480.,1e9,.01,"Lat_E_L")
    assert pulse_overlap_fraction(0.,.1,exp)==.01
    for bad in (-1.,float("inf"),float("nan"),False):
        with pytest.raises(ValueError):
            pulse_overlap_fraction(bad,.1,exp)
