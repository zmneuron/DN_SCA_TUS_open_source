"""Cell-first spike endpoints on a registered GID roster. No animal inference."""
from __future__ import annotations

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
    mean=_divide(accumulated,intervals,intervals>0)
    variance=_divide(sums((gaps-mean[owner])**2),intervals-1,intervals>1)
    cv=np.sqrt(variance)/mean
    adjacent=owner[1:]==owner[:-1]
    cv2_sum=np.bincount(owner[1:][adjacent],
                        weights=(2.*np.abs(np.diff(gaps))/(gaps[1:]+gaps[:-1]))[adjacent],
                        minlength=n)
    cv2=_divide(cv2_sum,intervals-1,intervals>1)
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
    groups = groups_checked(groups)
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
    groups = groups_checked(groups)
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
