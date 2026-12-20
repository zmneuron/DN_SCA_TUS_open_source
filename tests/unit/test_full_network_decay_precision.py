"""Small-step coefficient accumulation and the binary64 half-unit boundary."""
from decimal import Decimal as D, localcontext
import math

import pytest

from scripts.research.check_network_alpha_tails import exact_area
from scripts.research.network_isolated_alpha import assay, EX, SLOW, LATIN


def same(actual,expected):
    assert bool(actual>0)==bool(float(expected)>0)
    assert math.isclose(actual,float(expected),rel_tol=1e-10,abs_tol=0.)


@pytest.mark.parametrize("h,tau,start,steps",[(.0005,3.64,2920000,1000),(.00025,1.2,1920000,2000),
    (.001,3.64,1456000,500),(.1,100.,700000,100),(.05,100.,1400000,100),
    (.025,100.,2800000,100),(.025,100.,200000,100),(.002,3.64,5000,250)])
def test_small_loss_recurrence(h,tau,start,steps):
    stop = start+steps
    port = SLOW if tau==100 else EX
    v = assay(h,tau,start,stop,[(1,1.)],port=port)
    ref = exact_area([(1,1.)],h,tau,start,stop)[0]
    for x in (v.merged[port,2],v.delivered[1,port,2]):
        same(x,ref)
    with localcontext() as ctx:
        ctx.prec=80
        u = (stop-1)*D(h)/D(tau)
        same(v.state[2*port+2],u*(1-u).exp())


@pytest.mark.parametrize("w",[1.4203147634808937,1.4203147634815])
@pytest.mark.parametrize("solver",[0,1])
def test_two_sides_of_a_rounding_midpoint(w,solver):
    h,tau = .1,1.2
    start = 9070
    v = assay(h,tau,start,start+100,[(31,w)],solver=solver,port=LATIN)
    ref = exact_area([(31,w)],h,tau,start,start+100)[0]
    for x in (v.merged[0,2],v.delivered[1,0,2],v.terminal[2]):
        same(x,ref)


@pytest.mark.parametrize("h,start",[(.1,400000),(.05,800000),(.025,1600000),(.005,8000000)])
def test_long_silent_mr_clock(h,start):
    end = start+100
    trial = assay(h,1.,start,end,[],port=LATIN,initial=60.,rate_tau=100.,mode=1)
    with localcontext() as ctx:
        ctx.prec = 80
        d = (-D(h)/100).exp()
        ref = D(h)*D(".06")*d**(start+1)*(1-d**100)/(1-d)
        same(trial.terminal[1],ref)


@pytest.mark.parametrize("field",["grid","rate","low","rate_seed"])
def test_readback_of_new_coefficients_and_initial_tail_storage(field,monkeypatch):
    import ctypes as ct
    from dn_sca_tus.full_network.backend import neural
    from dn_sca_tus.full_network import FullNetworkRunner,build_default_manifest

    class Corrupt:
        def __init__(self,lib):
            self.lib=lib

        def __getattr__(self,key):
            return getattr(self.lib,key)

        def neural_check_loss(self,c,n,r,decay,low):
            if field=="rate":
                r += 1.e-8
            elif field=="grid":
                ct.c_double.from_address(decay).value=1.
            elif field=="low":
                ct.c_double.from_address(low).value=1.
            else:
                for k in range(n):
                    ct.c_double.from_address(low+8*k).value=0.
            return self.lib.neural_check_loss(c,n,r,decay,low)
    wrapper = Corrupt(neural._library())
    monkeypatch.setattr(neural,"_library",lambda:wrapper)
    runner = FullNetworkRunner(build_default_manifest())
    with pytest.raises(ValueError,match="native decay losses"):
        net = runner._backend({"Lat_to_VL":1e-180} if field=="rate_seed" else {})
        net.close()
