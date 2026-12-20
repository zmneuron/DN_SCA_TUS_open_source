"""Boundary cases from the independent Lat→VL audit and related float conversions."""
from fractions import Fraction as Q

import numpy as np
import pytest

from dn_sca_tus.full_network import DiseaseProfile, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.terminal import Projection

SMALL = Q(1,10**400)
ABOVE = 100+Q(1,10**16)
PROFILE = "SCA_unspecified"
LABEL = "Lat_to_VL"
CASE = build_default_manifest()


@pytest.mark.parametrize("value",[SMALL,-SMALL,ABOVE,10**400])
@pytest.mark.parametrize("entry",["snapshot","backend","legacy"])
def test_unrepresentable_or_outside_weight(value,entry):
    cfg = {LABEL:value}
    with pytest.raises(ValueError):
        if entry=="snapshot":
            DiseaseProfile("precision",cfg).snapshot(CASE)
        elif entry=="legacy":
            FullNetworkRunner(CASE,disease_overrides=cfg)
        else:
            circuit=NeuralCircuit(overrides=cfg)
            circuit.close()


def test_regular_nonzero_and_exact_endpoints():
    for value in (0,0.,Q(0),100,np.float64(.4),Q(1,3),1e-100):
        d = DiseaseProfile("ordinary",{LABEL:value}).snapshot(CASE)
        assert d.pathway_overrides[LABEL]==float(value)


@pytest.mark.parametrize("sign",[-1,1])
def test_nonzero_intrinsic_field_disappears(sign):
    with pytest.raises(ValueError):
        DiseaseProfile("bias",{},intrinsic_overrides={"VL_R":{"bias_pA":sign*SMALL}}).snapshot(CASE)


def test_nonzero_injection_does_not_turn_into_sham():
    net=NeuralCircuit()
    try:
        with pytest.raises(ValueError):
            net.inject("Lat_E_L",0,1,0,SMALL)
        assert net.injection_count==0
    finally:
        net.close()


@pytest.mark.skipif(np.finfo(np.longdouble).minexp>=np.finfo(float).minexp,reason="no extended exponent")
@pytest.mark.parametrize("field",["weight","current","phase","spindle"])
def test_extended_exponent_rejected_before_step(field):
    v = np.longdouble("1e-400")
    assert v>0 and float(v)==0
    a = np.zeros(4,dtype=np.longdouble)
    a[2]=v
    if field=="weight":
        with pytest.raises(ValueError):
            DiseaseProfile("extended",{LABEL:v}).snapshot(CASE)
        return
    net=NeuralCircuit()
    try:
        if field=="current":
            with pytest.raises(ValueError):
                net._current_array(a,4)
        else:
            phase = a if field=="phase" else np.zeros(4)
            spindle = np.tile(a,(4,1)) if field=="spindle" else np.zeros((4,4))
            with pytest.raises(ValueError):
                net.advance(phase,0.,spindle,np.zeros(4))
            assert net._tick==0
    finally:
        net.close()


@pytest.mark.parametrize("solver",["euler","exponential_midpoint"])
def test_underresolved_synapse_fails_at_construction(solver):
    def build(tau):
        return NeuralCircuit(dt_ms=.1,membrane_solver=solver,intrinsic_overrides={"VL_R":{"tau_ex_ms":tau}})
    with pytest.raises(ValueError,match="unresolved alpha"):
        net=build(.1/728)
        net.close()
    for tau in (.1/700,1.,1.7):
        net=build(tau)
        net.close()


@pytest.mark.parametrize("kind",["ids","times"])
def test_masked_event_rejected_by_native_export(kind):
    net=NeuralCircuit()
    try:
        for _ in range(10):
            net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
        t,g=net.spikes()
        good=net.verified_events(t,g)
        assert len(good)
        mask=np.zeros(len(g),bool)
        mask[0]=True
        if kind=="ids":
            g=np.ma.array(g,mask=mask)
        else:
            t=np.ma.array(t,mask=mask)
        with pytest.raises(RuntimeError):
            net.verified_events(t,g)
    finally:
        net.close()


@pytest.mark.parametrize("fault",["masked","duplicate","reversed","before","late","float","negative","oversize"])
def test_order_and_identity_at_observer(fault):
    # Both source GIDs have no fanout. The readout alone cannot reveal a bad input.
    obs=Projection("MP",.1,3,1.,1.,60.,100.,1,(0,0),"input_control")
    normal=np.array([[1,0],[2,1]],dtype=np.int64)
    empty=dict(native_arrived_peak_sum_nS=0.,delivered_peak_sum_nS=0.,delivered_alpha_area_nS_ms=0.)
    assert obs.evaluate(normal,0,3,empty,empty)["checked_from_spikes"]
    broken={"masked":np.ma.array(normal,mask=[[False,False],[False,True]]),
            "duplicate":np.tile(normal[0],(2,1)),"reversed":normal[::-1],"before":normal-[1,0],
            "late":normal+[2,0],"float":normal.astype(float),"negative":normal-[0,1],
            "oversize":normal+[0,1]}[fault]
    with pytest.raises(ValueError,match="event"):
        obs.evaluate(broken,0,3,empty,empty)
