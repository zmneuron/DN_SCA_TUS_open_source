"""Verify signed effects on the declared inputs, even below one mean's precision."""
from fractions import Fraction
from itertools import product
import math
import sys

import numpy as np
import pytest

from dn_sca_tus.full_network.endpoints import STATES, cell_endpoints, decompose_cells, effects
from dn_sca_tus.full_network.contrast_math import precision_contract
from dn_sca_tus.full_network.interval_support import interval_support
from dn_sca_tus.full_network.refinement import CONTRASTS, matched_refinement

U = math.ulp(1.)
TINY = math.ulp(0.)
BIG = sys.float_info.max
GROUPS = {"total": np.arange(2)}
SIGNS = ((-1,1,0,0), (-1,0,1,0), (-1,0,0,1), (1,-1,-1,1))


def oracle(terms):
    out = {}
    for k, coeff in zip(CONTRASTS, SIGNS):
        used = [(a, z) for a, z in zip(terms, coeff) if z]
        out[k] = None if any(a is None for a, _ in used) else float(sum(z*a for a, z in used))
    return out


def check(out, terms):
    expected = oracle(terms)
    for k, v in expected.items():
        if v is None:
            assert math.isnan(out[k])
        else:
            assert type(out[k]) is float and out[k] == v, k
    if None in expected.values():
        assert math.isnan(out["closure_error"])
    else:
        x, y, t, i = [Fraction(x) for x in expected.values()]
        assert out["closure_error"] == float(t - x - y - i)
        assert abs(t - x - y - i) <= sum(Fraction(math.ulp(v)) for v in expected.values()) / 2


@pytest.mark.parametrize("mask", product((False, True), repeat=4))
def test_all_missingness_patterns(mask):
    vals = tuple(None if lost else Fraction(v) for lost,v in zip(mask,(.4,.4,1.,1.)))
    out = effects(dict(zip(STATES, (math.nan if q is None else float(q) for q in vals))))
    check(out, vals)


@pytest.mark.parametrize("terms", [
    (.4, .4, 1., 1.), (.4, 1., .4, 1.),
    (1., 1., 1., 1.+U), (1., 1., 1., 1.-U/2),
    (0., 0., 0., TINY), (TINY, 0., TINY, 0.),
    (0., BIG, BIG, BIG), (0., -BIG, -BIG, -BIG),
    (1e15, .5, 1.2, 1.1), (1e15, 1.2, .5, 1.1),
    (-1e15, 1.2, -1e15, 1.1),
    tuple(np.asarray([.4,.4,1.,1.], dtype=np.float32)),
    tuple(np.asarray([2,0,1,3], dtype=np.uint32)),
    tuple(np.asarray([127,-2,0,1], dtype=np.int8)),
])
def test_scalar_sign_and_rounded_closure(terms):
    out = effects(dict(zip(STATES, terms)))
    check(out, tuple(Fraction(float(x)) for x in terms))
    assert all(type(x) is float for x in out["readouts"].values())


@pytest.mark.parametrize("v", [True, np.bool_(False), np.ma.masked, np.ma.array([1.]),
                               np.array(1.), -math.inf, math.inf, "1", None, 2**53+1])
def test_non_scalar_nonfinite_and_lossy_rejected(v):
    with pytest.raises((ValueError, FloatingPointError)):
        effects(dict(DD=1., UD=1., DU=v, UU=1.))


@pytest.mark.parametrize("v", [dict(DD=0,UD=0,UU=0),dict(DD=0,UD=0,DU=0,UU=0,HU=0)])
def test_exactly_four_states(v):
    with pytest.raises(ValueError):
        effects(v)


@pytest.mark.parametrize("terms", [(-BIG,BIG,0.,0.), (0.,-BIG,-BIG,0.)])
def test_unrepresentable_contrast_never_becomes_missing(terms):
    with pytest.raises(FloatingPointError):
        effects(dict(zip(STATES, terms)))


def doublet(terms):
    return {s:dict(spike_count=np.array([31,31]),isi_cv=np.array([1., v]),cv2=np.array([1.,v]))
            for s,v in zip(STATES,terms)}


