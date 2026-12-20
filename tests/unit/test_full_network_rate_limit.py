"""Deterministic fixtures for pre-arrival convolution and time conventions."""
import math

import numpy as np
import pytest

from scripts.research.check_network_rate_limit import (
    Drive, classify, continuous, decompose, exact_impulses, integrate_ode, match,
)


@pytest.mark.parametrize("right", [True, False])
def test_one_packet_across_window(right):
    d = Drive(2.,0.,.5,.5,right)
    result = decompose(d,.5,.5)
    offset = 1 if right else 0
    expected = sum(.5*(i-offset)*math.exp(1-(i-offset)) for i in (2,3))
    assert result["native_right"] == pytest.approx(expected,rel=1e-13)
    assert result["sampled_window_peak_nS"] == float(right)
    assert result["integrated_sampled_mass"] == pytest.approx(
        .5*math.e*((2-offset)*math.exp(offset-1)-(4-offset)*math.exp(offset-3)))


def test_rate_falls_and_stops_off_window():
    drive = Drive(.4,.03,.8,.75,True)
    for t,y in integrate_ode(drive).items():
        g, area = continuous(t,drive)
        np.testing.assert_allclose((g,area),y[2:],atol=1e-13)
    with pytest.raises(ValueError,match="off-grid"):
        decompose(drive,.1,1.)


def test_subwindows_and_future_events():
    at, peak = np.array([.3,1.,1.5,2.]), np.array([1.,3.,9.,10.])
    whole = exact_impulses(at,peak,1.,0.,1.5)
    assert whole == exact_impulses(at[:2],peak[:2],1.,0.,1.5)
    assert whole == pytest.approx(sum(exact_impulses(at,peak,1.,a,b) for a,b in ((0,1),(1,1.5))))


@pytest.mark.parametrize("invalid",[-1.,float("inf"),float("nan"),1.,4.])
def test_inapplicable_rate(invalid):
    with pytest.raises(ValueError):
        Drive(2.,invalid,1.,1.,False)


def test_undefined_and_zero_reference():
    assert classify([0.,0.,0.],0.)["classification"] == "unclassified"
    assert classify([.16,-.04,.01],1.)["classification"] == "order_2"
    assert classify([.04,.02,.01],1.)["classification"] == "order_1"
    m = decompose(Drive(0.,.1,.8,1.,True),.1,1.)
    assert m["relative_error"] is None and m["native_right"] == 0.
    checks = []
    match(checks,"strict zero",1e-20,0.)
    assert not checks[0]["matched"]
