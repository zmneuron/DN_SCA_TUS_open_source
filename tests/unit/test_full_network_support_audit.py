"""Hand-calculated checks for the independent archive reader."""
import math

import numpy as np
import pytest

from scripts.research import network_spike_support as review


def test_boundaries_complete_intervals_and_sample_statistics():
    # In (2, 10], GID 0 has gaps 2 and 4, GID 1 has just one complete gap.
    events = np.array([[2, 0], [2, 1], [4, 0], [4, 1], [5, 2], [6, 0], [9, 1], [10, 0], [11, 1]])
    review.validate_events(events, 4, 11, review.gid_digest(events))
    d = review.score_window(events, 4, 2, 10, .5)
    assert d["third_tick"].tolist() == [10, 0, 0, 0]
    assert d["spike_count"].tolist() == [3, 2, 1, 0]
    assert d["firing_rate_hz"].tolist() == [750, 500, 250, 0]
    assert d["isi_cv"][0] == pytest.approx(math.sqrt(2)/3)
    assert d["cv2"][0] == pytest.approx(2/3)
    assert np.isnan(d["isi_cv"][1:]).all() and np.isnan(d["cv2"][1:]).all()
    r = review.support_row(d["spike_count"], d["third_tick"], .5, np.arange(4))
    assert r["n_zero"] == r["n_one"] == r["n_two"] == r["n_cv_cv2"] == 1
    assert r["third_median_ms"] == 5 and r["n_intervals"] == 3


def test_equal_counts_can_hide_a_disjoint_roster():
    masks = np.array([[1, 0], [1, 0], [0, 1], [0, 1]], bool)
    r = review.overlap(masks, np.arange(2))
    assert r["n_common"] == 0 and r["smallest_single"] == r["loss_vs_smallest"] == 1
    assert r["mask_1100"] == r["mask_0011"] == 1
    assert review.contrasts((None,) * 4) == (None,) * 4
    with pytest.raises(ValueError):
        review.compare_optional(None, 0.)


@pytest.mark.parametrize("rows", [[[1, 0], [1, 0]], [[2, 1], [1, 0]], [[1, 2]], [[0, 0]], [[1, -1]], [[6, 1]]])
def test_bad_event_rejected(rows):
    with pytest.raises(ValueError):
        review.validate_events(np.array(rows), 2, 5)


def test_digest_and_zero_dispersion():
    x = np.array([[1, 1], [2, 1], [3, 1]])
    with pytest.raises(ValueError):
        review.validate_events(x, 2, 5, "1" * 64)
    d = review.score_window(x, 2, 0, 5, .1)
    assert d["isi_cv"][1] == d["cv2"][1] == 0
    assert np.isnan(d["isi_cv"][0])
