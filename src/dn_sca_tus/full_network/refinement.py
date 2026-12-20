"""Four-state numerical sensitivity with fixed per-metric cell rosters.

Callers must verify the provenance, time window and common physical inputs of
the grid before supplying the per-cell data. No estimated convergence,
physiological equivalence band, independent animals or causal interpretation.
"""
from __future__ import annotations

from hashlib import sha256
from itertools import product

import numpy as np

from .endpoints import STATES, effects, reduce_cells
from .spec import finite

CONTRASTS = ("delta_input", "delta_intrinsic", "delta_total", "interaction")


def direction_screen(values):
    """Necessary sign check. Passing never certifies magnitude or convergence."""
    values = tuple(values)
    if len(values) < 3 or any(x is not None and not finite(x) for x in values):
        raise ValueError("need at least three finite or explicitly missing contrasts")
    if any(x is None for x in values):
        return "not_estimable"
    lo, hi = min(values), max(values)
    if lo < 0 < hi:
        return "sign_reversal"
    if lo == hi == 0.:
        return "all_zero"
    if lo == 0. or hi == 0.:
        return "touches_zero"
    return "same_sign_only"


def _validate(groups, grid):
    gids = np.asarray(groups["total"])
    n = len(gids)
    if (not n or gids.dtype.kind not in "iu" or not np.array_equal(np.arange(n), gids)
            or not grid):
        raise ValueError("need a contiguous GID roster and a complete grid")
    for ids in groups.values():
        ids = np.asarray(ids)
        if (ids.ndim != 1 or ids.dtype.kind not in "iu" or not ids.size
                or np.any(ids < 0) or np.any(ids >= n) or np.unique(ids).size != ids.size):
            raise ValueError("invalid GID selection")
    solvers = sorted({method for method, _ in grid})
    intervals = sorted({h for _, h in grid}, reverse=True)
    if (any(not isinstance(s, str) or not s for s in solvers)
            or len(intervals) < 3 or not all(finite(h) and h > 0 for h in intervals)
            or any(a != 2*b for a,b in zip(intervals, intervals[1:]))
            or set(product(solvers, intervals)) != set(grid)):
        raise ValueError("each solver must use the same three or more successively halved steps")
    metrics = None
    for records in grid.values():
        if set(records) != set(STATES):
            raise ValueError("all four states required for each step and solver")
        for data in records.values():
            if metrics is None:
                metrics = tuple(data)
            if not metrics or set(data) != set(metrics):
                raise ValueError("missing or mismatched metric")
            for x in data.values():
                if (not isinstance(x, np.ndarray) or np.ma.isMaskedArray(x) or x.shape != (n,)
                        or x.dtype.kind not in "fiu" or np.any(np.isinf(x))):
                    raise ValueError("need a complete numeric GID vector, NaN for undefined values")
    return solvers, intervals, metrics


def matched_refinement(grid, groups):
    """One seed per call. Axes (solver, dt_ms) → state → metric → full GID vector.

    Return observations and sign diagnostics on an intersection fixed across
    all four states, all step sizes and, separately, both solver families.
    """
    solvers, intervals, metrics = _validate(groups, grid)
    rosters = [(s,) for s in solvers]
    if len(solvers) > 1:
        rosters.append(tuple(solvers))
    observations, screens = [], []
    for methods in rosters:
        scope = "joint" if len(methods)>1 else "within_solver"
        for metric in metrics:
            mask = np.logical_and.reduce([
                np.isfinite(grid[m,h][s][metric]) for m,h,s in product(methods, intervals, STATES)])
            for group, pool in groups.items():
                ids = np.asarray(pool)
                common = ids[mask[ids]]
                fields = dict(scope=scope,population=group,metric=metric,n_cells=len(ids),
                              n_common=len(common),gid_sha256=sha256(common.astype("<i4").tobytes()).hexdigest())
                rows = []
                for method in methods:
                    previous = None
                    for h in intervals:
                        table = grid[method,h]
                        row = dict(fields,solver=method,dt_ms=h)
                        if len(common):
                            raw = {s:reduce_cells(metric,table[s][metric][common]) for s in STATES}
                            res = effects(raw)
                            row.update(raw, **{k:res[k] for k in CONTRASTS})
                        else:
                            row.update(dict.fromkeys((*STATES,*CONTRASTS)))
                        for k in CONTRASTS:
                            row[k+"_abs_step_change"] = (abs(row[k]-previous[k]) if previous and len(common)
                                                          else None)
                        observations.append(row)
                        rows.append(row)
                        previous = row
                for contrast in CONTRASTS:
                    values = [r[contrast] for r in rows]
                    status = direction_screen(values)
                    screens.append(dict(fields,solver="+".join(methods),contrast=contrast,
                        direction=status,minimum=min(values) if len(common) else None,
                        maximum=max(values) if len(common) else None,
                        convergence_established=False))
    return observations, screens
