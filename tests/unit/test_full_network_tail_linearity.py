"""The sum of correctly rounded components can differ from the rounded sum."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network.backend import neural
from dn_sca_tus.full_network.source_ports import verify_sources
from scripts.research.check_network_alpha_tails import exact_area


def pair(start,weight):
    # GID 0 fires exactly once. Graph and synthetic arrivals at GID 1 both
    # occur at tick 2. No further inputs, all tick counts and arrays are native.
    n = object.__new__(neural.NeuralCircuit)
    n._ctx = None
    n._lib = neural._library()
    n._solver_index = 0
    n._membrane_solver = "euler"
    n.dt_ms = .1
    n.mode = "MP"
    n._tick = 0
    n._nslots,n._nstep = 4,start+100
    n._source_start = n._observation = None
    n._wave_charge = np.zeros(4)
    n._wave_audit = None
    n.cells = [dict(gid=0,population="PC_L"),dict(gid=1,population="Lat_E_L")]
    n._lookup = {"PC_L":np.array([0]),"Lat_E_L":np.array([1])}
    n.starts = np.full(23,2)
    n._ip = np.array([[5,0,0,0],[6,0,0,0]],np.int32)
    n._fp = np.array([[142,7,-65,-45,-65,1,0,1.2,1.1,1.,-65,0.,0.]]*2,float)
    n._offset = np.array([0,1,1],np.int32)
    n.edges = np.array([[0,1,0,1,0]],np.int32)
    n._edge4 = n.edges[:,1:].copy()
    n._paths = np.array([[weight,0.,0.,0.,1.]])
    n.pathways = [dict(peak_nS=weight,tau_rec_ms=0,delay_ms=.1,path_id=0)]
    n.population_counts = np.zeros(22,np.int64)
    n._input,n._motor,n._units = np.zeros(28),np.zeros((4,4)),np.zeros((4,4,8))
    n._native_buffers = (n._ip,n._fp,n._offset,n._edge4,n._paths,n.population_counts,
                         n._input,n._motor,n._units)
    n._ctx = n._lib.neural_new(2,1,4,.1,100.,0.,*(a.ctypes.data for a in n._native_buffers))
    assert n._ctx and n._lib.neural_set_membrane(n._ctx,0)
    n.track_port_sources(start)
    n.inject("Lat_E_L",0,2,0,weight)
    args = (np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
    n.advance(*args,dc_pA=[1.e6,0.],neural_steps=1)
    n.advance(*args,neural_steps=start-1)
    n.observe_ports()
    n.advance(*args,neural_steps=100)
    ev = n.verified_events(*n.spikes())
    assert ev.tolist()==[[1,0]]
    return n,ev,SimpleNamespace(dt_ms=.1,arrival_ticks=[2],peaks=[weight],target_gids=np.array([1]))


@pytest.mark.parametrize("start,weight",[(9037,1.),(9037,1.2),(9037,3.),(9000,1.),(9600,1.),(40,.5)])
def test_preserve_independent_source_rounding(start,weight):
    n,ev,gate = pair(start,weight)
    try:
        ref = exact_area([(2,weight)],.1,1.2,start,start+100)[0]
        st,src = n.port_stats(),n.port_sources()
        one = src["delivered"][:2,1,0,2]
        assert all(math.isclose(x,float(ref),abs_tol=0.,rel_tol=1e-10) for x in one)
        assert math.isclose(st[1,0,2],float(2*ref),abs_tol=0.,rel_tol=1e-10)
        if (start,weight)==(9037,1.):
            assert one.sum()==0 and st[1,0,2]==math.ulp(0.)
        result = verify_sources(n,ev,gate,st,src,start)
        assert result["native_window_verified"]
    finally:
        n.close()


@pytest.mark.parametrize("who",["merged","graph","injected"])
def test_single_ulp_tampering_always_rejected(who):
    n,ev,gate = pair(9037,1.)
    try:
        st,src = n.port_stats(),n.port_sources()
        if who=="merged":
            st[1,0,2]=0.
        else:
            src["delivered"][int(who=="injected"),1,0,2]=math.ulp(0.)
        with pytest.raises(RuntimeError):
            verify_sources(n,ev,gate,st,src,9037)
    finally:
        n.close()


@pytest.mark.parametrize("fault",["inside_half_ulp","negative","nonfinite","invisible_sum","lost_merged"])
def test_hidden_source_corruption_must_not_pass_on_identical_rounded_output(fault,monkeypatch):
    n,ev,gate = pair(9037,1.)
    try:
        held = n._area_guards(9037)
        if fault=="inside_half_ulp":
            held[1,1,0]*=.95
        if fault=="negative":
            held[1,1,0]*=-1
        if fault=="nonfinite":
            held[1,1,0]=np.nan
        if fault=="invisible_sum":
            held[1:,1,0]=0.
        if fault=="lost_merged":
            held[0,1,0]=0.
        monkeypatch.setattr(n,"_area_guards",lambda start:held)
        with pytest.raises(ArithmeticError):
            verify_sources(n,ev,gate,n.port_stats(),n.port_sources(),9037)
    finally:
        n.close()
