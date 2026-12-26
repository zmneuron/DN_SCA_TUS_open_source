"""Four-state contrasts before rounding the population summaries.

Inputs are the represented cell values. This cannot undo upstream errors in
event detection, interval estimation or integration of a conductance.
"""
from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
import math

import numpy as np

STATES = ("DD", "UD", "DU", "UU")
BASIS = "exact_reduction_of_represented_cells"


def _rounded(q: Fraction | None) -> float:
    if q is None:
        return math.nan
    try:
        x = float(q)
    except OverflowError as exc:
        raise FloatingPointError("contrast or readout exceeds binary64 range") from exc
    if not math.isfinite(x) or (q and not x):
        raise FloatingPointError("binary64 cannot preserve the sign of this readout")
    return x


def _scalar(value) -> Fraction | None:
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        exact = Fraction(int(value))
        if exact != _rounded(exact):
            raise ValueError("readout is not exactly representable in binary64")
        return exact
    if not isinstance(value, (float, np.floating)):
        raise ValueError("need a real scalar, with NaN only for missing readouts")
    if np.isnan(value):
        return None
    if not np.isfinite(value):
        raise ValueError("infinite readout")
    x = float(value)
    if value != x:
        raise ValueError("input precision exceeds binary64")
    return Fraction.from_float(x)


def _reduce(metric, values) -> Fraction | None:
    """Reduce one finite subset using a shared power-of-two denominator."""
    if np.ma.isMaskedArray(values):
        raise ValueError("masked cell vector")
    v = np.asarray(values)
    if v.ndim != 1 or v.dtype.kind not in "fiu":
        raise ValueError("need a numeric cell vector")
    if not len(v):
        return None
    divisor = 1 if metric == "spike_count" else len(v)
    if v.dtype.kind in "iu":
        return Fraction(sum(v.tolist()), divisor)
    if v.dtype.itemsize > 8 or not np.isfinite(v).all():
        raise ValueError("need finite, at most binary64, selected cell values")
    # The exact total need not fit in a float even if the mean does.
    total, scale = 0, 1
    for x in v.tolist():
        if not x:
            continue
        num, den = x.as_integer_ratio()
        if den > scale:
            total *= den // scale
            scale = den
        total += num * (scale // den)
    return Fraction(total, scale * divisor)


def reduce_cells(metric, values) -> float:
    return _rounded(_reduce(metric, values))


def _contrasts(states):
    dd, ud, du, uu = states
    delta = [_rounded(None if dd is None or z is None else z-dd) for z in (ud, du, uu)]
    interaction = gap = math.nan
    if None not in states:
        interaction = _rounded((uu - du) - (ud - dd))
        # Closure concerns the *published* rounded effects, including an
        # interaction too small to recover from four displayed state means.
        outputs = (*delta, interaction)
        a, b, t, i = map(Fraction.from_float, outputs)
        residual = t - a - b - i
        if 2 * abs(residual) > sum(Fraction(math.ulp(v)) for v in outputs):
            raise ArithmeticError("four-state closure exceeds the rounding bound")
        gap = _rounded(residual)
    return dict(readouts=dict(zip(STATES,map(_rounded,states))),
                delta_input=delta[0],delta_intrinsic=delta[1],delta_total=delta[2],
                interaction=interaction,closure_error=gap)


def effects(values):
    """Correctly round contrasts of four *supplied scalars* independently."""
    if not isinstance(values, Mapping) or set(values) != set(STATES):
        raise ValueError("need exactly four states")
    return _contrasts(tuple(_scalar(values[s]) for s in STATES))


def cell_effects(metric, selected):
    """Use the exact sum or mean of each selected vector, then form contrasts."""
    if set(selected) != set(STATES):
        raise ValueError("need exactly four groups of cell values")
    return _contrasts(tuple(_reduce(metric, selected[s]) for s in STATES))
