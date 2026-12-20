"""Independent archive checks and counterexamples for discrete synthetic EX inputs."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network.tus import AcousticExposure, ExposureSchedule
from scripts.research import verify_route_archive as peer


@pytest.fixture(scope="module")
def direct():
    seed = 20261219
    groups = peer.layout()
    with np.load(peer.ARCHIVE / f"s{seed}.npz", allow_pickle=False) as z:
        raster = z["direct"]
    history = peer.load(peer.HISTORY / f"s{seed}_dt0.1.json")["D_sham"]
    expected = peer.expected_receipt(seed, "direct", raster, history["graph"], groups,
                                     peer.terminal_degrees())
    actual = peer.load(peer.ARCHIVE / f"s{seed}.json")["direct"]
    assert peer.check_receipt(actual, expected, "direct") <= 1e-10
    return actual, expected


@pytest.mark.parametrize("path,value", [
    ("seed", 7), ("condition", "H_TUS"), ("tus_route", "off_focus"),
    ("biological_validation", True), ("animal_count", False), ("dt_ms", .05),
    ("duration_ms", 2500.), ("tus_active_fraction", 1/12),
    ("graph.structure_seed", 1), ("waveform_drive", {}), ("external_input_sha256", ""),
    ("population_spike_counts.Lat_E_L", 0), ("terminal_dose.delivered_alpha_area_nS_ms", 0.),
    ("terminal_dose.delivered_peak_sum_nS", 0.), ("exposure_delivery.first_arrival_tick", 2),
    ("exposure_delivery.pressure_calibrated", True), ("exposure_delivery.carrier_resolved", True),
    ("exposure_delivery.exposure.duty_cycle", .1),
    ("exposure_delivery.exposure.carrier_frequency_khz", 1.),
    ("exposure_delivery.exposure.stop_ms", 2499.),
    ("exposure_delivery.integrated_peak_sum_nS_per_cell", 0.),
    ("exposure_delivery.scheduled_gids_sha256", "other"),
    ("exposure_delivery.active_time_fraction", float("nan")),
])
def test_reject_each_changed_claim_independent_of_file_hash(direct, path, value):
    original, expected = direct
    changed = deepcopy(original)
    obj = changed
    names = path.split(".")
    for name in names[:-1]:
        obj = obj[name]
    obj[names[-1]] = value
    with pytest.raises(ValueError):
        peer.check_receipt(changed, expected, "direct")


@pytest.mark.parametrize("field,actual,bad", [
    ("stop", 2500, "2999"), ("route", "sham", "off_focus"), ("target", None, "IO_L"),
    ("same_drive", 0, "1"), ("same_terminal", 0, "1"), ("n_cv_left", 10, "10.0000000001"),
    ("n_cv2", 0, "1"), ("cv2", .1, "99"), ("isi_cv", None, "0"),
    ("firing_rate_hz", .123, "NaN"), ("long_pause_fraction", .2, "inf"),
])
def test_changed_or_absent_csv_fields_fail(field, actual, bad):
    with pytest.raises(ValueError, match=field):
        peer.compare_row({field: bad}, {field: actual}, "example")


@pytest.mark.parametrize("value", ["id\n", "id\n1\n1\n", "id,id\n1,1\n"])
def test_missing_rows_and_duplicate_rows_or_headers(tmp_path, value):
    p = tmp_path / "table.csv"
    p.write_text(value)
    with pytest.raises(ValueError):
        peer.compare_csv(p, {("1",): {"id": 1}}, ("id",))


def test_duplicate_json_claims_and_boolean_aliases():
    with pytest.raises(ValueError, match="duplicate JSON"):
        json.loads('{"animal_count":0,"animal_count":1}', object_pairs_hook=peer.unique)
    with pytest.raises(ValueError, match="type"):
        peer.exact(1, True, "checks.passed")


def test_reindexed_failed_check_remains_a_failure(tmp_path):
    for path in peer.ARCHIVE.iterdir():
        if path.name not in {"checks.json", "sha256.json"}:
            (tmp_path / path.name).symlink_to(path)
    index = peer.load(peer.ARCHIVE / "sha256.json")
    checks = peer.load(peer.ARCHIVE / "checks.json")
    checks.update(passed=False, failures=["synthetic regression"])
    raw = json.dumps(checks).encode()
    (tmp_path / "checks.json").write_bytes(raw)
    index["checks.json"] = dict(sha256=sha256(raw).hexdigest(), bytes=len(raw))
    (tmp_path / "sha256.json").write_text(json.dumps(index))
    with pytest.raises(ValueError, match="checks.passed"):
        peer.check_archive(tmp_path)


def test_strict_spike_clock_and_terminal_delay():
    empty = np.empty((0, 2), dtype="<i4")
    with pytest.raises(ValueError, match="duplicate"):
        peer.validate_raster(np.array([[20002, 1], [20002, 1]], dtype="<i4"), empty)
    with pytest.raises(ValueError, match="history"):
        peer.validate_raster(np.array([[20001, 1]], dtype="<i4"), empty)
    with pytest.raises(ValueError, match="dtype"):
        peer.validate_raster(np.array([[20002.5, 1.]]), empty)
    pair = np.array([[29969, 0], [29970, 0]], dtype="<i4")
    terminal = peer.terminal(pair, slice(0, 1), np.array([1]))
    assert terminal["delivered_peak_sum_nS"] == 1.
    assert terminal["delivered_alpha_area_nS_ms"] == pytest.approx(.01 * math.exp(.9))


def test_cv_uses_sample_sd_and_complete_intervals_only():
    # The first tick belongs to the earlier window, the last is included.
    events = np.array([[20000, 0], [20001, 0], [21001, 0], [25000, 0], [25001, 0]], dtype="<i4")
    summaries, cv = peer.summarize(events, 2000, 2500, {"total": slice(0, 2)})
    gaps = np.array([1000, 3999])
    assert cv[0] == pytest.approx(np.std(gaps, ddof=1) / gaps.mean())
    assert math.isnan(cv[1])
    row = summaries["total"]
    assert (row["spike_count"], row["n_silent"], row["n_isi_cv"]) == (3, 1, 1)
    assert row["long_pause_fraction"] == .5
    assert row["long_pause_time_fraction"] == pytest.approx(3999 / 4999)


def test_matching_counts_do_not_imply_matching_cv_members():
    a, b = np.array([.8, .1, np.nan]), np.array([np.nan, .2, .1])
    value = peer.common_cv(a, b, 50, np.nanmean(b) - np.nanmean(a))
    assert value["n_common"] == value["n_only_left"] == value["n_only_right"] == 1
    assert value["delta_cv_common"] == pytest.approx(.1)
    assert value["sign_flip"] == 1
    assert value["common_gid_sha256"] == sha256(np.array([51], dtype="<i4").tobytes()).hexdigest()


def simulate_schedule(dt, onset, stop, duty=.04):
    # A one-address capture distinguishes the actual injection calls from
    # the scheduler's own digest. No neuron or calibrated transfer is used.
    route = SimpleNamespace(route="direct_lcn", target_populations=("Lat_E_L",))
    exp = AcousticExposure("direct_lcn", 500., 480., 1000., duty, "Lat_E_L", onset, stop)
    steps = round(.5 / dt)
    schedule = ExposureSchedule(route, exp, 1e-5, dt, steps, 4)
    queued = []
    backend = SimpleNamespace(population_gids=lambda _: np.array([17]))
    backend.inject = lambda pop, i, ahead, port, w: queued.append((backend._tick + ahead, port, w))
    for block in range(4):
        backend._tick = block * steps
        schedule.deliver(backend, block)
    return queued, schedule.receipt()


def test_distinct_substep_pulses_can_alias_at_coarser_resolution():
    left, a = simulate_schedule(.1, .01, 1.1)
    right, b = simulate_schedule(.1, .05, 1.1)
    assert left == right
    assert [(t, port) for t, port, _ in left] == [(1, 0), (11, 0)]
    assert a["scheduled_spatial_tick_peak_sha256"] == b["scheduled_spatial_tick_peak_sha256"]
    assert simulate_schedule(.025, .01, 1.1)[0] != simulate_schedule(.025, .05, 1.1)[0]


def test_positive_command_can_be_wholly_pending_at_the_final_tick():
    queued, value = simulate_schedule(.1, 1.91, 2.)
    assert len(queued) == 1 and queued[0][0] == 20
    assert value["scheduled_peak_sum_nS_per_cell"] == value["pending_peak_nS_per_cell"] > 0
    assert value["integrated_peak_sum_nS_per_cell"] == 0


def test_archive_is_recounted_and_reindexed_semantics_preserved():
    result, rows = peer.verify(peer.ARCHIVE)
    assert (result["n_receipts"], result["populations"]["rows"], result["pairs"]["rows"]) == (50, 2300, 10350)
    assert result["terminal_max_error"] <= 1e-10
    assert all(len(s["raster_classes"]) == 5 for s in result["seeds"])
    assert len(rows) == 1380
    example = next(r for r in rows if (r["seed"], r["start"], r["population"], r["left"], r["right"])
                   == (20261223, 2500, "Lat_E_L", "sham", "direct"))
    assert (example["n_cv_left"], example["n_cv_right"], example["n_common"]) == (212, 210, 209)
    assert example["delta_cv"] < 0 < example["delta_cv_common"]
    assert not result["biological_validation"] and not result["pressure_calibrated"]
    assert result["historical_tus_active_fraction_unit"] == "equivalent_exchange_blocks"


def test_equal_per_cell_peaks_do_not_match_population_alpha_areas():
    budgets = peer.isolated_ex_budget(peer.layout())
    assert [budgets[c]["population_peak_sum_nS"] for c in ("direct", "sensory", "off_focus")] == [
        562.5, 250., 900.]
    for row in budgets.values():
        # Independently integrate the EX recurrence to check the closed-form sum.
        u = .1 / row["tau_ex_ms"]
        d = math.exp(-u)
        rise = state = area = post = 0.
        for tick in range(20000, 30000):
            if 20001 <= tick <= 24995 and (tick-20001) % 10 < 5:
                rise += math.e * .001
            state = d * state + d * u * rise
            rise *= d
            area += .1 * state
            if tick >= 25000:
                post += .1 * state
        assert post > 0
        assert abs(area - row["isolated_area_nS_ms_per_cell"]) <= 1e-10
        assert abs(post - row["isolated_post_gate_area_nS_ms_per_cell"]) <= 1e-10
