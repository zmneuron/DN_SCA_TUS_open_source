"""Separate contact, injection, surrogate and merged port statistics, including history."""
import numpy as np
import pytest
from dn_sca_tus.full_network import (
    AcousticExposure, FullNetworkRunner, NetworkState, build_default_manifest, four_network_exchange_raw)
from dn_sca_tus.full_network.backend import NeuralCircuit

ZERO=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
NO="Lat_I_NO_L"
PC_NO="purkinje_to_dn_inhibitory_nucleo_olivary"
EXP=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L",0.,1.)


@pytest.mark.parametrize("tiny",[.25,1e-100])
def test_same_tick_contacts_are_not_bins_and_external_trace_is_not_a_subtraction(tiny):
    m=build_default_manifest()
    weights={p.backend_name:0. for p in m.pathways}
    weights[PC_NO]=.15
    net=FullNetworkRunner(m)._backend(weights,{"PC_L":{"init_mV":-50.01},NO:{"bias_pA":0.,"init_mV":-50.}})
    try:
        net.track_port_sources(0)
        net.observe_ports()
        net.inject(NO,0,36,1,tiny)
        net.inject(NO,0,36,1,tiny)
        net.inject(NO,0,36,1,0.)
        for k in range(8):
            net.advance(*ZERO)
        gid=net.population_gids(NO)[0]
        data=net.port_sources()
        actual=net.port_stats()
        graph,external,rate=data["delivered"]
        raw=data["arrivals"]
        assert raw[0,gid,1,0]==35 and raw[1,gid,1,0]==2
        assert raw[0,gid,1,1]==pytest.approx(35*.075)
        assert raw[1,gid,1,1]==pytest.approx(2*tiny,rel=1e-13,abs=0.)
        assert actual[gid,1,0]==graph[gid,1,0]==external[gid,1,0]==1
        assert external[gid,1,2]>0 and not np.any(rate)
        assert actual[gid,1,2]==pytest.approx(graph[gid,1,2]+external[gid,1,2])
    finally:
        net.close()


@pytest.mark.parametrize("mode",["MP","MR","M0"])
def test_sources_retain_tails_and_distinguish_vl_rate_surrogates(mode):
    m=build_default_manifest()
    net=FullNetworkRunner(m,mode=mode)._backend({p.backend_name:0. for p in m.pathways})
    try:
        net.track_port_sources(5)
        for tick,weight in [(1,.5),(5,2.),(10,4.)]:
            net.inject("VL_R",0,tick,3,weight)
        net.advance(*ZERO)
        with pytest.raises(RuntimeError):
            net.port_sources()
        net.observe_ports()
        net.advance(*ZERO)
        data=net.port_sources()
        gid=net.population_gids("VL_R")[0]
        assert data["arrivals"][1,gid,3].tolist()==[1.,2.]
        graph,external,rate=data["delivered"]
        assert not graph.any()
        if mode=="MP":
            assert external[gid,0,0]==1 and external[gid,0,1]==2. and not rate.any()
            t=.1*(np.arange(6,11)-1)
            u=.1*(np.arange(6,11)-5)
            assert external[gid,0,2]==pytest.approx(.1*np.sum(.5*t*np.exp(1-t)+2*u*np.exp(1-u)))
        else:
            assert not external.any()
            assert bool(rate.any())==(mode=="MR")
        np.testing.assert_allclose(net.port_stats()[:,:,1:3],data["delivered"].sum(axis=0)[:,:,1:3],
                                   atol=0.,rtol=1e-12)
    finally:
        net.close()


def test_no_late_registration_or_duplicate_observer():
    m=build_default_manifest()
    for kind in ("advance","inject","second"):
        net=FullNetworkRunner(m)._backend({})
        try:
            if kind=="advance": net.advance(*ZERO)
            if kind=="inject": net.inject("Lat_E_L",0,1,0,.1)
            if kind=="second": net.track_port_sources(0)
            with pytest.raises(RuntimeError):
                net.track_port_sources(0)
        finally:
            net.close()


def test_four_state_retains_both_aggregate_and_distinct_observation_endpoints():
    out,raws=four_network_exchange_raw(build_default_manifest(),duration_ms=2.,
        disease_input=NetworkState("d",{},{}),tus_input=NetworkState("u",{}, {},"direct_lcn",EXP,1e-100,synthetic_opt_in=True),
        disease_intrinsic={},tus_intrinsic={},metric="injected_ex_positive_bins",start_ms=.5)
    assert out.readouts["DD"]==0.
    assert out.population_readouts["UD"]["Lat_E_L"]["injected_ex_positive_bins"]==1.
    assert out.population_readouts["UD"]["Lat_E_L"]["ex_positive_bins"]==1.
    assert out.population_readouts["UD"]["Lat_E_L"]["graph_ex_positive_bins"]==0.
    assert out.population_readouts["UD"]["Lat_E_L"]["injected_ex_calls"]==1.
    assert out.population_readouts["UD"]["Lat_E_L"]["graph_in_contacts"]==0.
    assert out.population_readouts["UD"]["Skin"]["n_graph_in_contacts"]==0
    assert out.population_readouts["UD"]["Lat_E_L"]["n_surrogate_ex_area_nS_ms"]==0
    for r in raws.values():
        assert r["receipt"]["port_observation"]["source_split"]["native_window_verified"]
        assert not r["receipt"]["port_observation"]["measured_EPSC_IPSC"]
        assert r["port_sources"]["delivered"].shape==(3,2576,3,7)


@pytest.mark.parametrize("fault",["nan","wrong_target","count","merged","area","calls","history","last","tiny"])
def test_inconsistent_source_exports_are_rejected(fault,monkeypatch,tmp_path):
    original=NeuralCircuit.port_sources
    def modify(net):
        data=original(net)
        gid=net.population_gids("Lat_E_L")[0]
        ext=data["delivered"][1]
        if fault=="nan": ext[gid,0,1]=np.nan
        if fault=="wrong_target": ext[[gid,0]]=ext[[0,gid]]
        if fault=="count": ext[gid,0,0]+=1.
        if fault=="merged":
            data["delivered"][0,gid,0]=ext[gid,0]
            ext[gid,0]=0.
        if fault=="area": ext[gid,0,2]*=2.
        if fault=="calls": data["arrivals"][1,gid,0,0]+=1.
        if fault=="history": ext[gid,0,2]=0.
        if fault=="last": ext[gid,0,3]+=1.
        if fault=="tiny": ext[gid,0,1]=0.
        return data
    monkeypatch.setattr(NeuralCircuit,"port_sources",modify)
    outfile=tmp_path/"bad.json"
    with pytest.raises((RuntimeError,ArithmeticError,ValueError)):
        FullNetworkRunner(build_default_manifest()).run("D_TUS",duration_ms=2.,output=outfile,
            record_inputs=True,observation_start_ms=1. if fault=="history" else .5,
            exposure=EXP,tus_gain_nS_per_pa=1e-100 if fault=="tiny" else 1.e-5,
            synthetic_opt_in=True)
    assert not outfile.exists()
