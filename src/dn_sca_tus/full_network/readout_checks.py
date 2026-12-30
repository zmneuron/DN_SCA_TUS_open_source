"""Validate externally supplied neural events, GID selections and cell vectors."""
from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
from hashlib import sha256

import numpy as np

from .backend.neural import _check_observed, _integer
from .spec import finite

LIMIT = 2**31  # native signed tick/GID fields
PAUSES = ("long_pause_fraction", "long_pause_time_fraction")


def _time(value):
    if (not finite(value) or value < 0 or
            isinstance(value, np.floating) and value.dtype.itemsize > 8 or
            isinstance(value, (int,np.integer)) and int(value) != float(value)):
        raise ValueError("invalid or unrepresentable time")
    return float(value)


def grid_tick(t, dt):
    """Allow just the native multiplication and the rounded decimal-grid time."""
    value, step = _time(t), _time(dt)
    if step <= 0 or value / step >= LIMIT:
        raise ValueError("invalid time step or observation boundary")
    k = round(value / step)
    if k >= LIMIT or (value != k * step and value != float(k * Fraction(str(dt)))):
        raise ValueError("window boundary off the neural grid")
    return k


def _vector(values, *, ids=False):
    if np.ma.isMaskedArray(values):
        raise ValueError("masked observations cannot establish event counts")
    _check_observed(values)
    arr = np.asarray(values)
    if (arr.ndim != 1 or arr.dtype.kind not in ("iu" if ids else "iuf")
            or arr.dtype.itemsize > 8):
        raise ValueError("expected a one-dimensional GID or time vector")
    return arr


def cell_count(raw):
    return _integer(raw.get("n_cells"), "cell count", 1, LIMIT)


def groups_checked(groups, *, partition=False):
    """A scalar denominator is only meaningful for unique, ordered GIDs."""
    if not isinstance(groups, Mapping) or "total" not in groups:
        raise ValueError("need the full contiguous GID roster")
    result = {}
    for key, ids in groups.items():
        v = _vector(ids,ids=True)
        if (not isinstance(key,str) or not key.strip() or not v.size
                or np.any(v[1:]<=v[:-1]) or v[0]<0 or v[-1]>=LIMIT):
            raise ValueError("need a named, ordered, nonempty, unique GID selection")
        result[key] = v.astype(np.int64,copy=False)
    total = result["total"]
    if not np.array_equal(total,np.arange(len(total))) or any(v[-1]>=len(total) for v in result.values()):
        raise ValueError("GIDs outside the complete contiguous roster")
    if partition and len(result)>1:
        ids = np.concatenate([v for k,v in result.items() if k!="total"])
        if not np.array_equal(np.sort(ids),total):
            raise ValueError("named populations must partition all cells exactly once")
    return result


def roster(raw):
    n = cell_count(raw)
    supplied = raw.get("population_gids")
    if not isinstance(supplied,Mapping) or not supplied or "total" in supplied:
        raise ValueError("need separate population GIDs")
    if sum(_vector(v,ids=True).size for v in supplied.values()) != n:
        raise ValueError("population sizes differ from cell count")
    groups = groups_checked({"total":np.arange(n),**supplied},partition=True)
    # A packet that identifies the frozen model must use its registered
    # population blocks.  Without this check a same-size cross-population GID
    # swap can preserve every aggregate count while changing the named
    # readout.  Generic synthetic records without a model_id remain supported.
    receipt = raw.get("receipt")
    if isinstance(receipt, Mapping):
        model_id = receipt.get("model_id")
        if isinstance(model_id, str):
            from .spec import build_default_manifest
            manifest = build_default_manifest()
        else:
            manifest = None
        if manifest is not None and model_id == manifest.model_id:
            expected = registered_groups(manifest)
            if set(groups) != set(expected) or any(
                    not np.array_equal(groups[name], expected[name]) for name in expected):
                raise ValueError("population GIDs differ from the registered model blocks")
    return groups


def _declared_count(table, key, value):
    if key in table and _integer(table[key],key,0,LIMIT) != value:
        raise ValueError(f"{key} differs from observed record")


def _verify_counts(raw, n, ticks, gids, end):
    r = raw["receipt"]
    for key in ("manifest_total_cells","dynamic_backend_cells"):
        _declared_count(r,key,n)
    _declared_count(raw,"spike_count",len(gids))
    _declared_count(r,"n_spikes",len(gids))
    if "duration_ms" in r and grid_tick(r["duration_ms"], r["dt_ms"]) != end:
        raise ValueError("receipt duration differs from event record")
    if "numerics" in r:
        num = r["numerics"]
        if not isinstance(num,Mapping) or _time(num.get("dt_ms")) != r["dt_ms"]:
            raise ValueError("numerical step differs from event record")
    if "spike_sha256" in r:
        events = np.column_stack((ticks,gids)).astype("<i4",copy=False)
        if sha256(events.tobytes()).hexdigest() != r["spike_sha256"]:
            raise ValueError("entire event record differs from receipt")
    groups = roster(raw) if "population_gids" in raw else None
    if "population_spike_counts" not in r:
        return
    counts = r["population_spike_counts"]
    if not isinstance(counts,Mapping) or not counts:
        raise ValueError("invalid population counts")
    if groups is None:
        # Older event-only archives may include a named registered model but
        # omit its per-population indices. Never infer blocks from counts alone.
        from .spec import build_default_manifest
        m = build_default_manifest()
        if r.get("model_id") != m.model_id or n != m.total_cells:
            raise ValueError("population counts without a known roster")
        groups = registered_groups(m)
    if set(counts) != set(groups) - {"total"}:
        raise ValueError("population names differ from receipt")
    observed = np.bincount(gids,minlength=n)
    for key in counts:
        _declared_count(counts,key,int(observed[groups[key]].sum()))


