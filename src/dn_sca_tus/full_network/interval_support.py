"""Cell selection diagnostics for synthetic four-state comparisons.

A GID can be followed across conditions of one fixed graph. It cannot join
separate animals. Callers must verify graph, clocks, condition definitions,
command histories and computational seed before supplying arrays.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256

import numpy as np

from .contrast_math import BASIS, STATES, cell_effects
from .refinement import CONTRASTS
from .spec import finite

# Only the first is a mathematical minimum. The other two are engineering probes.
THRESHOLDS = (3, 11, 31)
METRICS = ("isi_cv", "cv2")


def _roster(groups):
    if not isinstance(groups, Mapping) or "total" not in groups:
        raise ValueError("need a full GID roster")
    roster = {}
    for name, value in groups.items():
        ids = np.asarray(value)
        if (not isinstance(name, str) or not name or np.ma.isMaskedArray(value) or ids.ndim != 1
                or not ids.size or ids.dtype.kind not in "iu" or np.any(ids[1:] <= ids[:-1])):
            raise ValueError("each population needs ordered, unique GIDs")
        roster[name] = ids
    n = len(roster["total"])
    if n > 2**31 or not np.array_equal(roster["total"], np.arange(n)):
        raise ValueError("total GIDs must be contiguous")
    if len(roster)>1:
        parts = np.concatenate([v for k,v in roster.items() if k!="total"])
        if len(parts)!=n or not np.array_equal(np.sort(parts), np.arange(n)):
            raise ValueError("named populations must partition the full roster")
    return roster


def _validate_state(state, n):
    if not isinstance(state, Mapping):
        raise ValueError("missing cell endpoints")
    for metric in ("spike_count", *METRICS):
        v = state.get(metric)
        if (not isinstance(v, np.ndarray) or np.ma.isMaskedArray(v) or v.shape != (n,)
                or v.dtype.kind not in "fiu" or np.isinf(v).any() or np.any(v<0)):
            raise ValueError(f"invalid {metric} vector")
    count = state["spike_count"]
    if count.dtype.kind not in "iu" or np.any(count > 2**31-1):
        raise ValueError("need bounded integer neural spike counts")
    valid = count >= 3
    for metric in METRICS:
        if not np.array_equal(np.isfinite(state[metric]), valid):
            raise ValueError("interval estimates require at least two complete gaps")
    # Positive gaps give CV2 < 2 and sample CV <= sqrt(number of gaps).
    if (np.any(state["cv2"][valid] >= 2) or
            np.any(state["isi_cv"][valid] > np.sqrt(count[valid].astype(float)-1))):
        raise ValueError("interval values outside their mathematical range")


def _settings(grid, n):
    if not isinstance(grid, Mapping) or not grid:
        raise ValueError("missing numerical settings")
    for key, records in grid.items():
        if (not isinstance(key,tuple) or len(key)!=2 or not isinstance(key[0],str) or not key[0]
                or not finite(key[1]) or key[1]<=0 or not isinstance(records, Mapping)
                or set(records)!=set(STATES)):
            raise ValueError("each (solver, step) needs four states")
        for state in records.values():
            _validate_state(state,n)
    solvers = sorted({m for m,h in grid})
    steps = sorted({h for m,h in grid}, reverse=True)
    if len(grid)>1 and (len(steps)<3 or len(grid)!=len(solvers)*len(steps)
                        or any(a!=2*b for a,b in zip(steps,steps[1:]))):
        raise ValueError("joint comparisons need a complete grid of successively halved steps")
    return [(m,h) for m in solvers for h in steps]


def _level(grid, settings, pool, available, threshold):
    mask = available[:,pool] >= threshold
    chosen = pool[np.all(mask,axis=0)]
    rows = []
    for m,h in settings:
        row = {"solver":m, "dt_ms":float(h)}
        for key in METRICS:
            if len(chosen):
                effect = cell_effects(key, {s:grid[m,h][s][key][chosen] for s in STATES})
                row[key] = {**effect["readouts"], **{k:effect[k] for k in CONTRASTS}}
            else:
                row[key] = dict.fromkeys((*STATES,*CONTRASTS))
        rows.append(row)
    return dict(min_spikes=threshold, min_complete_isis=threshold-1,
                available_by_state=dict(zip(STATES,map(int,mask.sum(axis=1)))),
                n_common=len(chosen), gid_sha256=sha256(chosen.astype("<i4").tobytes()).hexdigest(),
                settings=rows)


def _screen(levels, metric, contrast):
    table = [[row[metric][contrast] for row in level["settings"]] for level in levels.values()]

    def reverses(sequence):
        values = [x for x in sequence if x is not None]
        return bool(values and min(values)<0<max(values))

    return dict(has_missing=any(None in row for row in table),
                includes_exact_zero=any(0. in row for row in table),
                threshold_reversal_in_any_setting=any(reverses(v) for v in zip(*table)),
                setting_reversal_at_any_threshold=any(reverses(v) for v in table))


def interval_support(grid, groups):
    """Report nested CV and CV2 comparisons on identical GIDs for every supplied condition.

    grid[(solver, dt_ms)][state] contains the cell_endpoints vectors. For each
    threshold, a GID must have the required count in every supplied setting and
    state. No interval truncation is performed. Signs use differences before
    rounding the population means, without a significance test or dead band.
    """
    roster = _roster(groups)
    settings = _settings(grid, len(roster["total"]))
    minimum = np.stack([np.minimum.reduce([grid[k][s]["spike_count"] for k in settings])
                        for s in STATES])
    populations = {}
    for name, ids in roster.items():
        levels = {str(t):_level(grid,settings,ids,minimum,t) for t in THRESHOLDS}
        summaries = {metric:{effect:_screen(levels,metric,effect) for effect in CONTRASTS}
                     for metric in METRICS}
        populations[name] = dict(n_cells=len(ids),levels=levels,screens=summaries)
    return dict(schema="engineering-interval-support/2",contrast_basis=BASIS,
                scope="within_one_setting" if len(settings)==1 else "across_settings_and_states",
                minimum_spikes=list(THRESHOLDS), mathematical_minimum=3, settings=len(settings),
                state_rule="available_by_state intersects settings; common then intersects all states",
                selection="depends_on_output_spike_counts", intervals="all_complete_within_window",
                sign_screen="raw_signed_differences_only", metadata_verified=False,
                independent_animal_inference=False, numerical_convergence_established=False,
                biological_validation=False, populations=populations)
