"""Non-intervening Lat_E_L → VL_R checks for single-mode network runs.

Projection contacts and the external TUS gate are distinct sources.  Compute
the original right-sampled area and the integral of the *same* delivered
alpha pulses. Neither estimate changes the membrane trajectory.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import math

import numpy as np

from .backend.neural import PORTS, _finite

_FIELDS = ("native_arrived_peak_sum_nS", "delivered_peak_sum_nS", "delivered_alpha_area_nS_ms")


def _require(condition, detail):
    if not condition:
        raise ValueError("terminal projection: " + detail)


@dataclass(frozen=True)
class Projection:
    """An immutable capture after the runner has checked the scaffold and cell tables."""
    mode: str
    dt_ms: float
    lag: int
    weight: float
    alpha_tau: float
    initial_hz: float
    rate_tau: float
    targets: int
    fanout: tuple[int, ...]
    edge_digest: str

    @property
    def edge_count(self):
        return sum(self.fanout)

    @classmethod
    def capture(cls, net):
        rows = [p for p in net.pathways if p["receptor"]=="LATIN"]
        _require(len(rows)==1, "expected one labelled input")
        path = rows[0]
        pid = path["path_id"]
        _require((path["source"],path["target"],path["name"],path["tau_rec_ms"]) ==
                 ("Lat_E_L","VL_R","Lat_to_VL",0), "requires a static Lat to VL path")
        mask = net.edges[:,2]==pid
        block = net.edges[mask]
        t = net.population_gids("VL_R")
        tau = net._fp[t,7]
        lag = round(path["delay_ms"]/net.dt_ms)
        _require(len(block)==path["n_edges"] and np.all(block[:,3]==lag) and
                 np.all(block[:,4]==PORTS.index("LATIN")) and
                 np.array_equal(net._edge4[mask],block[:,1:]),"edge or lag mismatch")
        _require(np.all(tau==tau[0]) and net._paths[pid,0]==path["peak_nS"]
                 and net._paths[pid,2]==0,"weights or receptor constant changed")
        return cls(net.mode,net.dt_ms,lag,float(path["peak_nS"]),float(tau[0]),
                   net.verified_graph["rate_filter_initial_Hz"],net.verified_graph["slow_rate_tau_ms"],
                   len(t),tuple(np.bincount(block[:,0],minlength=len(net.cells)).tolist()),
                   sha256(block.astype("<i4",copy=False).tobytes()).hexdigest())

    def check(self, net, events, start, stop, full, window):
        _require(self==Projection.capture(net),"static projection changed during readout")
        return self.evaluate(events,start,stop,full,window)

    def evaluate(self,events,start,stop,full,window):
        """Use already checked integer events. No direct LATIN injections in this runner."""
        _require(self.mode in ("MP","MR","M0") and 0<=start<stop, "mode or interval")
        _require(self.dt_ms>0 and self.alpha_tau>0 and self.rate_tau>0 and self.initial_hz>=0
                 and self.weight>=0 and self.lag>0 and all(math.isfinite(x) for x in
                 (self.dt_ms,self.alpha_tau,self.rate_tau,self.initial_hz,self.weight)), "invalid constant")
        _require(isinstance(events,np.ndarray) and not np.ma.is_masked(events) and
                 events.dtype.kind in "iu" and events.ndim==2 and events.shape[1]==2,
                 "expected unmasked integer event pairs")
        ticks,gids = np.asarray(events).T
        _require(np.all((ticks>0)&(ticks<=stop)&(gids>=0)&(gids<len(self.fanout))) and
                 np.all((ticks[1:]>ticks[:-1])|((ticks[1:]==ticks[:-1])&(gids[1:]>gids[:-1]))),
                 "invalid event order, time or GID")
        fanout = np.asarray(self.fanout,dtype=np.int64)
        per_spike = fanout[gids]
        active = (per_spike>0) & (self.weight>0)
        emitted = ticks[active].astype(np.int64)
        at = emitted+self.lag
        multiplicity = per_spike[active]
        pending = at>=stop
        inside = ~pending
        _require(np.all((at>0)&(at<=stop+self.lag)), "invalid projected time")
        count = np.bincount(at[inside],weights=multiplicity[inside],minlength=stop)
        mass = count*self.weight
        initial = np.longdouble(self.weight)*self.edge_count*self.initial_hz/1000.
        terms = _sources(mass,initial,self.mode,self.dt_ms,self.rate_tau,start)
        record = dict(schema="terminal-projection/1",projection="Lat_E_L_to_VL_R",
                      mode=self.mode,edge_count=self.edge_count,source_count=int(np.count_nonzero(fanout)),
                      target_count=self.targets,projection_edge_sha256=self.edge_digest,
                      delay_ticks=self.lag,dt_ms=self.dt_ms,contact_peak_nS=self.weight,
                      alpha_tau_ms=self.alpha_tau,initial_filter_Hz=self.initial_hz,
                      initial_delivered_rate_nS_per_ms=float(initial) if self.mode!="MP" else 0.,
                      rate_filter_tau_ms=self.rate_tau,emitted_contacts=int(multiplicity.sum()),
                      pending_contacts=int(multiplicity[pending].sum()),
                      pending_at_stop=int(multiplicity[at==stop].sum()),
                      pending_peak_nS=float(multiplicity[pending].sum()*self.weight),
                      checked_from_spikes=True,is_acoustic_dose=False,trajectory_convergence_verified=False,
                      area_definition="Right-edge sum and analytic integral for the same discrete impulses",
                      peak_definition="Sum projection contributions before final binary64 rounding",
                      origin_definition="Initial rate, graph arrivals before start, graph arrivals in [start,stop)",
                      continuous_input_reconstructed=False)
        for name,a,actual in (("full",0,full),("window",start,window)):
            parts = terms if name=="window" else (terms[0],np.zeros(0),terms[1]+terms[2])
            wide = _measure(parts,self.dt_ms,self.alpha_tau,a,stop,extended=True)
            peak,area,exact = (float(sum(v[k] for v in wide.values())) for k in
                               ("delivered_peak_nS","area_right_nS_ms","area_exact_nS_ms"))
            entries = {name:{k:float(x) for k,x in row.items()} for name,row in wide.items()}
            arrived = int(count[a:].sum())
            _match_native(actual,(arrived*self.weight,peak,area))
            record[name] = dict(start_tick=a,stop_tick=stop,arrived_contacts=arrived,
                                contacts_at_start=int(count[a]),arrived_peak_nS=arrived*self.weight,
                                delivered_peak_nS=peak,area_right_nS_ms=area,area_exact_nS_ms=exact,
                                right_minus_exact_nS_ms=area-exact,
                                initial_fraction=(float(wide["initial"]["area_right_nS_ms"]/
                                  sum(v["area_right_nS_ms"] for v in wide.values())) if area else None),
                                origins=entries,
                                contact_flow=_contact_flow(self,emitted,at,multiplicity,count,
                                                           mass,wide,a,stop))
        _require(record["emitted_contacts"]==record["full"]["arrived_contacts"]+record["pending_contacts"],
                 "contact balance")
        return record


def _contact_flow(spec, emitted, at, degree, count, mass, origins, start, stop):
    """Account for the graph queue even when a rate proxy drives the membrane.

    Spikes in (start, stop] create contacts. The queue consumes [start, stop).
    A spike at start is already in the queue. A delivery at stop is still pending.
    """
    earlier = emitted <= start
    in_queue = at >= start
    pending = at >= stop
    stock = int(degree[earlier & in_queue].sum())
    generated = int(degree[~earlier].sum())
    remaining = int(degree[pending].sum())
    carried = int(degree[earlier & pending].sum())
    incoming = int(degree[earlier & in_queue & ~pending].sum())
    current = int(degree[~earlier & ~pending].sum())
    arrived = int(count[start:].sum())
    # Recovery from the arrival histogram is independent of the emission masks.
    boundary = min(start+spec.lag+1,stop)
    _require(incoming==int(count[start:boundary].sum()) and current==int(count[boundary:].sum())
             and stock==incoming+carried and generated==current+remaining-carried
             and stock+generated==arrived+remaining, "inconsistent graph queue by source period")
    areas = None
    if spec.mode=="MP":
        areas = _mp_area_by_emission(spec,mass,origins,start,boundary,stop)
    return dict(schema="projection-contact-flow/1",surrogate_delivery=spec.mode!="MP",
                scope="positive graph contacts, emissions (start,stop], arrivals [start,stop)",
                projecting_spikes=int(np.count_nonzero(~earlier)),generated=generated,
                start_pending=stock,prewindow_arrivals=incoming,current_arrivals=current,
                still_in_flight_from_before=carried,arrived=arrived,pending=remaining,mp_area=areas)


def _mp_area_by_emission(spec,mass,origins,start,boundary,stop):
    """Retain the pre-arrival tail and split the two sets of in-window arrivals."""
    keys = ("area_right_nS_ms","area_exact_nS_ms")
    parts = {"earlier_arrivals":{k:float(origins["before"][k]) for k in keys}}
    within = np.zeros(2,dtype=np.longdouble)
    for label,lo,hi in (("carried_in",start,boundary),("generated_here",boundary,stop)):
        active = np.flatnonzero(mass[lo:hi])+lo
        factors = _alpha_weights(active,spec.dt_ms,spec.alpha_tau,start,stop,extended=True)
        weights = mass[active].astype(np.longdouble,copy=False)
        sums = np.array([np.sum(f*weights) for f in factors],dtype=np.longdouble)
        _require(np.all(np.isfinite(sums)) and np.all(sums>=0), "invalid emission area")
        within += sums
        parts[label] = {k:float(v) for k,v in zip(keys,sums)}
    for k,v in zip(keys,within):
        ref = origins["within"][k]
        _require((v>0)==(ref>0) and abs(v-ref)<=1.e-10*ref, "emission area mismatch")
    return parts


def _match_native(observed, expected):
    _require(isinstance(observed,dict) and set(observed)==set(_FIELDS),"wrong observation fields")
    for key,ref in zip(_FIELDS,expected):
        val = observed[key]
        _require(_finite(val) and val>=0 and math.isfinite(ref) and ref>=0 and
                 (val>0)==(ref>0) and math.isclose(val,ref,rel_tol=1e-10,abs_tol=0.),
                 "inconsistent "+key)


def _sources(mass, initial, mode, step, tau, split):
    """Forward rate accounting, with graph origins defined by arrival tick."""
    zeros = np.zeros_like(mass,dtype=float)
    if mode=="MP":
        old,new = zeros.copy(),zeros.copy()
        old[:split] = mass[:split]
        new[split:] = mass[split:]
        return zeros,old,new
    if mode=="M0":
        return np.full(len(mass),np.longdouble(step)*initial,dtype=np.longdouble),zeros,zeros
    _require(0.<math.exp(-step/tau)<1.,"unresolvable rate clock")
    # Retain old and new histories even if a single rate sample would round to
    # zero. A whole filter window or its alpha area can still be representable.
    # Neither a gain test nor an age test alone bounds their product. Preserve
    # the exponent range for all rate terms, including the pre-window impulse.
    _require(np.finfo(np.longdouble).minexp<-2048,"extended rate range unavailable")
    kind = np.longdouble
    z = kind(step)/kind(tau)
    d,rise = np.exp(-z),-np.expm1(-z)
    old,new = np.zeros(len(mass),dtype=kind),np.zeros(len(mass),dtype=kind)
    def decay(n):
        with np.errstate(under="ignore"):
            return np.exp(-z*np.arange(1,n+1,dtype=kind))
    initial_peaks = kind(initial)*step*decay(len(mass))
    for a,b,y in ((0,split,old),(split,len(mass),new)):
        active = np.flatnonzero(mass[a:b])+a
        if not active.size:
            continue
        running = kind(0.)
        end = active[-1]+1
        for j in range(active[0],end):
            running = running*d+rise*mass[j]
            y[j] = running
        if running and end<len(mass):
            y[end:] = running*decay(len(mass)-end)
    return initial_peaks,old,new

def _alpha_weights(at,step,tau,start,stop,*,extended=False):
    """Sum and integrate from the later of the impulse or the recording start.

    For alpha(x)=e*x*exp(-x), x measured in time constants, use the finite
    geometric first moment. Computing two long cumulative areas and subtracting
    them would suppress small but positive pre-window tails.
    """
    # Extended exponents are needed *before* weighting a late impulse. For
    # example, exp(-750) may round to zero even if 750*exp(-750) does not.
    offset = np.maximum(start-at,0)
    wide = bool(np.any((offset.astype(float)+1)*(step/tau)>600))
    if wide:
        _require(np.finfo(np.longdouble).minexp<-2048,"extended exponent range unavailable")
    kind = np.longdouble if wide else np.float64
    z = kind(step)/kind(tau)
    q = np.exp(-z)
    p = -np.expm1(-z)
    _require(0.<q<1. and z*q>0., "unresolved projection decay")
    n = ((stop-at)-offset).astype(kind)
    a,u = offset.astype(kind)*z,n*z
    with np.errstate(under="ignore"):
        scale = np.exp(1-a)
    vanished = -np.expm1(-u)
    # b(u)=1-(1+u) exp(-u), with a near-zero expansion of integral x exp(-x).
    b = vanished-u*np.exp(-u)
    small = u<.01
    x = u[small]
    b[small] = x*x*(.5+x*(-1/3+x*(1/8+x*(-1/30+x*(1/144-x/840)))))
    # 1-q^n - n (1-q) q^n = b(nz) + n (z-p) q^n
    extra = z-p if z>=.01 else z*z*(.5+z*(-1/6+z*(1/24+z*(-1/120+z*(1/720-z/5040)))))
    exact = tau*scale*(a*vanished+b)
    right = step*scale*(q/p)*(a*vanished+(z/p)*(b+n*extra*np.exp(-u)))
    if extended:
        return right,exact
    return right.astype(float),exact.astype(float)


def _measure(parts,step,tau,start,stop,*,extended=False):
    values = {}
    for name,peaks in zip(("initial","before","within"),parts):
        at = np.flatnonzero(peaks)
        right,exact = _alpha_weights(at,step,tau,start,stop,extended=True)
        weights = peaks[at].astype(np.longdouble,copy=False)
        cast = np.longdouble if extended else float
        totals = dict(delivered_peak_nS=cast(np.sum(peaks[start:],dtype=np.longdouble)),
                      area_right_nS_ms=cast(np.sum(right*weights)),
                      area_exact_nS_ms=cast(np.sum(exact*weights)))
        _require(all(math.isfinite(v) and v>=0 for v in totals.values()), "invalid area")
        values[name] = totals
    return values
