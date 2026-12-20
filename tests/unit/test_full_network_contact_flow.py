"""Hand-calculated emission and arrival checks at both endpoints of the projection."""
import json
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network import terminal

KEYS = ("native_arrived_peak_sum_nS", "delivered_peak_sum_nS", "delivered_alpha_area_nS_ms")
EVENTS = np.array([[1, 0], [3, 0], [4, 1], [5, 0], [6, 0], [7, 0], [8, 1], [9, 0], [10, 0]])


def toy(*, start=5, lag=2, weight=.25, mode="MP", events=EVENTS):
    spec = terminal.Projection(mode, .1, lag, weight, 1., 0., 100., 2, (2, 0), "toy")
    at = [t+lag for t, g in EVENTS if g == 0 and t+lag < 10]
    mass = np.bincount(at, minlength=10).astype(float)*2*weight
    if mode == "M0":
        delivered = np.zeros_like(mass)
    elif mode == "MR":
        d = math.exp(-.001)
        delivered = (1-d)*np.convolve(mass, d**np.arange(10))[:10]
    else:
        delivered = mass
    x = np.arange(1, 11)*.1
    trace = np.convolve(delivered, x*np.exp(1.-x))[:10]
    def read(a):
        return dict(zip(KEYS, (float(sum(mass[a:])), float(sum(delivered[a:])), float(.1*sum(trace[a:])))))
    return spec.evaluate(events, start, 10, read(0), read(start))


def test_three_disjoint_sources_and_boundary_spikes():
    x = toy()
    r = x["window"]["contact_flow"]
    assert r["schema"] == "projection-contact-flow/1"
    assert r["projecting_spikes"] == 4
    assert (r["start_pending"], r["generated"], r["pending"]) == (4, 8, 4)
    assert (r["prewindow_arrivals"], r["current_arrivals"], r["arrived"]) == (4, 4, 8)
    assert r["still_in_flight_from_before"] == 0 and not r["surrogate_delivery"]
    assert x["full"]["contact_flow"]["projecting_spikes"] == 7
    assert x["full"]["contact_flow"]["generated"] == x["emitted_contacts"]
    for key, stamps in (("earlier_arrivals", [3]), ("carried_in", [5, 7]), ("generated_here", [8, 9])):
        def kernel(t, s):
            d = .1*(t-s)
            return d*math.exp(1.-d) if d > 0 else 0.
        def tail(t, s):
            d = max(.1*(t-s), 0.)
            return (1+d)*math.exp(1.-d)
        right = .05*sum(kernel(t,s) for s in stamps for t in range(6,11))
        exact = .5*sum(tail(5,s)-tail(10,s) for s in stamps)
        assert r["mp_area"][key]["area_right_nS_ms"] == pytest.approx(right, rel=1e-10, abs=0.)
        assert r["mp_area"][key]["area_exact_nS_ms"] == pytest.approx(exact, rel=1e-10, abs=0.)


def test_shorter_than_delay_tracks_both_boundaries():
    x = toy(start=9, lag=4)
    r = x["window"]["contact_flow"]
    assert r["start_pending"] == 8
    assert (r["generated"], r["prewindow_arrivals"], r["current_arrivals"]) == (2, 2, 0)
    assert (r["still_in_flight_from_before"], r["pending"], x["pending_at_stop"]) == (6, 8, 2)
    assert r["mp_area"]["generated_here"]["area_right_nS_ms"] == 0.


@pytest.mark.parametrize("mode", ["MP", "MR", "M0"])
@pytest.mark.parametrize("weight", [0., .25])
def test_surrogates_distinguish_graph_events_from_drive(mode, weight):
    x = toy(mode=mode, weight=weight)
    r = x["window"]["contact_flow"]
    assert x["source_count"] == 1 and x["edge_count"] == 2
    assert r["generated"] == (8 if weight else 0)
    assert r["projecting_spikes"] == (4 if weight else 0)
    assert r["surrogate_delivery"] is (mode != "MP")
    assert (r["mp_area"] is None) == (mode != "MP")


def test_pending_when_no_recorded_arrival():
    record = toy(lag=11)
    full = record["full"]["contact_flow"]
    assert full["pending"] == full["generated"] == 14 and full["arrived"] == 0
    assert all(v == 0 for row in full["mp_area"].values() for v in row.values())


@pytest.mark.parametrize("events", [EVENTS[::-1], np.repeat(EVENTS, 2, axis=0)])
def test_bad_spike_history(events):
    with pytest.raises(ValueError, match="event order"):
        toy(events=events)


@pytest.mark.parametrize("mode", ["MP", "MR", "M0"])
def test_window_receipt_through_public_runner(tmp_path, mode):
    target = tmp_path/"receipt.json"
    r = FullNetworkRunner(build_default_manifest(), mode=mode).run(
        "D_sham", duration_ms=19., observation_start_ms=12.5, output=target)
    v = json.loads(target.read_bytes())["terminal_projection"]
    assert v == r.terminal_projection
    a = v["window"]["contact_flow"]
    assert a["arrived"] == a["start_pending"]+a["generated"]-a["pending"]
    assert a["arrived"] == v["window"]["arrived_contacts"]
    assert a["pending"] == v["pending_contacts"]
    assert (a["mp_area"] is None) == (mode != "MP")
    assert r.disease_status == "unparameterized_neutral" and not r.animal_count
    assert r.behavior["incomplete"] and not r.behavior["valid_steps"]
