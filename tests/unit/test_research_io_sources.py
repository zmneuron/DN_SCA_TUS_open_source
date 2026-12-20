"""Independent hand checks for the fixed-window source candidate routine."""
import math

import numpy as np
import pytest

from scripts.research.infer_network_io_sources import compatible, releasing_train, score


def observed(t):
    return releasing_train(np.array(t),.1,40,10000,20000,30.,.9,100.)


def test_start_end_pending_and_history():
    # Source at 9960 arrives exactly at the start. 19960 arrives exactly at stop.
    good,wrong_history,wrong_stop = observed([8960,9960,19960,19961])
    recovery = 1.-math.exp(-1.)
    assert good[0]==1 and good[1]==pytest.approx(27.*recovery,rel=1e-14)
    assert list(wrong_history)==[0.,0.]
    assert wrong_stop[0]==2
    peak = 27.*(1.-(1.-.1*recovery)*math.exp(-10.))
    assert wrong_stop[1]==pytest.approx(good[1]+peak,rel=1e-14)


@pytest.mark.parametrize("events",[[],[1],[15000],[19960],[20000],[9800,19961]])
def test_no_positive_arrivals(events):
    assert not observed(events).any()


@pytest.mark.parametrize("events",[[0],[1,1],[19980,20001],[6,5],[-1,100],[35.,80.]])
def test_invalid_clock(events):
    with pytest.raises(ValueError):
        observed(events)


def test_count_does_not_identify_source():
    histories = np.stack([observed([1000,11000]),observed([10800,11000])])
    background = np.array([[0.,0.],[10.,5.]])
    y = background+histories[:,0]
    counts,both,reset,closed = compatible(y,background,histories)
    assert counts.all() and np.array_equal(both,np.eye(2,dtype=bool))
    assert not reset[0].any() and np.array_equal(both,closed)
    assert score(counts)["ambiguous"]==2 and score(both)["singleton"]==2


def test_non_io_subtraction_and_inconsistent_observation():
    known = np.array([[11.,5.5]])
    signal = np.array([observed([120,600]),observed([5000,6000])])
    mask = compatible(known,known,signal)
    assert mask.all()
    y = known.copy()
    y[0,1] += 1e-7
    counts,both,_,_ = compatible(y,known,signal)
    assert counts.all() and not both.any()


@pytest.mark.parametrize("value",[(0.,1.),(np.nan,1.),(1.1,2.),(3.,-1.),(1.,np.inf)])
def test_nonphysical_values_rejected(value):
    with pytest.raises(ValueError):
        compatible(np.array([value]),np.zeros((1,2)),np.zeros((1,3,2)))
