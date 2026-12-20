"""Faults at the Python/native boundary. Every fixture is synthetic."""
import ctypes as ct

import numpy as np
import pytest

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import neural
from dn_sca_tus.full_network.contract import verify_backend
from dn_sca_tus.full_network.motor import MotorRecorder, causal_motor_handoff


def cmd(t=0.):
    return np.zeros(4), 1., np.zeros((4, 4)), np.ones(4), np.zeros(4)


class Fault:
    """Change only one item at the FFI, retaining all Python declarations."""

    def __init__(self, lib, kind):
        self.lib = lib
        self.kind = kind
        self.calls = 0

    def __getattr__(self, name):
        return getattr(self.lib, name)

    def neural_new(self, *args):
        a = list(args)
        if self.kind == "input":
            self.buffer = np.zeros(28)
            a[12] = self.buffer.ctypes.data
        if self.kind == "dt":
            a[3] *= .5
        if self.kind == "initial_rate":
            a[5] += 1
        if self.kind == "rate_tau":
            a[4] += 1
        if self.kind in ("v0", "decay"):
            table = np.ctypeslib.as_array((ct.c_double * (a[0] * 13)).from_address(a[7]))
            col = 10 if self.kind == "v0" else 7
            saved = table[col]
            try:
                table[col] += .1
                return self.lib.neural_new(*a)
            finally:
                table[col] = saved
        return self.lib.neural_new(*a)

    def neural_set_io_escape(self, ctx, seed, rate, tau):
        return self.lib.neural_set_io_escape(ctx, seed + (self.kind == "seed"),
                                             rate + (self.kind == "rate"), tau + (self.kind == "slope"))

    def neural_set_stance(self, ctx, stance, burst):
        self.lib.neural_set_stance(ctx, 0. if self.kind == "stance" else stance,
                                   0 if self.kind == "burst" else burst)

    def neural_advance(self, *args):
        self.calls += 1
        a = list(args)
        if self.kind == "skip" and self.calls == 20:
            return 1
        if self.kind == "mode":
            a[2] = 1
        if self.kind == "engagement":
            a[3] = 0.
        return self.lib.neural_advance(*a)


@pytest.mark.parametrize("kind", ["input", "dt", "initial_rate", "rate_tau", "v0", "decay",
                                  "seed", "rate", "slope", "stance", "burst", "skip", "mode",
                                  "engagement"])
def test_native_fault_rejected_before_receipt(kind, tmp_path, monkeypatch):
    proxy = Fault(neural._library(), kind)
    monkeypatch.setattr(neural, "_library", lambda: proxy)
    runner = FullNetworkRunner(build_default_manifest(), seed=5)
    output = tmp_path / "untrusted.json"
    with pytest.raises((ValueError, RuntimeError), match="native"):
        runner.run("H_sham", duration_ms=2., input_provider=cmd, output=output)
    if kind not in ("skip", "mode", "engagement"):
        assert proxy.calls == 0
    assert not output.exists()


@pytest.mark.parametrize("kind", ["address_truncated", "address_extra", "started", "queued",
                                  "counts", "motor", "units", "tick"])
def test_strict_assay_must_start_clean(kind):
    net = neural.NeuralCircuit(seed=5)
    try:
        if kind == "address_truncated":
            net._native_addresses = net._native_addresses[:6]
        elif kind == "address_extra":
            net._native_addresses += (1,)
        elif kind == "started":
            net.advance(*cmd())
        elif kind == "queued":
            net.inject("Lat_E_L", 0, 1, 0, .1)
        elif kind == "counts":
            net.population_counts[0] = 1
        elif kind == "tick":
            net._tick = 1
        else:
            getattr(net, "_" + kind).flat[0] = 1.
        with pytest.raises(ValueError, match="network contract"):
            verify_backend(build_default_manifest(), net, {})
    finally:
        net.close()


@pytest.mark.parametrize("kind", ["time", "gid", "population", "fractional_time"])
def test_no_aggregate_only_export_check(kind, monkeypatch, tmp_path):
    old = neural.NeuralCircuit.spikes

    def corrupt(net):
        time, ids = old(net)
        if kind == "time":
            time[0] += .1
        elif kind == "fractional_time":
            time[0] += .0001
        elif kind == "gid":
            ids[0] += 1
        else:
            net.population_counts[0] += 1
            net.population_counts[1] -= 1
        return time, ids

    monkeypatch.setattr(neural.NeuralCircuit, "spikes", corrupt)
    output = tmp_path / "untrusted.json"
    with pytest.raises(RuntimeError):
        FullNetworkRunner(build_default_manifest()).run("H_sham", duration_ms=2., output=output)
    assert not output.exists()


@pytest.mark.parametrize("i", [0, 2, 3, 4, "dc", "wave", "bool_wave", "nested"])
def test_do_not_demask_or_coerce(i):
    net = neural.NeuralCircuit()
    try:
        args, kw = list(cmd()), {}
        if i == "dc":
            kw["dc_pA"] = np.ma.masked_array(np.zeros(len(net.cells)), mask=True)
        elif i == "wave":
            kw["step_current_pA"] = (2, np.ma.masked_array(np.ones(5), mask=True))
        elif i == "bool_wave":
            kw["step_current_pA"] = (2, [0., 1., 2., True, 0.])
        elif i == "nested":
            args[2] = [np.ma.masked_array(np.ones(4), mask=True)] * 4
        else:
            args[i] = np.ma.masked_array(args[i], mask=True)
        with pytest.raises(ValueError):
            net.advance(*args, **kw)
        assert net.time_ms == 0.
    finally:
        net.close()


def test_motor_handoff_must_not_use_missing_count():
    data = np.ma.masked_array(np.ones((2, 4, 4, 8), dtype=int), mask=True)
    with pytest.raises(ValueError):
        causal_motor_handoff(data, block_ms=.5, additional_delay_ms=0.)


def test_check_tick_when_per_step_counters_available():
    recorder = MotorRecorder(1, 5, True)
    for i in range(5):
        u = np.zeros((4,4,8), int)
        u.flat[0] = int(i == 0)
        recorder.consume(u.sum(axis=2), u, 1)
    recorder.complete(0)
    with pytest.raises(RuntimeError):
        recorder.receipt(np.array([[5,2400]], np.int32), np.arange(2400,2528), .5)


def test_specific_sources_and_direct_predecessors_both_matter():
    from scipy.sparse import csr_matrix
    from scripts.research.audit_network_motor_paths import causal_onsets

    # Source 0 changes earlier but cannot reach 2. Only 1 can drive 2, then 3.
    graph = csr_matrix(([3, 4], ([1, 2], [2, 3])), shape=(4, 4))

    def check(ticks):
        return causal_onsets(graph, np.array([0, 1]), np.array([3]), np.array(ticks), np.arange(4))

    good = check([1, 6, 9, 13])
    assert good["first_MN_source_specific"] == good["first_MN_parent"] == good["first_MN"] == 13
    assert not good["source_specific_violations"] and not good["parent_violations"]
    bad_start = check([1, 6, 4, 8])
    assert bad_start["source_specific_violations"] == 2 and bad_start["parent_violations"] == [2]
    bad_parent = check([1, 6, 15, 17])
    assert not bad_parent["source_specific_violations"] and bad_parent["parent_violations"] == [3]
