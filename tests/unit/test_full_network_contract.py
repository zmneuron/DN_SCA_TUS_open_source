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
