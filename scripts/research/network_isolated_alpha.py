"""One passive receiver with native arrivals and optional VL filter, for numerical QA only."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from dn_sca_tus.full_network.backend import neural

EX,IN,SLOW,LATIN = range(4)
AREA = 2


@dataclass
class Window:
    state: np.ndarray
    merged: np.ndarray
    delivered: np.ndarray
    contacts: np.ndarray
    full: np.ndarray
    terminal: np.ndarray


def assay(h,tau,start,stop,pulses=(),*,port=EX,solver=0,mode=2,initial=0.,rate_tau=100.,
          restarted=False,second_start=None,switch=None):
    """The only input to this cell is a list of positive (tick, nS) injections.

    With a positive filter initializer, add one registered but silent LATIN
    self-address. No presynaptic spike is allowed. Repeated observations reset
    only the requested sums and preserve the same synaptic history.
    """
    if not 0<=start<stop or any(not (0<t<=stop and w>=0.) for t,w in pulses):
        raise ValueError("invalid isolated chronology")
    lib = neural._library()
    kind = "VL_R" if port==LATIN else "Lat_E_L"
    ip = np.array([[neural.POPULATIONS.index(kind),0,0,0]],dtype=np.int32)
    fp = np.array([[142.,7.1,-65.,500.,-68.,1.,0.,tau,tau,tau,-65.,0.,0.]],dtype=float)
    link = np.array([[0,0,1,LATIN]],dtype=np.int32)
    ends = np.array([0,int(initial>0.)],dtype=np.int32)
    weight = np.array([[1.,0.,0.,0.,1.]],dtype=float)
    counts = np.zeros(22,dtype=np.int64)
    inputs,pool,units = np.zeros(28),np.zeros(16),np.zeros(128)
    own = (ip,fp,ends,link,weight,counts,inputs,pool,units)
    ctx = lib.neural_new(1,1,5,h,rate_tau,initial,*(x.ctypes.data for x in own))
    if not ctx:
        raise MemoryError
    try:
        if not lib.neural_set_membrane(ctx,solver) or not lib.neural_track_sources(ctx,start):
            raise RuntimeError("initialization")
        stats = np.zeros((3,7))
        raw = np.zeros((2,4,2))
        delivered = np.zeros((3,3,7))
        state,full,terminal = np.zeros(7),np.zeros(3),np.zeros(3)
        actions = {}
        for t,w in pulses:
            actions.setdefault(t-1,[]).append(w)
        breaks = {0,start,stop,*actions}
        if switch is not None:
            breaks.add(switch[0])
        if second_start is not None:
            breaks.add(second_start)
        points = sorted(breaks)
        for tick,end in zip(points,points[1:]):
            if tick==start or tick==second_start:
                lib.neural_reset_window(ctx)
                stats.fill(0)
                if hasattr(lib,"neural_reset_port_area"):
                    lib.neural_reset_port_area(ctx)
            if switch and tick==switch[0]:
                mode = switch[1]
            for w in actions.get(tick,[]):
                if not lib.neural_inject(ctx,0,1,port,w):
                    raise RuntimeError("injection")
            addr = stats.ctypes.data if restarted or tick>=start else None
            if lib.neural_advance(ctx,end-tick,mode,0.,None,-1,None,addr,None)!=1:
                raise RuntimeError("receiver failed")
        lib.neural_state(ctx,0,state.ctypes.data)
        lib.neural_dose(ctx,full.ctypes.data)
        lib.neural_window(ctx,terminal.ctypes.data)
        if counts.any() or not lib.neural_source_stats(ctx,1,start,stop,delivered.ctypes.data,raw.ctypes.data):
            raise RuntimeError("receiver spiked or export failed")
        return Window(state,stats,delivered,raw,full,terminal)
    finally:
        lib.neural_free(ctx)
