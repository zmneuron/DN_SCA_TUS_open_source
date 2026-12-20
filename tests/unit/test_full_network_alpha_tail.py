"""Check the sign and representable amount, not an absolute tolerance near zero."""
from decimal import Decimal as D, localcontext
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network.source_ports import _gate_stats
from dn_sca_tus.full_network.terminal import _alpha_weights, _measure
from scripts.research.check_network_alpha_tails import exact_area
from scripts.research.network_isolated_alpha import assay, EX, IN, SLOW, LATIN


def close(actual,expected):
    rounded = float(expected)
    assert (actual>0)==(rounded>0)
    assert math.isclose(actual,rounded,rel_tol=1e-10,abs_tol=0.)


def state_reference(history,h,tau,stop):
    with localcontext() as ctx:
        ctx.prec = 70
        return sum(D(w)*u*(1-u).exp() for at,w in history if at<stop
                   for u in (D(h)*(stop-at)/D(tau),))


@pytest.mark.parametrize("h",[.1,.05,.025])
@pytest.mark.parametrize("solver",[0,1])
@pytest.mark.parametrize("tau,port,age",[(1.1,EX,795),(1.2,EX,750),(.5,EX,750.8),
                                         (2.5,IN,755),(1.1,SLOW,745),(1.,LATIN,747),(1.,LATIN,830)])
def test_passive_receiver_tails(h,solver,tau,port,age):
    start = 1+round(age*tau/h)
    stop = start+round(10*tau/h)
    history = [(1,1.)]
    ref,_ = exact_area(history,h,tau,start,stop)
    trial = assay(h,tau,start,stop,history,solver=solver,port=port,restarted=True)
    j = EX if port==LATIN else port
    assert not trial.contacts.any() and not trial.delivered[[0,2]].any()
    for row in (trial.merged[j],trial.delivered[1,j]):
        assert not row[[0,1,3,4,5,6]].any()
        close(row[2],ref)
    close(trial.state[2+2*j],state_reference(history,h,tau,stop))
    if port==LATIN:
        close(trial.terminal[2],ref)
        close(trial.full[2],exact_area(history,h,tau,0,stop)[0])
        assert trial.terminal[:2].tolist()==[0.,0.]


@pytest.mark.parametrize("h,tau,start,stop,at",[
    (.1,.5,3755,3855,1),(.1,1.2,9000,9100,1),(.1,1.,7500,7600,31),
    (.1,1.,8000,8100,1),(.002,3.64,19750,20000,19999),
    (.1,1.2,9036,9136,1),(.1,1.2,9036,9136,2)])
def test_analytic_projection_late_weights(h,tau,start,stop,at):
    ref,integral = exact_area([(at,1.)],h,tau,start,stop)
    r,x = _alpha_weights(np.asarray([at]),h,tau,start,stop)
    close(r[0],ref)
    close(x[0],integral)


@pytest.mark.parametrize("h,tau,start,stop,history",[
    (.1,.5,3755,3855,[(1,1.)]),(.1,1.2,9000,9100,[(1,.2)]),(.1,1.2,9600,9700,[(1,1.)]),
    (.1,1.2,9000,9100,[(1,1e15)]),(.002,3.64,19750,20000,[(19999,1.)]),
    (.1,1.2,9036,9136,[(1,1.),(2,.8)]),(.1,1.2,9036,9136,[(1,.01),(2,10.)]),
    (.1,1.2,9600,9700,[(1,.2),(9699,.3),(9700,2.)])])
def test_gate_tail_sum(h,tau,start,stop,history):
    schedule=SimpleNamespace(arrival_ticks=[t for t,_ in history],peaks=[w for _,w in history],dt_ms=h)
    expected = exact_area(history,h,tau,start,stop)[0]
    observed = _gate_stats(schedule,start,stop,tau)
    close(observed[2],expected)
    assert observed[0]==sum(start<=t<stop for t,_ in history)


@pytest.mark.parametrize("weight",[1e-10,.4,1.,3.,1e15])
def test_terminal_delays_rounding_until_after_multiplication(weight):
    begin,end=9000,9100
    hist = [(1,weight),(2,weight*.8)]
    mass = np.zeros(end)
    for t,w in hist:
        mass[t]=w
    empty = np.zeros(end)
    volumes = _measure((empty,mass,empty),.1,1.2,begin,end)["before"]
    ref,integral = exact_area(hist,.1,1.2,begin,end)
    close(volumes["area_right_nS_ms"],ref)
    close(volumes["area_exact_nS_ms"],integral)


@pytest.mark.parametrize("port",[EX,IN,SLOW,LATIN])
@pytest.mark.parametrize("solver",[0,1])
def test_absence_reactivation_and_reset(port,solver):
    quiet = assay(.1,1.2,100,110,[(110,1.)],port=port,solver=solver)
    assert not quiet.merged.any() and not quiet.contacts.any() and not quiet.delivered.any()
    j = 0 if port==LATIN else port
    pulses = [(1,1.),(9640,.4),(9666,.5)]
    trial = assay(.1,1.2,9600,9700,pulses,port=port,solver=solver,restarted=True,second_start=9650)
    assert trial.merged[j,0]==1 and trial.delivered[1,j,0]==trial.contacts[1,port,0]==2
    for a,start in ((trial.merged[j,2],9650),(trial.delivered[1,j,2],9600)):
        close(a,exact_area(pulses,.1,1.2,start,9700)[0])
    close(trial.state[2+2*j],state_reference(pulses,.1,1.2,9700))


def test_slow_tail_after_large_number_of_steps():
    pulses = [(1,1.)]
    trial = assay(.1,100.,750000,750100,pulses,port=SLOW)
    close(trial.merged[2,2],exact_area(pulses,.1,100.,750000,750100)[0])
