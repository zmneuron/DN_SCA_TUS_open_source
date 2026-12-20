"""Interactions between decay, delay and gain can exhaust the exponent range."""
from decimal import Decimal as D, localcontext
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network.terminal import _alpha_weights, _sources, _measure
from dn_sca_tus.full_network.source_ports import _gate_stats
from scripts.research.network_isolated_alpha import assay, LATIN
from scripts.research.check_network_alpha_tails import exact_area


def same(x,y):
    assert bool(float(y)>0)==bool(x>0)
    assert math.isclose(x,float(y),rel_tol=1e-10,abs_tol=0.)


@pytest.mark.parametrize("tau,start,w",[(100.,395000,1e-150),(1.,3950,1e-150),(1.,3430,1e-175),
                                        (1.,3000,1e-150),(1.,5450,1e-90),(1.,6800,1e-32)])
def test_rate_window_decays_before_gains_are_applied(tau,start,w):
    end = start+100
    raw = np.zeros(end)
    raw[1] = w
    raw[start+9] = w
    z = _sources(raw,.06*w,"MR",.1,tau,start)
    with localcontext() as ctx:
        ctx.prec=88
        d = (-D(.1)/D(tau)).exp()
        # Window start is a left tick. Delivery happens after the rate update.
        initial = D(.1)*D(.06*w)*d**(start+1)*(1-d**100)/(1-d)
        history = D(w)*d**(start-1)*(1-d**100)
        own = D(w)*(1-d**91)
        for row,expected in zip(z,(initial,history,own)):
            same(float(row[start:].sum()),expected)


@pytest.mark.parametrize("z,offset",[(185.,3),(245.,2),(355.,1),(372.,1),(373.,1),(374.,1),(400.,1)])
@pytest.mark.parametrize("w",[1.,1.e-8,2.])
def test_short_tau_and_nonzero_offset(z,offset,w):
    tau = .1/z
    a,b = offset+1,offset+5
    ref,integral = exact_area([(1,w)],.1,tau,a,b)
    q = assay(.1,tau,a,b,[(1,w)],port=LATIN)
    same(q.terminal[2],ref)
    p = np.zeros(b)
    p[1]=w
    s = _measure((np.zeros(0),p,np.zeros(0)),.1,tau,a,b)["before"]
    same(s["area_right_nS_ms"],ref)
    same(s["area_exact_nS_ms"],integral)
    actual = _gate_stats(SimpleNamespace(peaks=[w],arrival_ticks=[1],dt_ms=.1),a,b,tau)
    same(actual[2],ref)
    if w==1:
        right,exact = _alpha_weights(np.array([1]),.1,tau,a,b)
        same(right[0],ref)
        same(exact[0],integral)
