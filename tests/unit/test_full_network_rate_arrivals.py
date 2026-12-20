"""Independent small examples for the post-arrival linear audit."""
import math

import numpy as np
import pytest

from scripts.research.check_network_rate_arrivals import (
    check_references, matrix_reference, split_counts, RATE, SLOW,
)


@pytest.mark.parametrize("h",[.1,.05,.025])
@pytest.mark.parametrize("factor",[1,2,4])
def test_explicit_per_tick_origin_and_mass(h, factor):
    # Contact at t==window_start, stop and one tick beyond the stop.
    counts = np.array([1.,0.,0.,3.,2.,0.,7.,5.,6.])
    state,_ = split_counts(counts,3,7,h,factor)
    dt = h/factor
    assert state["MP"]["peaks"] == 12
    expected = np.zeros((3,3))
    rate = np.array([RATE,0.,0.])
    x = np.zeros_like(rate)
    g = np.zeros_like(rate)
    d = math.exp(-dt/SLOW)
    for j in range(7*factor):
        rate *= d
        if j%factor == 0:
            rate[1 if j<3*factor else 2] += counts[j//factor]*(1-d)/dt
        x += math.e*dt*rate
        g = math.exp(-dt)*(g+dt*x)
        x *= math.exp(-dt)
        if j>=3*factor:
            expected[0] += g*dt
            expected[1] += rate*dt
    for i,part in enumerate(("initial","before","within")):
        assert state["MR"]["right_"+part] == pytest.approx(expected[0,i],rel=2e-11)
        assert state["MR"]["peaks_"+part] == pytest.approx(expected[1,i],rel=2e-11)
    assert state["M0"]["right_before"] == state["M0"]["right_within"] == 0.


def test_unit_event_and_prior_rate_have_distinct_kernels():
    t = np.array([0.,0.,1.,0.,0.,0.,0.,0.,0.])
    values,_ = split_counts(t,3,8,.1,1)
    for mode in ("MP","MR"):
        expected = matrix_reference(mode,.6)-matrix_reference(mode,.1)
        assert values[mode]["continuous_before"] == pytest.approx(expected,abs=2e-14)
        assert values[mode]["continuous_within"] == 0.
    assert len(check_references()) == 27


def test_boundary_without_new_input():
    c = np.array([1.,0.,0.,0.,0.,2.])
    v,_ = split_counts(c,3,5,.1,1)
    assert v["MP"]["peaks"]==0 and v["MP"]["continuous"]>0
    assert v["MR"]["peaks"]>0 and v["MR"]["right_before"]>0
    c[-1] = 0.
    assert v==split_counts(c,3,5,.1,1)[0]


@pytest.mark.parametrize("bad",[-1.,float("inf"),float("nan")])
def test_reject_bad_arrivals(bad):
    with pytest.raises(ValueError):
        split_counts(np.array([bad,0.,0.]),1,2,.1,2)