def registered_groups(manifest):
    offset = 0
    result = {"total":np.arange(manifest.total_cells)}
    for population in manifest.populations:
        result[population.name] = np.arange(offset,offset+population.count)
        offset += population.count
    return result


def event_ticks(raw, n, dt, end):
    """Count the full stream first. Only downstream scoring may slice a window."""
    times = _vector(raw["spike_times"])
    ids = _vector(raw["spike_ids"],ids=True)
    if (times.shape != ids.shape or np.any(ids<0) or np.any(ids>=n)
            or not np.isfinite(times).all() or np.any(times<=0)):
        raise ValueError("invalid event train")
    gids = ids.astype(np.int64,copy=False)
    if times.dtype.kind in "iu" and np.any(times>2**53):
        raise ValueError("integer time exceeds binary64 consecutive range")
    values = times.astype(float,copy=False)
    with np.errstate(over="ignore"):
        indices = np.rint(values / float(dt))
    if np.any(indices<1) or np.any(indices>end) or np.any(indices[1:]<indices[:-1]):
        raise ValueError("out-of-range or unsorted event train")
    ticks = indices.astype(np.int64)
    mismatch = indices * float(dt) != values
    if np.any(mismatch):
        # Usually empty for an actual runner. Check decimal aliases by tick,
        # so repeated GIDs at the same instant need only one exact conversion.
        step = Fraction(str(dt))
        keys, lookup = np.unique(ticks[mismatch],return_inverse=True)
        wanted = np.array([float(int(t)*step) for t in keys])
        if not np.array_equal(values[mismatch],wanted[lookup]):
            raise ValueError("spike off the neural time grid")
    _verify_counts(raw,n,ticks,gids,end)
    return ticks,gids


def validate_cells(cells, n, *, require_active=False):
    """Audit support before filtering. Missing interval or port values may be legal."""
    if not isinstance(cells,Mapping) or not cells or (require_active and "active_fraction" not in cells):
        raise ValueError("missing cell endpoints")
    for key,v in cells.items():
        if (not isinstance(key,str) or not key.strip() or key.startswith("n_")
                or not isinstance(v,np.ndarray) or np.ma.isMaskedArray(v) or v.shape!=(n,)
                or v.dtype.kind not in "fiu" or v.dtype.itemsize>8 or np.isinf(v).any()):
            raise ValueError("need one unmasked numeric vector per metric")
    count = cells.get("spike_count")
    if count is not None and (count.dtype.kind not in "iu" or np.any(count<0) or np.any(count>=LIMIT)):
        raise ValueError("need bounded integer spike counts for the complete roster")
    for key in ("active_fraction","firing_rate_hz"):
        if key in cells:
            v = cells[key]
            if (not np.isfinite(v).all() or np.any(v<0)
                    or key=="active_fraction" and not np.isin(v,(0,1)).all()
                    or count is not None and not np.array_equal(v>0,count>0)):
                raise ValueError(f"{key} inconsistent with spike counts")
    for key in ("isi_cv","cv2",*PAUSES):
        if key not in cells:
            continue
        v = cells[key]
        valid = np.isfinite(v)
        if np.any(v<0) or (key=="cv2" and np.any(v>=2)) or (key in PAUSES and np.any(v>1)):
            raise ValueError("invalid interval value")
        if count is None:
            continue
        if key in PAUSES:
            if np.any(valid & (count<2)):
                raise ValueError("pause measure without a complete gap")
        elif (not np.array_equal(valid,count>=3) or key=="isi_cv"
              and np.any(v[valid] > np.sqrt(count[valid].astype(float)-1))):
            raise ValueError("interval support or CV range differs from spike counts")
    if all(k in cells for k in PAUSES):
        a,b = (cells[k] for k in PAUSES)
        if not np.array_equal(np.isfinite(a),np.isfinite(b)) or not np.array_equal(a>0,b>0):
            raise ValueError("inconsistent pause indicators")
        # With exactly two spikes there is one complete interval.  Its pause
        # fraction and time fraction are therefore the same binary value.
        two = (count == 2) & np.isfinite(a)
        if np.any(two & (a != b)):
            raise ValueError("single-gap pause fractions disagree")
