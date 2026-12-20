"""Cell-first spike endpoints on a registered GID roster. No animal inference."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
from typing import Mapping

import numpy as np

from .spec import finite

SPIKE_METRICS = ("spike_count","firing_rate_hz","active_fraction","isi_cv","cv2",
                 "long_pause_fraction","long_pause_time_fraction")
STATES = ("DD","UD","DU","UU")
PAUSE_THRESHOLD_MS = 100


def _grid(t,dt):
    if not finite(t) or t < 0 or not finite(dt) or dt <= 0:
        raise ValueError("invalid observation time")
    step=round(t/dt)
    if abs(step*dt-t)>1e-9:
        raise ValueError("window boundary off the neural grid")
    return step


def roster(raw):
    n=raw["n_cells"]
    if type(n) is not int or n < 1:
        raise ValueError("invalid native cell count")
    groups={"total":np.arange(n,dtype=np.int64)}
    for name,ids in raw["population_gids"].items():
        gids=np.asarray(ids)
        if (not name or name in groups or gids.ndim!=1 or gids.dtype.kind not in "iu" or
                not gids.size or np.any(gids>=n) or np.any(gids<0)):
            raise ValueError("invalid population raster")
        groups[name]=gids.astype(np.int64,copy=False)
    if len(groups)<2 or not np.array_equal(
            np.sort(np.concatenate(list(groups.values())[1:])), groups["total"]):
        raise ValueError("GID roster must partition all cells exactly once")
    return groups


def _divide(num,den,valid):
    return np.divide(num,den,out=np.full(len(den),np.nan),where=valid)


def cell_endpoints(raw: Mapping, start_ms: float=0., stop_ms: float | None=None):
    """Count events in (start, stop]. Only use intervals with both ends observed."""
    n=raw["n_cells"]
    dt=raw["receipt"]["dt_ms"]
    duration=raw["duration_ms"]
    start=_grid(start_ms,dt)
    stop=_grid(duration if stop_ms is None else stop_ms,dt)
    end=_grid(duration,dt)
    if not 0<=start<stop<=end:
        raise ValueError("invalid scoring window")
    times=np.asarray(raw["spike_times"])
    gids=np.asarray(raw["spike_ids"])
    if (times.ndim!=1 or gids.shape!=times.shape or gids.dtype.kind not in "iu"
            or times.dtype.kind not in "iuf" or not np.isfinite(times).all()
            or np.any(gids<0) or np.any(gids>=n) or np.any(times<=0)
            or np.any(times>duration+1e-9) or np.any(np.diff(times.astype(float))<0)):
        raise ValueError("invalid or unsorted event train")
    ticks=np.rint(times/dt).astype(np.int64)
    if np.any(np.abs(ticks*dt-times)>1e-9) or np.any(ticks<=0) or np.any(ticks>end):
        raise ValueError("spike off the neural time grid")
    # A stable cell sort keeps each ordered train and allows complete-interval differences.
    idx=np.argsort(gids,kind="stable")
    ticks=ticks[idx]
    gids=gids[idx].astype(np.int64,copy=False)
    if np.any((np.diff(ticks)==0)&(np.diff(gids)==0)):
        raise ValueError("duplicate spike tick for a cell")
    keep=(ticks>start)&(ticks<=stop)
    t,g=ticks[keep],gids[keep]
    span=(stop-start)*dt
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
    limit=int(Fraction(PAUSE_THRESHOLD_MS)//Fraction(str(dt)))
    long=gaps>limit
    observable=(intervals>0)&((stop-start)>limit)
    return {"spike_count":count,"firing_rate_hz":count*1000./span,
            "active_fraction":(count>0).astype(float),"isi_cv":cv,"cv2":cv2,
            "long_pause_fraction":_divide(sums(long),intervals,observable),
            "long_pause_time_fraction":_divide(sums(gaps*long),accumulated,observable)}


def reduce_cells(metric, values):
    if not len(values):
        return float("nan")
    return float(np.sum(values)) if metric=="spike_count" else float(np.mean(values))


def summarize_cells(cells, groups):
    summary={}
    for name,gids in groups.items():
        row={"n_cells":len(gids)}
        for key,values in cells.items():
            subset=values[gids]
            if np.isinf(subset).any():
                raise FloatingPointError(f"nonfinite {key}")
            valid=subset[np.isfinite(subset)]
            row[key]=reduce_cells(key,valid)
            row["n_"+key]=len(valid)
        row["n_active"]=int(cells["active_fraction"][gids].sum())
        row["n_silent"]=len(gids)-row["n_active"]
        summary[name]=row
    return summary


def effects(values):
    """Contrast-specific missingness. Keep signed quantities, without causal fractions."""
    dd,ud,du,uu=(values[k] for k in STATES)
    effect=dict(delta_input=ud-dd,delta_intrinsic=du-dd,delta_total=uu-dd,
                interaction=uu-ud-du+dd)
    gap=effect["delta_total"]-(effect["delta_input"]+effect["delta_intrinsic"]+effect["interaction"])
    if np.isfinite(gap) and abs(gap)>1e-10:
        raise ArithmeticError("four-state algebra failed")
    return dict(readouts=values,**effect,closure_error=gap)


def decompose_cells(by_state,groups):
    """Run each contrast for available cells and for the same four-way finite subset."""
    if set(by_state)!=set(STATES):
        raise ValueError("missing or extra exchange state")
    metrics=tuple(by_state["DD"])
    n=len(groups["total"])
    for data in by_state.values():
        if set(data)!=set(metrics) or any(v.shape!=(n,) or np.isinf(v).any() for v in data.values()):
            raise ValueError("mismatched or nonfinite cell endpoint arrays")
    result={pop:{} for pop in groups}
    for metric in metrics:
        arrays={s:by_state[s][metric] for s in STATES}
        valid={s:np.isfinite(v) for s,v in arrays.items()}
        common=np.logical_and.reduce(list(valid.values()))
        for pop,gids in groups.items():
            matched=gids[common[gids]]
            available={s:gids[mask[gids]] for s,mask in valid.items()}
            a=effects({s:reduce_cells(metric,v[available[s]]) for s,v in arrays.items()})
            b=effects({s:reduce_cells(metric,v[matched]) for s,v in arrays.items()})
            result[pop][metric]=dict(all=dict(a,n={s:len(g) for s,g in available.items()}),
                                     common=dict(b,n=len(matched),
                                          gid_sha256=sha256(matched.astype("<i4").tobytes()).hexdigest()))
    return result
