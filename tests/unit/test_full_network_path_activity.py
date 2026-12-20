"""Clock, release, multiplicity and fixed-origin tests for archived edge use."""
import math

import numpy as np
import pytest

from scripts.research import network_path_activity as x, reconstruct_network_ports as raw


@pytest.mark.parametrize("fac",[0.,250.])
@pytest.mark.parametrize("initial",[0.,1.])
@pytest.mark.parametrize("weight",[0.,.5])
def test_plasticity(fac,initial,weight):
    p = dict(peak_nS=weight,initial_u=.5,U=.3,initial_x=initial,tau_rec_ms=400.,tau_fac_ms=fac)
    t = [7,16,400,800,2200]
    a = x.release_train(t,p,.1)
    assert a[0]==weight*initial*.5
    if not initial and not fac:
        assert a[1]==pytest.approx(.3*weight*(-math.expm1(-.9/400)),rel=2e-13)
    np.testing.assert_allclose(a,raw.release(t,p,.1),atol=0,rtol=1e-11)


def history(w):
    p = dict(peak_nS=w,initial_u=.5,U=.3,initial_x=0.,tau_rec_ms=400.,tau_fac_ms=0.,
             path_id=0,name="test",source="a",target="b",receptor="IN",delay_ms=2)
    g = np.array([0,1,0,0,0,0])
    t = np.array([1,1,4,7,9,10])
    peaks = np.array([0,0,w,w,w,w])
    return (p,np.array([0,0]),np.array([2,3]),np.array([2,0]),t,g,peaks,t+2,1,1.)


def test_shared_release_tail_and_pending():
    outputs = x.port_outputs()
    v = x.coverage(history(.5),1.,9,11,outputs)
    assert (v["source_spikes"],v["unconnected_spikes"],v["eligible_addresses"])==(6,1,10)
    assert (v["zero_release"],v["contacts"],v["before"],v["pending"])==(2,2,2,4)
    assert (v["at_start"],v["at_stop"])==(2,2)
    assert (v["reached_targets"],v["used_sources"],v["used_edges"])==(2,1,2)
    assert v["tail_nS_ms"]==pytest.approx(4*math.exp(-3)+5*math.exp(-4))
    assert v["within_nS_ms"]==pytest.approx(1+2/math.e)
    assert v["status"]=="consumed" and outputs[0][2,1,0]==1
    assert outputs[1][3,1,1]==v["area_nS_ms"]/2


@pytest.mark.parametrize("w,a,b,label",[(0,0,11,"zero_effective_weight"),
    (1,0,2,"all_releases_zero"),(1,0,6,"all_pending"),(1,7,9,"past_only")])
def test_classification(w,a,b,label):
    v = x.coverage(history(w),1.,a,b,None)
    assert v["status"]==label and v["contacts"]==0
