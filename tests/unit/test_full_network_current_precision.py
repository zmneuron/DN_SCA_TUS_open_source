"""Explicit engineering errors in binary64 samples on a picosecond grid."""
from fractions import Fraction as Q
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network import CurrentDrive, make_synthetic_waveform, replay_current
from dn_sca_tus.full_network.replay import verify_delivery


def replay(v,sample_ms,step_ms,span_ms):
    w=make_synthetic_waveform(v,sample_interval_ms=sample_ms,receptor="EPSC",holding_mV=-60.)
    return replay_current(w,dt_ms=step_ms,duration_ms=span_ms)


def test_a_completed_zero_cycle_does_not_leak_into_next_step():
    piece=[87614.25,-87614.25,-81814.,0.,81814.]
    v=piece*3000
    r=replay(v,.02,.1,300.)
    assert r.charge_pA_ms==0. and not np.any(r.mean_current_pA)
    assert r.replay_sha256==replay(v+[1.e308],.02,.1,300.).replay_sha256
    assert replay([1.e308,1.e308,-1.e308,-1.e308],.025,.1,.1).charge_pA_ms==0.


@pytest.mark.parametrize("v,s,h,duration",[
    ([2.**36,0.,0.],.01,.03,.03),
    ([2.**35],.1,.1,.1),
    ([2.**22,0.,0.]*3000,.01,.03,90.)])
def test_do_not_hide_unrepresentable_or_accumulated_errors(v,s,h,duration):
    with pytest.raises(ArithmeticError):
        replay(v,s,h,duration)


@pytest.mark.parametrize("sample,step",[(7,25),(11,100),(53,35),(5,50)])
def test_nonintegral_sample_ratios(sample,step):
    v=np.random.default_rng(20261220).uniform(-1.e5,1.e5,size=160)
    r=replay(v,sample/1000,step/1000,.7)
    for t,output in enumerate(r.mean_current_pA):
        expected=sum(Q(v[us//sample]) for us in range(t*step,(t+1)*step))/step
        assert output==float(expected)
    assert abs(Q(r.charge_pA_ms)-sum(Q(v[us//sample]) for us in range(700))/1000)<=Q(1,10**9)


def scenario(n,amplitude):
    values=np.full(n,amplitude)
    values[0]*=-1.
    r=replay(values,.1,.1,n/10)
    d=CurrentDrive(r,"Lat_E_L",0)
    b=SimpleNamespace(_tick=n+1,dt_ms=.1,population_gids=lambda p:[1582],_fp={(1582,5):.6})
    _,x,info=d.plan(b,"D_sham",(n+1)/10)
    events=np.array([[2,1582]],dtype="<i4")
    removed=np.zeros(n+1,np.uint8)
    removed[2:8]=1
    native={}
    for i,group in enumerate(["applied","refractory_excluded"]):
        seg=x[removed==i]
        for k,v in [("inward",seg),("absolute",abs(seg))]:
            native[group+"_"+k+"_pA_ms"]=float(sum(map(Q,v),Q(0))/10)
    b.waveform_charge=lambda:dict(native)
    b.waveform_samples=lambda:(x.copy(),removed.copy())
    return (d,b,events,x,info),native


@pytest.mark.parametrize("direction",[-1,1])
def test_tie_retains_the_prior_rounding_failure(direction):
    args,native=scenario(849,(99999.+27*2**-29)*direction)
    info=args[-1]
    for k in ["inward","absolute"]:
        name="applied_"+k+"_pA_ms"
        # Opposite side of the exact midpoint. Both values meet 1e-9.
        side=direction if k=="inward" else 1
        original=native[name]
        native[name]=math.nextafter(original,side*math.inf)
        coefficient=(8-849)*direction if k=="inward" else 849-6
        exact=Q(99999.+27*2**-29)*coefficient/10
        assert Q(original)+Q(native[name])==2*exact
    verify_delivery(*args)
    assert all(info[k]==x for k,x in native.items())
    assert max(abs(info[k]) for k in ["charge_balance_residual_pA_ms","absolute_charge_residual_pA_ms"])<=1.e-9
    assert not info["charge_audit"]["rounded_comparisons"]["absolute"]["legacy_passed"]


def test_single_group_out_of_bounds_fails_despite_a_valid_command():
    args,native=scenario(994,85000.25)
    native["applied_absolute_pA_ms"]=8398024.700000001
    with pytest.raises(ArithmeticError,match="applied_absolute"):
        verify_delivery(*args)


@pytest.mark.parametrize("fault",["sign","mask","address","command","combined","swap","hidden","missing"])
def test_reject_corrupt_native_or_regrouped_outputs(fault):
    args,native=scenario(99,125.)
    _,net,_,x,info=args
    received,mask=net.waveform_samples()
    net.waveform_samples=lambda:(received,mask)
    if fault=="sign":
        received[1]*=-1
    elif fault=="mask":
        mask[7]=0
    elif fault=="address":
        info["gid"]+=1
    elif fault=="command":
        x[1]=0.
    elif fault=="combined":
        native["applied_inward_pA_ms"]+=.75e-9
        native["refractory_excluded_inward_pA_ms"]+=.75e-9
    elif fault=="swap":
        native["applied_inward_pA_ms"]+=1.
        native["refractory_excluded_inward_pA_ms"]-=1.
    elif fault=="hidden":
        native["biological_validation"]=True
    else:
        native.pop("applied_absolute_pA_ms")
    with pytest.raises((ArithmeticError,RuntimeError)):
        verify_delivery(*args)
