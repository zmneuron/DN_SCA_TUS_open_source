"""Cell-first spike endpoints on a registered GID roster. No animal inference."""
from __future__ import annotations

import math
from fractions import Fraction
from hashlib import sha256
from typing import Mapping

import numpy as np

from .contrast_math import STATES, cell_effects, effects as effects, reduce_cells
from .readout_checks import (
    cell_count, event_ticks, grid_tick as _grid, groups_checked, roster as roster, validate_cells,
)

SPIKE_METRICS = ("spike_count","firing_rate_hz","active_fraction","isi_cv","cv2",
                 "long_pause_fraction","long_pause_time_fraction")
PAUSE_THRESHOLD_MS = 100


def _divide(num,den,valid):
    return np.divide(num,den,out=np.full(len(den),np.nan),where=valid)


def cell_endpoints(raw: Mapping, start_ms: float=0., stop_ms: float | None=None):
    """Count events in (start, stop]. Only use intervals with both ends observed."""
    n=cell_count(raw)
    dt=raw["receipt"]["dt_ms"]
    duration=raw["duration_ms"]
    start=_grid(start_ms,dt)
    stop=_grid(duration if stop_ms is None else stop_ms,dt)
    end=_grid(duration,dt)
    if not 0<=start<stop<=end:
        raise ValueError("invalid scoring window")
    ticks,gids = event_ticks(raw,n,dt,end)
    # A stable cell sort keeps each ordered train and allows complete-interval differences.
    idx=np.argsort(gids,kind="stable")
    ticks=ticks[idx]
    gids=gids[idx].astype(np.int64,copy=False)
    if np.any((np.diff(ticks)==0)&(np.diff(gids)==0)):
        raise ValueError("duplicate spike tick for a cell")
    keep=(ticks>start)&(ticks<=stop)
    t,g=ticks[keep],gids[keep]
    tick_ms = Fraction(str(dt))
    span = float((stop-start) * tick_ms)
    count=np.bincount(g,minlength=n)
    same=g[1:]==g[:-1]
    gaps=np.diff(t)[same]
    owner=g[1:][same]
    def sums(values):
        return np.bincount(owner,weights=values,minlength=n).astype(float)
    intervals=np.maximum(count-1,0)
    accumulated=sums(gaps)
    # CV and CV2 are readouts of integer event intervals.  Reduce each cell
    # from integer ticks before converting once to float.  The former
    # bincount/float path could make a reversed but identical gap sequence
    # differ by a few ulps, creating a spurious interaction at exact zero.
    cv=np.full(n,np.nan,dtype=float)
    cv2=np.full(n,np.nan,dtype=float)
    trains=[[] for _ in range(n)]
    for tick,gid in zip(t.tolist(),g.tolist()):
        trains[int(gid)].append(int(tick))
    for gid in np.flatnonzero(intervals>1).tolist():
        gaps_i=[b-a for a,b in zip(trains[gid],trains[gid][1:])]
        k=len(gaps_i)
        span_i=sum(gaps_i)
        cv_num=k*(k*sum(x*x for x in gaps_i)-span_i*span_i)
        cv_den=(k-1)*span_i*span_i
        if cv_num < 0 or cv_den <= 0:
            raise FloatingPointError("invalid integer ISI moments")
        cv[gid]=math.sqrt(cv_num/cv_den)
        exact_cv2=sum((Fraction(2*abs(a-b),a+b)
                       for a,b in zip(gaps_i,gaps_i[1:])),Fraction(0,1))/(k-1)
        cv2[gid]=float(exact_cv2)
    # Compare integer ticks to an exact rational limit even when dt does not divide 100 ms.
    limit=int(Fraction(PAUSE_THRESHOLD_MS)//tick_ms)
    long=gaps>limit
    # With the left edge excluded, the earliest spike is at start + 1.
    observable=(intervals>0)&((stop-start-1)>limit)
    with np.errstate(over="raise",divide="raise",invalid="raise"):
        rates = count*1000./span
    return {"spike_count":count,"firing_rate_hz":rates,
            "active_fraction":(count>0).astype(float),"isi_cv":cv,"cv2":cv2,
            "long_pause_fraction":_divide(sums(long),intervals,observable),
            "long_pause_time_fraction":_divide(sums(gaps*long),accumulated,observable)}


def summarize_cells(cells, groups):
    groups = groups_checked(groups, partition=True)
    validate_cells(cells,len(groups["total"]),require_active=True)
    summary={}
    for name,gids in groups.items():
        row={"n_cells":len(gids)}
        for key,values in cells.items():
            subset=values[gids]
            valid=subset[np.isfinite(subset)]
            row[key]=reduce_cells(key,valid)
            row["n_"+key]=len(valid)
        row["n_active"]=int(cells["active_fraction"][gids].sum())
        row["n_silent"]=len(gids)-row["n_active"]
        summary[name]=row
    return summary


def decompose_cells(by_state,groups):
    """Run each contrast for available cells and for the same four-way finite subset."""
    if not isinstance(by_state,Mapping) or set(by_state)!=set(STATES):
        raise ValueError("missing or extra exchange state")
    groups = groups_checked(groups, partition=True)
    n=len(groups["total"])
    for data in by_state.values():
        validate_cells(data,n)
    metrics=tuple(by_state["DD"])
    for data in by_state.values():
        if set(data)!=set(metrics):
            raise ValueError("mismatched or nonfinite cell endpoint arrays")
    result={pop:{} for pop in groups}
    for metric in metrics:
        arrays={s:by_state[s][metric] for s in STATES}
        valid={s:np.isfinite(v) for s,v in arrays.items()}
        common=np.logical_and.reduce(list(valid.values()))
        for pop,gids in groups.items():
            matched=gids[common[gids]]
            available={s:gids[mask[gids]] for s,mask in valid.items()}
            a=cell_effects(metric,{s:v[available[s]] for s,v in arrays.items()})
            if all(len(g) == len(matched) for g in available.values()):
                # The intersection is a subset of every available roster.
                b=dict(a,readouts=dict(a["readouts"]))
            else:
                b=cell_effects(metric,{s:v[matched] for s,v in arrays.items()})
            result[pop][metric]=dict(all=dict(a,n={s:len(g) for s,g in available.items()}),
                                     common=dict(b,n=len(matched),
                                          gid_sha256=sha256(matched.astype("<i4").tobytes()).hexdigest()))
    return result
