"""Regression checks for the actual reduced-network manifest and strict runner."""
import csv
from dataclasses import replace
import pytest
import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, NetworkState, build_default_manifest, four_network_exchange
from dn_sca_tus.full_network.backend import NeuralCircuit


def test_executable_equations_match_export(tmp_path):
    manifest = build_default_manifest()
    net = NeuralCircuit(seed=20261219)
    try:
        net.export_graph(tmp_path)
    finally:
        net.close()
    with (tmp_path/'cells.csv').open() as handle:
        realized = {row['population']: row['equation'] for row in csv.DictReader(handle)}
    assert {pop.name: pop.equation for pop in manifest.populations} == realized


def changed_manifest(case):
    manifest = build_default_manifest()
    if case == "balanced_population_counts":
        pops = list(manifest.populations)
        pops[1] = replace(pops[1], count=pops[1].count - 1)
        pops[2] = replace(pops[2], count=pops[2].count + 1)
        return replace(manifest, populations=tuple(pops))
    if case == "equation":
        return replace(manifest, populations=tuple(replace(p, equation='unsupported') if p.name == 'PC_L'
                                                    else p for p in manifest.populations))
    paths = list(manifest.pathways)
    changes = {"sign": {"sign": "excitatory"}, "delay": {"delay_ms": 3.0},
               "name": {"name": "unknown"}, "rule": {"rule": "all"},
               "count": {"edge_count": 42}}
    i = -1 if case == "count" else 3
    paths[i] = replace(paths[i], **changes[case])
    return replace(manifest, pathways=tuple(paths))


@pytest.mark.parametrize("case", ["balanced_population_counts","equation","sign","delay","name","rule","count"])
def test_count_preserving_manifest_faults_rejected(case):
    with pytest.raises((ValueError, RuntimeError)):
        FullNetworkRunner(changed_manifest(case), strict=True).run("H_sham", duration_ms=0.5)


def test_exchange_must_not_bypass_graph_checks():
    with pytest.raises((ValueError, RuntimeError)):
        four_network_exchange(changed_manifest("sign"), disease_input=NetworkState("D",{},{}),
                              tus_input=NetworkState("U",{},{}), disease_intrinsic={}, tus_intrinsic={},
                              duration_ms=0.5)


def test_intrinsic_initial_override_preserves_random_context():
    original = NeuralCircuit(seed=20261219)
    changed = NeuralCircuit(seed=20261219, intrinsic_overrides={"Lat_E_L": {"init_mV": -60.0}})
    try:
        assert np.array_equal(original.edges, changed.edges)
        assert np.array_equal(original._fp[:,6], changed._fp[:,6])
        gids = original.population_gids('Lat_I_local_L')
        assert np.array_equal(original._fp[gids], changed._fp[gids])
    finally:
        original.close()
        changed.close()


@pytest.mark.parametrize("fault", ["source","target","delay","receptor","mask","offset",
                                   "release","duplication","edited_override","pair_in_range"])
def test_live_buffers_fail_closed(fault):
    from dn_sca_tus.full_network.contract import verify_backend
    manifest = build_default_manifest()
    net = NeuralCircuit()
    try:
        if fault=="source":
            net.edges[0,0] += 1
        if fault=="target":
            net._edge4[0,0] += 1
        if fault=="delay":
            net.edges[0,3] += 1
            net._edge4[0,2] += 1
        if fault=="receptor":
            net.edges[0,4] = net._edge4[0,3] = 1
        if fault=="mask":
            net.cells[net.population_gids("Lat_E_L")[0]]["candidate_Lat_to_VL"] ^= 1
        if fault=="offset":
            net._offset[1] -= 1
        if fault=="release":
            net._paths[3,2] += 1.
        if fault=="duplication":
            i,j = np.flatnonzero(net.edges[:,2]==43)[:2]
            assert net.edges[i,0]==net.edges[j,0]
            net.edges[j,1] = net._edge4[j,0] = net.edges[i,1]
        if fault=="edited_override":
            net.pathways[0]["peak_nS"] = net._paths[0,0] = 3.
        if fault=="pair_in_range":
            i,j = np.flatnonzero(net.edges[:,2]==3)[[0,-1]]
            assert net.edges[i,0]!=net.edges[j,0] and net.edges[i,1]!=net.edges[j,1]
            net.edges[[i,j],1] = net.edges[[j,i],1]
            net._edge4[[i,j],0] = net.edges[[i,j],1]
        with pytest.raises(ValueError, match="network contract"):
            verify_backend(manifest,net,{})
    finally:
        net.close()


@pytest.mark.parametrize("key,value", [("mask","LF"),("indegree",7),("backend_name","new"),
                                       ("port","SLOW"),("peak_nS",2.)])
def test_cannot_relabel_unregistered_paths_even_with_legacy_strict_false(key,value):
    manifest = build_default_manifest()
    paths = list(manifest.pathways)
    paths[43] = replace(paths[43], **{key:value})
    with pytest.raises(ValueError):
        FullNetworkRunner(replace(manifest,pathways=tuple(paths)), strict=False)


def test_dynamics_seeds_do_not_resample_addresses():
    net = NeuralCircuit(seed=1)
    other = NeuralCircuit(seed=2)
    try:
        assert np.array_equal(net.edges,other.edges)
        assert net.cells == other.cells
        assert not np.array_equal(net._fp[:,10],other._fp[:,10])
    finally:
        net.close()
        other.close()


@pytest.mark.parametrize("args", [
    ("Lat_E_L", True,1,0,.2), ("Lat_E_L",0,1.5,0,.2), ("PC_L",0,1,2,.5),
    ("Skin",0,1,0,1.), ("IO_L",0,1,3,1.), ("Lat_E_L",0,2**32+1,0,.5),
    ("PC_L",0,1,1.,.1), ("Lat_E_L",0,1,0,np.inf)])
def test_public_injection_guards(args):
    net = NeuralCircuit()
    try:
        for handler in (net.inject,net.inject_conductance):
            with pytest.raises(ValueError):
                handler(*args)
    finally:
        net.close()
    with pytest.raises(RuntimeError):
        net.inject("Lat_E_L",0,1,0,1.0)


def test_sham_is_never_exposed_and_mismatched_profile_labels_rejected():
    from dn_sca_tus.full_network import AcousticExposure, DiseaseProfile
    manifest=build_default_manifest()
    exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.1,"Lat_E_L")
    with pytest.raises(ValueError):
        FullNetworkRunner(manifest).run("H_sham",tus_route_override="direct_lcn",exposure=exposure)
    with pytest.raises(ValueError):
        FullNetworkRunner(manifest,disease_profiles={"SCA_unspecified":DiseaseProfile(
            "example",{},evidence_label="animal-confirmatory")})
    with pytest.raises(ValueError):
        FullNetworkRunner(manifest).run("D_TUS",tus_gain_nS_per_pa=1.e-6)
    with pytest.raises(ValueError):
        NeuralCircuit(dt_ms=.25)
