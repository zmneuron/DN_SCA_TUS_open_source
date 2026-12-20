import numpy as np
import pytest

from scripts.research.network_projection_windows import contact_window


def test_both_windows_and_repeated_targets():
    spikes = np.array([[6, 0], [7, 0], [10, 1], [11, 0], [14, 2], [17, 0], [20, 1]])
    r = contact_window(spikes, np.array([4, 2, 0]), 3, 10, 20)
    assert r["start_pending"].tolist() == [4, 2, 0]
    assert r["source_spikes"].tolist() == [2, 1, 1]
    assert r["projecting_spikes"].tolist() == [2, 1, 0]
    assert r["generated"].tolist() == [8, 2, 0]
    assert r["arrived"].tolist() == [8, 2, 0]
    assert r["at_start"].tolist() == r["at_stop"].tolist() == [4, 0, 0]
    assert r["pending"].tolist() == [4, 2, 0]
    assert r["prewindow_arrivals"].tolist() == [4, 2, 0]
    assert r["current_arrivals"].tolist() == [4, 0, 0]


def test_shorter_than_delay_and_empty():
    r = contact_window(np.array([[1, 0], [2, 0]]), np.array([3]), 10, 1, 2)
    assert r["start_pending"][0] == r["still_in_flight_from_before"][0] == 3
    assert r["generated"][0] == 3 and r["pending"][0] == 6 and not r["arrived"][0]
    empty = contact_window(np.empty((0, 2), dtype=int), np.array([2, 3]), 1, 0, 2)
    assert not any(v.any() for v in empty.values())


@pytest.mark.parametrize("lag,start,stop", [(0, 1, 2), (1., 1, 2), (3, 2, 2), (1, -1, 2), (1, 0, 1)])
def test_invalid_times(lag, start, stop):
    with pytest.raises(ValueError):
        contact_window(np.array([[2, 0]]), np.array([3]), lag, start, stop)


@pytest.mark.parametrize("bad", [[-1], [1.5], [True], [], [2**63]])
def test_invalid_degree(bad):
    with pytest.raises(ValueError):
        contact_window(np.array([[2, 0]]), np.array(bad), 2, 0, 2)


def test_any_boundary_is_a_partition_of_the_same_record():
    spikes = np.array([[t, t % 3] for t in range(1, 20)])
    d = np.array([2, 3, 4])
    for lag in (1, 4, 30):
        total = contact_window(spikes, d, lag, 0, 19)
        for k in range(1, 19):
            early = contact_window(spikes[:k], d, lag, 0, k)
            late = contact_window(spikes, d, lag, k, 19)
            assert np.array_equal(early["pending"], late["start_pending"])
            for name in ("source_spikes", "generated", "arrived"):
                assert np.array_equal(total[name], early[name]+late[name])
