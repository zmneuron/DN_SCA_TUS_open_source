"""Offline integer-event checks. No imports from the simulation or endpoint package."""
from __future__ import annotations

import csv
from hashlib import sha256
import math
from statistics import median

import numpy as np

STATES = ("DD", "UD", "DU", "UU")
CONTRASTS = ("delta_input", "delta_intrinsic", "delta_total", "interaction")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_table(path, rows):
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def gid_digest(ids):
    return sha256(np.asarray(ids, dtype="<i4").tobytes()).hexdigest()


def validate_events(events, cells, ticks, expected=None):
    require(events.ndim == 2 and events.shape[1] == 2 and events.dtype.kind in "iu",
            "expected integer tick/GID pairs")
    t, g = events.T
    require(np.all((t > 0) & (t <= ticks) & (g >= 0) & (g < cells)), "invalid tick or GID")
    require(np.all((t[1:] > t[:-1]) | ((t[1:] == t[:-1]) & (g[1:] > g[:-1]))),
            "unordered or duplicate spikes")
    if expected is not None:
        require(expected == gid_digest(events), "event bytes differ from recorded digest")


def score_window(events, n, start_tick, stop_tick, dt):
    """Complete gaps, individual cell CV and timing of the third spike, using integer sums."""
    require(0 <= start_tick < stop_tick and dt > 0, "invalid window")
    t, g = events.T
    lo, hi = np.searchsorted(t, (start_tick, stop_tick), side="right")
    trains = [[] for _ in range(n)]
    for tick, gid in events[lo:hi].tolist():
        trains[gid].append(tick)
    counts = np.array([len(train) for train in trains], dtype=np.int64)
    cv = np.full(n, np.nan)
    cv2 = np.full(n, np.nan)
    third = np.zeros(n, dtype=np.int64)
    for gid in np.nonzero(counts >= 3)[0]:
        train = trains[gid]
        third[gid] = train[2]
        gaps = [b - a for a, b in zip(train, train[1:])]
        k, span = len(gaps), train[-1] - train[0]
        moment = sum((x * k - span) ** 2 for x in gaps)
        cv[gid] = math.sqrt(moment / (k - 1)) / span
        cv2[gid] = math.fsum(2 * abs(x - y) / (x + y) for x, y in zip(gaps, gaps[1:])) / (k - 1)
    require(np.array_equal(np.isfinite(cv), counts >= 3) and
            np.array_equal(np.isfinite(cv2), counts >= 3), "inconsistent complete intervals")
    return {"spike_count": counts, "third_tick": third, "isi_cv": cv, "cv2": cv2,
            "firing_rate_hz": counts * (1000 / ((stop_tick - start_tick) * dt))}


def support_row(counts, third_tick, dt, ids):
    pool = counts[ids]
    third = third_tick[ids][pool >= 3]
    bins = np.bincount(np.minimum(pool, 3), minlength=4)
    require(sum(bins) == len(ids) and len(third) == bins[3], "support counts differ")
    return dict(n=len(ids), spikes=int(pool.sum()), n_zero=int(bins[0]), n_one=int(bins[1]),
                n_two=int(bins[2]), n_cv_cv2=int(bins[3]), n_intervals=int(np.maximum(pool-1, 0).sum()),
                third_min_ms=float(third.min()*dt) if len(third) else None,
                third_median_ms=float(median(third.tolist())*dt) if len(third) else None,
                third_max_ms=float(third.max()*dt) if len(third) else None)


def overlap(masks, ids):
    """Each row is one state. First binary digit DD, then UD, DU and UU."""
    require(masks.shape[0] == 4 and masks.dtype == np.bool_, "state mask")
    four = masks[:, ids]
    code = np.array([8, 4, 2, 1]) @ four
    hist = np.bincount(code, minlength=16)
    ns = four.sum(axis=1)
    common = ids[code == 15]
    require(hist.sum() == len(ids) and len(common) == hist[15], "incomplete pattern table")
    return dict(n=len(ids), **{f"n_{s}": int(num) for s, num in zip(STATES, ns)},
                smallest_single=int(ns.min()), n_common=len(common),
                loss_vs_smallest=int(ns.min()-len(common)), gid_sha256=gid_digest(common),
                **{f"mask_{i:04b}": int(v) for i, v in enumerate(hist)})


def contrasts(values):
    if any(x is None for x in values):
        return (None,) * 4
    dd, ud, du, uu = values
    return ud - dd, du - dd, uu - dd, math.fsum((uu, dd, -ud, -du))


def means_for_group(records, metric, gids):
    if not len(gids):
        return (None,) * 4
    return tuple(math.fsum(records[state][metric][gids]) / len(gids) for state in STATES)


def compare_optional(actual, expected):
    if expected is None or actual is None:
        require(expected is None and actual is None, "incorrect missing value")
        return 0.
    diff = abs(actual - expected) / max(1., abs(expected))
    require(math.isfinite(diff) and diff <= 1e-10, f"numeric discrepancy {actual} versus {expected}")
    return diff
