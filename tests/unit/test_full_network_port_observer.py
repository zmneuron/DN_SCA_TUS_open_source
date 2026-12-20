import numpy as np
import pytest

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.ports import port_endpoints
from scripts.research.reconstruct_network_ports import port_stats


def test_port_observer_merges_simultaneous_events_retains_zeros_and_tail():
    m=build_default_manifest()
    run=FullNetworkRunner(m,exchange_ms=.5)
    net=run._backend({p.backend_name:0. for p in m.pathways})
    try:
        groups={p.name:net.population_gids(p.name) for p in m.populations}
        groups["total"]=np.arange(len(net.cells))
        lat=groups["Lat_E_L"][0]
        net.observe_ports()
        for tick,weight in ((1,.25),(1,.75),(2,2.),(4,4.),(5,5.)):
            net.inject("Lat_E_L",0,tick,0,weight)
        net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        stats=net.port_stats()
        assert stats[lat,0,0]==3
        assert stats[lat,0,1]==7.
        assert stats[lat,0,6]==4.
        cells=port_endpoints(stats,groups,.1,.5)
        assert cells["ex_interval_mean_ms"][lat]==pytest.approx(.15)
        assert cells["ex_interval_cv"][lat]==pytest.approx(np.sqrt(.5)/1.5)
        assert cells["ex_clamp_proxy_pC"][lat]<0.
        assert cells["in_clamp_proxy_pC"][lat]==0.
        assert np.isnan(cells["in_interval_cv"][lat])
        assert np.isnan(cells["slow_positive_bins"][groups["PC_L"]]).all()
        assert np.isnan(cells["ex_positive_bins"][groups["Skin"]]).all()
        net.observe_ports()
        net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        actual=net.port_stats()
        expected,_=port_stats(net,np.empty((0,2),int),10,start=5,
                              extra=([lat],{1:1.,2:2.,4:4.,5:5.}))
        np.testing.assert_allclose(actual,expected,atol=1e-12)
        assert actual[lat,0,0]==1
    finally:
        net.close()


def test_interval_window_honors_prior_conductance_and_does_not_change_release():
    runner=FullNetworkRunner(build_default_manifest())
    baseline,base=runner.run_raw("H_sham",duration_ms=60)
    observed,data=runner.run_raw("H_sham",duration_ms=60,record_inputs=True,observation_start_ms=25)
    assert baseline.spike_sha256==observed.spike_sha256
    assert baseline.terminal_dose==observed.terminal_dose
    events=np.column_stack((np.rint(base["spike_times"]/.1),base["spike_ids"])).astype(int)
    net=runner._backend({})
    try:
        reconstructed,_=port_stats(net,events,600,start=250)
        np.testing.assert_allclose(data["port_stats"],reconstructed,atol=1e-10,rtol=1e-10)
    finally:
        net.close()


def test_raw_currents_require_valid_identifiers_units_and_clock():
    net=FullNetworkRunner(build_default_manifest())._backend({})
    zero=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
    try:
        for target,wave in [(0.5,np.zeros(5)),(net.population_gids("Skin")[0],np.zeros(5)),
                            (1,np.zeros(3)),(1,np.full(5,np.nan))]:
            with pytest.raises(ValueError):
                net.advance(*zero,step_current_pA=(target,wave))
        with pytest.raises(ValueError):
            net.advance(*zero,dc_pA=np.ones(len(net.cells)))
        assert net.time_ms==0.
    finally:
        net.close()
