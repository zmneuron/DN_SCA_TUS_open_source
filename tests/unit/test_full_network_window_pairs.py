"""Offline timing, rank, and complete-interval controls with hand-checkable truth."""
from itertools import combinations
import math

import pytest

from scripts.research import network_window_pairs as w


@pytest.mark.parametrize("bad", [[0], [-1], [3, 3], [4, 3], [100.], [True], [w.END+1]])
def test_invalid_time(bad):
    with pytest.raises(ValueError):
        w.decompose(bad, [], 500)
    with pytest.raises(ValueError):
        w.train_stats(bad)


@pytest.mark.parametrize("limit", [-100, .5, True])
def test_invalid_tolerance(limit):
    with pytest.raises(ValueError):
        w.decompose([], [], limit)


def test_complete_only_and_empty():
    assert w.train_stats([]) == (0, None, None)
    assert w.train_stats([12, w.END]) == (2, None, None)
    assert w.train_stats([10, 20, 40]) == pytest.approx((3, math.sqrt(2)/3, 2/3))
    assert w.decompose([], [], 0)["matched"] == 0
    assert w.decompose([], [w.CUT, w.END], 0)["suffix_delta"] == 1
    assert w.decompose([w.END], [], 100)["suffix_delta"] == -1


def test_cut_and_tolerance_inclusive():
    a, b = [w.CUT], [w.CUT+500]
    exact = w.decompose(a, b, 499)
    assert (exact["unmatched"], exact["right_late"], exact["rank_forward"]) == (2, 1, 1)
    loose = w.decompose(a, b, 500)
    assert (loose["unmatched"], loose["net_cross"], loose["suffix_delta"]) == (0, 1, 1)
    assert w.decompose(b, a, 500)["net_cross"] == -1
    assert w.decompose([120300], [120900], 500)["unmatched"] == 2


def test_all_optima_and_suffix_have_different_denominators():
    a, b = [w.CUT-50, w.CUT+50], [w.CUT+1]
    row = w.decompose(a, b, 100)
    assert (row["matched"], row["net_cross"], row["min_net_cross"], row["max_net_cross"]) == (1, 1, 0, 1)
    assert (row["matched_suffix"], row["matched_suffix_only"], row["multiple_right"]) == (0, 1, 1)
    assert row["multiple_net"] == 1


def test_optimum_range_by_exhausting_short_assignments():
    times = [w.CUT-100, w.CUT, w.CUT+25, w.CUT+100]
    trains = [a for k in range(5) for a in combinations(times, k)]
    for left in trains:
        for right in trains:
            for limit in (0, 100, 500):
                all_pairs = [(k, sum(int(y>w.CUT)-int(x>w.CUT) for x, y in zip(a, b)))
                             for k in range(min(len(left), len(right))+1)
                             for a in combinations(left, k) for b in combinations(right, k)
                             if all(abs(x-y) <= limit for x, y in zip(a, b))]
                best = max(all_pairs)[0]
                signs = [s for k, s in all_pairs if k == best]
                row = w.decompose(left, right, limit)
                assert (row["matched"], row["min_net_cross"], row["max_net_cross"]) == (
                    best, min(signs), max(signs))


def test_interval_weight_is_not_cell_weight():
    left = [(3, 1., 1.), (5, 0., 0.)]
    right = [(5, 1., 1.), (3, 0., 0.)]
    assert w.delta_on(left, right, [0, 1], 1) == pytest.approx((0, 6, 6, 1/3))
    assert w.delta_on(left, right, [0, 1], 2) == pytest.approx((0, 4, 4, .5))
    assert w.delta_on(left, right, [], 1) == (None, 0, 0, None)
    with pytest.raises(ValueError):
        w.delta_on(left, [(2, None, None)], [0], 1)
    assert w.separate(1., 1.5, -.5, -.25) == dict(
        roster_full=.5, window_change=-2., roster_late=.25, all_change=-1.25)
    assert all(v is None for v in w.separate(.1, None, None, None).values())
