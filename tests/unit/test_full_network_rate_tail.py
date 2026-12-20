"""Rate surrogate on a silent VL address. No animal observations or circuit fitting."""
from decimal import Decimal as D, localcontext
import math

import numpy as np
import pytest

from dn_sca_tus.full_network.terminal import _measure, _sources
from scripts.research.network_isolated_alpha import assay, LATIN


def close(actual,expected):
    ref = float(expected)
    assert (actual>0)==(ref>0)
    assert math.isclose(actual,ref,rel_tol=1e-10,abs_tol=0.)


def geometric_answer(h,ts,ta,start,stop):
    # Exact rate/alpha convolution. k=1 is the first right edge.
    with localcontext() as ctx:
        ctx.prec = 96
        step = D(h)
        f = (-step/D(ts)).exp()
        z = step/D(ta)
        r = (-z).exp()/f
        first = step*D(".06")
        def g(k):
            weight = r*(1-r**k*(1+k*(1-r)))/(1-r)**2
            return first*D(1).exp()*z*f**(k+1)*weight
        total = first*f**(start+1)*(1-f**(stop-start))/(1-f)
        area = step*sum(g(t) for t in range(start+1,stop+1))
        return total,area,g(stop)


@pytest.mark.parametrize("ts,tick",[(100.,k) for k in (10000,710000,720000,725000,734000,742000,750000)]
                                    +[(2.,k) for k in (10,14600,15000)])
def test_silent_filter_native_history(ts,tick):
    end = tick+100
    mass,area,g = geometric_answer(.1,ts,1.,tick,end)
    w = assay(.1,1.,tick,end,[],port=LATIN,initial=60.,rate_tau=ts,mode=1)
    assert not w.contacts.any() and not w.delivered[:2].any()
    close(w.terminal[1],mass)
    for x in (w.terminal[2],w.merged[0,2],w.delivered[2,0,2]):
        close(x,area)
    close(w.state[2],g)
    assert w.delivered[2,0,0]==w.merged[0,0]


@pytest.mark.parametrize("tick",[0,14200,14400,14600,14800,15000])
def test_silent_filter_analytic_history(tick):
    end = tick+100
    mass,area,_ = geometric_answer(.1,2.,1.,tick,end)
    volumes = _measure(_sources(np.zeros(end),.06,"MR",.1,2.,tick),.1,1.,tick,end)["initial"]
    close(volumes["delivered_peak_nS"],mass)
    close(volumes["area_right_nS_ms"],area)


@pytest.mark.parametrize("frozen",[False,True])
def test_mr_first_contact_after_quiescence(frozen):
    w = assay(.1,1.,16000,16100,[(16001,1.)],port=LATIN,initial=60.,rate_tau=2.,mode=1,
              switch=(16000,0) if frozen else None)
    assert w.contacts[1,3,0]==1 and w.terminal[0]==1
    if frozen:
        assert w.terminal[1]==w.terminal[2]==w.state[2]==0.
    else:
        close(w.terminal[1],-math.expm1(-99*.1/2))
        assert w.terminal[2]>0 and w.delivered[2,0,0]==99


def test_mr_freeze_preserves_low_rate_and_quantized_sample_counts():
    start,end=14800,14900
    w = assay(.1,1.,start,end,[],port=LATIN,initial=60.,rate_tau=2.,mode=1,switch=(start,0))
    with localcontext() as ctx:
        ctx.prec=96
        peak = (-D(start)*D(.1)/2).exp()*D(".06")*D(.1)
        close(w.terminal[1],peak*(end-start))
        assert w.merged[0,0]==(end-start)*int(float(peak)>0)
        assert w.merged[0,1]==(end-start)*float(peak)
