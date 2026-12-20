"""Off-line scorer sanity checks on constructed event boundaries."""
import math

import numpy as np
import pytest

from scripts.research import network_rescore as audit


def test_exact_alpha_tail_at_window_boundaries():
    # Two 1 nS contacts. Arrivals at 4, 5, 6 and 8. Last belongs to the following interval.
    spikes = np.array([[1, 0], [2, 0], [3, 0], [5, 0]])
    links = np.array([[0, 1], [0, 2]])
    raw = np.zeros((2, 2576, 4, 2))
    raw[0, 1:3, 3] = 2
    before, window, residue = audit.projection(spikes, links, 1., 5., 8., raw)
    alpha = lambda k: k * math.exp(1-k)
    assert before["native_arrived_peak_sum_nS"] == 6
    assert window["native_arrived_peak_sum_nS"] == 4
    assert residue == pytest.approx(2 * sum(alpha(k) for k in (2, 3, 4)))
    assert window["delivered_alpha_area_nS_ms"] == pytest.approx(
        residue + 2 * sum(alpha(k) for k in (1, 2, 3, 1, 2)))
    assert before["delivered_alpha_area_nS_ms"] == pytest.approx(window["delivered_alpha_area_nS_ms"]+2)
    raw[0, 1, 3, 0] = 1
    with pytest.raises(ValueError, match="per-target"):
        audit.projection(spikes, links, 1., 5., 8., raw)


def test_long_gap_strict_threshold_and_missingness():
    spikes = np.array([[1, 0], [100, 1], [101, 0], [180, 1], [202, 0]])
    v = audit.complete_scores(spikes, 1, 0., 202., n=3)
    assert v["long_pause_fraction"][:2].tolist() == [.5, 0.]
    assert v["long_pause_time_fraction"][0] == pytest.approx(101/201)
    assert np.isnan(v["long_pause_fraction"][2])
    assert np.isnan(v["isi_cv"][1])
    assert v["active_fraction"].tolist() == [1., 1., 0.]
    assert np.isnan(audit.complete_scores(spikes, 1, 80, 180, n=3)["long_pause_fraction"]).all()


def test_state_specific_unavailability_is_not_imputed():
    assert audit.contrast_values([1., None, 3., 7.]) == [None, 2., 6., None]
    assert audit.contrast_values([0., 1., 2., 5.]) == [1., 2., 5., 2.]


def test_reading_the_frozen_edges_does_not_change_identity():
    _, groups, links, edges, pathways = audit.read_graph()
    assert (len(pathways), len(edges), len(links), len(groups["total"])) == (50, 70876, 768, 2576)
    assert len(set(links[:, 0])) == 64


def test_fixed_grid_averages_are_by_global_identity():
    from scripts.research import check_network_late as late
    grid = {k: {s: {"isi_cv": np.array([.5, .25, .5, float(i)])}
                for i, s in enumerate(late.STATES)} for k in late.GRID}
    rows, screens = [], []
    late.fixed(grid, np.array([1, 3]), {"metric":"isi_cv"}, rows, screens, np.arange(10,14))
    assert len(rows) == 6 and len(screens) == 4
    assert all(d["gid_sha256"] == audit.gid_digest([11,13]) for d in rows)
    assert rows[0]["DD"] == .125 and rows[0]["UU"] == 1.625
    assert rows[0]["interaction"] == 0
    assert [d["screen"] for d in screens] == ["same_sign_only"]*3+["all_zero"]


def test_equal_windows_do_not_borrow_cells_from_another_grid():
    from scripts.research import check_network_late as late
    windows = {w: {k: {s: {"spike_count": np.array([3, 20, 40]),
                            "firing_rate_hz": np.array([1., 2., 3.]),
                            "isi_cv": np.array([0., .5, .25]), "cv2": np.array([0., .5, .25])}
                       for s in late.STATES} for k in late.GRID} for w in late.WINDOWS}
    windows[late.SHORT[0]][late.GRID[-1]]["DD"]["spike_count"][:] = 0
    rows, _ = late.compare_windows(windows, np.arange(20,23))
    for r in rows:
        if r["metric"] == "firing_rate_hz":
            assert r["n_common"] == 3
        elif r["roster"] == "early_and_late_equal" or (r["start_ms"],r["stop_ms"]) == late.SHORT[0]:
            assert r["n_common"] == 0 and r["interaction"] is None
        else:
            assert r["n_common"] == {3:3, 11:2, 31:1}[r["min_spikes"]]