@pytest.mark.parametrize("terms", [
    (1.,1.+U,1.+U,1.+2*U), (1.,1.,1.,1.+U), (1.+U,1.+U,1.+U,1.),
    (1.,1.-U/2,1.,1.), (1.,1.,1.-U/2,1.),
])
def test_effects_use_cell_values_before_population_rounding(terms):
    states = doublet(terms)
    expected = tuple((Fraction(v)+1)/2 for v in terms)
    for metric in ("isi_cv","cv2"):
        group = decompose_cells(states,GROUPS)["total"][metric]
        for scope in ("all","common"):
            check(group[scope],expected)
            assert list(group[scope]["readouts"].values()) == list(map(float,expected))
    grid = {("euler",dt):states for dt in (.1,.05,.025)}
    rows, screens = matched_refinement(grid,GROUPS)
    for row in rows:
        if row["metric"] == "cv2":
            assert {k:row[k] for k in CONTRASTS} == oracle(expected)
    support = interval_support(grid,GROUPS)
    assert support["contrast_basis"] == "exact_reduction_of_represented_cells"
    assert support["event_time_basis"] == "integer_neural_ticks"
    assert support["event_level_direction_certified"] == {"isi_cv": False, "cv2": False}
    assert "identical integer gap sequences require zero" in support["direction_rule"]
    for lvl in support["populations"]["total"]["levels"].values():
        for row in lvl["settings"]:
            assert {k:row["cv2"][k] for k in CONTRASTS} == oracle(expected)
    for row in screens:
        if row["metric"] == "isi_cv" and row["contrast"] == "interaction":
            assert row["direction"] == ("all_zero" if oracle(expected)["interaction"]==0 else "same_sign_only")


def test_true_nonzero_lost_by_division_fails_closed():
    x = {s:{"probe":np.array([TINY if s=="UU" else 0.,0.])} for s in STATES}
    with pytest.raises(FloatingPointError):
        decompose_cells(x,GROUPS)


def test_unknown_metric_does_not_inherit_event_clock_claim():
    contract = precision_contract("port_charge")
    assert contract["event_time_basis"] == "not_declared_for_metric"
    assert contract["cell_value_precision"] == "binary64_external_input"
    assert not contract["event_level_direction_certified"]


def test_integer_counts_are_sums_and_any_other_measure_is_a_mean():
    v = {s:dict(spike_count=np.array([3,7]), current=np.array([BIG,BIG])) for s in STATES}
    out = decompose_cells(v,GROUPS)["total"]
    assert out["spike_count"]["all"]["readouts"]["UD"] == 10
    assert out["current"]["all"]["readouts"]["UD"] == BIG
    assert out["current"]["common"]["interaction"] == 0


def test_roster_permutation_does_not_change_signed_sums():
    vector = np.array([float(2**55), 1., -float(2**55), 1., 1.])
    rows = {s: {"charge": np.roll(vector, j)} for j,s in enumerate(STATES)}
    for scope in decompose_cells(rows,{"total":np.arange(5)})["total"]["charge"].values():
        assert set(scope["readouts"].values()) == {.6}
        check(scope, [Fraction(3,5)]*4)


def copied(axis, high):
    states = {}
    for s in STATES:
        pairs = ((10,15),(5,5)) if s[axis]=="D" else ((5,15),(5,30))
        events = []
        for i,(pair,k) in enumerate(zip(pairs, (high,3))):
            events.extend((10+int(t),i) for t in np.cumsum([0]+list(pair)*((k-1)//2)))
        t,g = map(np.array, zip(*sorted(events)))
        states[s] = cell_endpoints(dict(receipt=dict(dt_ms=.1), n_cells=2,
                                       duration_ms=400., spike_ids=g, spike_times=t))
    return states


@pytest.mark.parametrize("axis", [0,1])
@pytest.mark.parametrize("high", [11,31])
def test_copied_event_axis_never_generates_an_interaction_or_reversal(axis,high):
    states = copied(axis, high)
    grid = {("euler",dt):states for dt in (.1,.05,.025)}
    levels = interval_support(grid,GROUPS)["populations"]["total"]
    for metric in ("isi_cv","cv2"):
        screens = levels["screens"][metric]["interaction"]
        assert not screens["threshold_reversal_in_any_setting"]
        assert not screens["setting_reversal_at_any_threshold"]
        assert screens["includes_exact_zero"] and screens["has_missing"] == (high<31)
        for k in (3,11,31):
            for row in levels["levels"][str(k)]["settings"]:
                assert row[metric]["interaction"] == (None if k>high else 0.)
        for group in decompose_cells(states,GROUPS)["total"][metric].values():
            assert group["interaction"] == 0
    rows, screens = matched_refinement(grid,GROUPS)
    assert all(row["interaction"] == 0. for row in rows)
    assert all(r["direction"]=="all_zero" for r in screens if r["contrast"]=="interaction")
