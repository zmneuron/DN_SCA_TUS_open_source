"""Offline neural endpoint audit. Execute via reproduce.sh against an exported snapshot."""
from collections import Counter
import copy
import csv
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
from unittest.mock import patch

import numpy as np

from search import witness
from dn_sca_tus.full_network import endpoints as ep
from dn_sca_tus.full_network import mechanism as mech
from dn_sca_tus.full_network import exchange_origin, build_default_manifest, interval_support
from dn_sca_tus.full_network import runner
from dn_sca_tus.full_network.backend import neural

HERE = Path.cwd()
OUT = Path(sys.argv[1]).resolve()
assert Path(ep.__file__).resolve() == HERE / "src/dn_sca_tus/full_network/endpoints.py"
assert Path(mech.__file__).resolve() == HERE / "src/dn_sca_tus/full_network/mechanism.py"
assert not (HERE / "src/dn_sca_tus/full_network/backend/neural_kernel.c").exists()
MANIFEST = build_default_manifest()
STATES = ("DD", "UD", "DU", "UU")
METRICS = ("spike_count", "firing_rate_hz", "active_fraction", "isi_cv", "cv2",
           "long_pause_fraction", "long_pause_time_fraction")
assert ep.SPIKE_METRICS == METRICS
LAT = "Lat_E_L"
POPS = {}
start = 0
for p in MANIFEST.populations:
    POPS[p.name] = np.arange(start, start + p.count, dtype=np.int32)
    start += p.count
N = start
assert (N, len(POPS), int(POPS[LAT][0]), int(POPS[LAT][-1])) == (2576, 22, 1582, 1806)
REPORT = dict(commit="fcce7b60126afacc222ab4ada2996cc37936469f",
              python=platform.python_version(), numpy=np.__version__, network_runs=0,
              real_samples=0, biological_validation=False, cases=[])
CASES = REPORT["cases"]


def clean(x):
    if isinstance(x, np.ndarray):
        return clean(x.tolist())
    if isinstance(x, np.generic):
        return clean(x.item())
    if isinstance(x, float):
        if math.isinf(x):
            raise ArithmeticError("an infinite result cannot become a missing observation")
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def log(case, category, outcome, expected, observed):
    assert not any(q["case"] == case for q in CASES)
    CASES.append(clean(dict(case=case, category=category, outcome=outcome,
                            expected=expected, observed=observed)))


def reject(case, category, fn, extract=lambda x: x, *, strict=False):
    try:
        result = fn()
    except (ValueError, ArithmeticError, RuntimeError, TypeError, IndexError) as exc:
        log(case, category, "blocked", "reject", dict(error=type(exc).__name__, reason=str(exc)))
        return
    log(case, category, "accepted_invalid", "reject", extract(result))
    if strict:
        raise AssertionError(case + " silently admitted")


def digest(x):
    return hashlib.sha256(x).hexdigest()


def gid_hash(g):
    return digest(np.asarray(g, dtype="<i4").tobytes())


def clock(t, dt):
    return float(int(t) * Fraction(str(dt)))


def mkraw(pairs, n=3, end=2000, dt=.1):
    events = np.asarray(sorted(pairs), dtype="<i4").reshape(-1, 2)
    return dict(n_cells=n, duration_ms=clock(end, dt), receipt=dict(dt_ms=dt),
                spike_times=events[:, 0].astype(float) * dt, spike_ids=events[:, 1].copy(),
                population_gids={"A": np.arange(n, dtype=int)})


def independent(pairs, n, a, b, dt, *, geometric=False):
    """No production code, no vector reductions or tick rounding."""
    h = Fraction(str(dt))
    by_id = [[] for _ in range(n)]
    for t, gid in pairs:
        if a < t <= b:
            by_id[int(gid)].append(int(t))
    out = {m: [] for m in METRICS}
    for t in by_id:
        t.sort()
        gaps = [right - left for left, right in zip(t, t[1:])]
        assert all(gap > 0 for gap in gaps)
        count, k = len(t), len(gaps)
        out["spike_count"].append(count)
        out["firing_rate_hz"].append(float(1000 * count / ((b - a) * h)))
        out["active_fraction"].append(float(count > 0))
        cv = cv2 = pause = time = float("nan")
        if k >= 2:
            total = sum(gaps)
            numerator = k * sum(g ** 2 for g in gaps) - total ** 2
            cv = math.sqrt(float(Fraction(k * numerator, (k - 1) * total ** 2)))
            cv2 = math.fsum(float(Fraction(2 * abs(i - j), i + j))
                            for i, j in zip(gaps, gaps[1:])) / (k - 1)
        if k and (b - a - int(geometric)) * h > 100:
            long = [g for g in gaps if g * h > 100]
            pause = len(long) / k
            time = sum(long) / sum(gaps)
        for m, value in zip(METRICS[3:], [cv, cv2, pause, time]):
            out[m].append(value)
    return {m: np.asarray(v) for m, v in out.items()}


def independent_group(values, ids):
    row = dict(n_cells=len(ids))
    for key, array in values.items():
        observed = [float(array[i]) for i in ids if math.isfinite(array[i])]
        row["n_" + key] = len(observed)
        row[key] = (math.fsum(observed) if key == "spike_count" else
                    math.fsum(observed) / len(observed) if observed else math.nan)
    row["n_active"] = sum(1 for i in ids if values["spike_count"][i] > 0)
    row["n_silent"] = len(ids) - row["n_active"]
    return row


def check(actual, expected):
    err = 0.
    for k, y in expected.items():
        x = np.asarray(actual[k], dtype=float)
        y = np.asarray(y, dtype=float)
        assert x.shape == y.shape and not np.isinf(x).any()
        assert np.array_equal(np.isnan(x), np.isnan(y)), (k, x, y)
        z = np.isfinite(y)
        if z.any():
            one = float(np.max(np.abs(x[z] - y[z]) / np.maximum(1., np.abs(y[z]))))
            assert one <= (0 if k.startswith("n_") or k == "spike_count" else 2e-13), (k, one)
            err = max(err, one)
    return err


def test_calculation():
    # Cells interleaved at shared times. GID 3 has only one in-window spike, GID 4 is silent.
    pairs = sorted([(tick, g) for g, series in enumerate([
        [1, 100, 101, 1101, 2102, 2500, 2501], [100, 101, 1101, 2101, 2500],
        [101, 2500], [100, 2500, 2600], [22, 100, 2600], [130, 231, 325, 450, 451, 456]
    ]) for tick in series])
    groups = {"first": np.array([0, 2, 4]), "second": np.array([1, 3, 5])}
    for dt in [.1, .05, .025, .06]:
        raw = mkraw(pairs, n=6, dt=dt, end=2600)
        raw["population_gids"] = groups
        records = ep.roster(raw)
        nchecks = 0
        max_error = 0.
        for a, b in [(0, 2600), (100, 2500), (101, 2500), (101, 2499),
                     (101, 1101), (100, 1101), (2500, 2501), (2501, 2600)]:
            expected = independent(pairs, 6, a, b, dt)
            got = ep.cell_endpoints(raw, clock(a, dt), clock(b, dt))
            max_error = max(max_error, check(got, expected))
            summary = ep.summarize_cells(got, records)
            for name, ids in records.items():
                max_error = max(max_error, check(summary[name], independent_group(expected, ids)))
            nchecks += 1
        log("integer_reference_" + str(dt), "valid", "match", "per-cell and all roster reductions",
            dict(windows=nchecks, cells=6, groups_including_total=3, metrics=7, max_scaled_error=max_error))
    for dt in [.1, .05, .025, .06]:
        limit = int(Fraction(100) // Fraction(str(dt)))
        for offset in [0, 20000]:
            for extra in (0, 1, 2):
                w = limit + extra
                p = [(offset + 1, 0), (offset + w, 0)]
                if offset:
                    p.append((offset, 0))
                raw = mkraw(p, n=1, dt=dt, end=offset + w)
                actual = ep.cell_endpoints(raw, clock(offset, dt))
                check(actual, independent(p, 1, offset, offset + w, dt))
                geometry = independent(p, 1, offset, offset + w, dt, geometric=True)
                obs = {m: float(actual[m][0]) for m in METRICS[-2:]}
                goal = {m: float(geometry[m][0]) for m in METRICS[-2:]}
                same = clean(obs) == clean(goal)
                assert same == (extra != 1)
                log(f"pause_{dt}_{offset}_{extra}", "definition",
                    "match" if same else "support_disagreement", goal,
                    dict(width_ticks=w, max_gap_ms=clock(w-1, dt), **obs))
    # These settings are checked using only static runner clocks, never run_raw.
    clocks = {}
    for block in (.1, .5):
        try:
            clocks[str(block)] = runner._declared_ticks(100.1, block)
        except ValueError:
            clocks[str(block)] = None
    assert clocks == {"0.1": 1001, "0.5": None}
    log("pause_clock_admission", "valid", "match", "100.1 ms with 0.1-ms blocks only", clocks)
    ordinary = mkraw([(4, 0), (4, 1), (24, 0), (24, 1), (44, 0), (44, 1)])
    alternate = copy.deepcopy(ordinary)
    alternate["spike_ids"] = alternate["spike_ids"][::-1].copy()
    check(ep.cell_endpoints(ordinary), ep.cell_endpoints(alternate))
    log("tie_permutation_different_gids", "valid", "match", "same numerical scores",
        "same scores, canonical event order checked separately by native code")
    silent = mkraw([])
    summary = mech._summarize_state(silent)["A"]
    assert summary["n_silent"] == 3 and summary["n_isi_cv"] == 0 and summary["n_spike_count"] == 3
    log("typed_empty_raster", "valid", "match", "3 silent, no interval support", summary)


def test_ingestion():
    base = mkraw([(100, 0), (200, 1), (400, 0)])
    summarize = lambda x: {m: x[m] for m in ("spike_count", "isi_cv", "cv2")}
    event_tests = {
        "masked_time": dict(spike_times=np.ma.array([10., 20., 40.], mask=[0, 1, 0])),
        "masked_id": dict(spike_ids=np.ma.array([0, 1, 0], mask=[0, 1, 0])),
        "mixed_bool_id": dict(spike_ids=[0, True, 0]),
        "mixed_bool_time": dict(spike_times=[True, 20., 40.]),
        "mixed_numpy_bool": dict(spike_ids=[0, np.bool_(True), 0]),
        "empty_native_count": dict(n_cells=0, spike_ids=np.array([], dtype=np.int32), spike_times=[]),
        "late_truncation_claim": dict(spike_count=4, receipt=dict(dt_ms=.1, n_spikes=4)),
        "outside_duplicate": dict(spike_times=[10., 10., 40.], spike_ids=[0, 0, 0]),
        "outside_unsorted": dict(spike_times=[10., 9., 40.]),
        "float_ids": dict(spike_ids=[0., 1., 0.]),
        "unsigned_wrap": dict(spike_ids=np.array([0, 1, 2**32-1], dtype=np.uint32)),
        "nonfinite_outside": dict(spike_times=[np.inf, 20., 40.]),
        "all_boolean": dict(spike_ids=[False, True, False]),
        "half_tick": dict(spike_times=[10.05, 20., 40.]),
    }
    for name, change in event_tests.items():
        r = dict(base, **change)
        strict = name in ("outside_duplicate", "outside_unsorted", "unsigned_wrap",
                          "float_ids", "nonfinite_outside", "all_boolean", "half_tick")
        reject(name, "external_event", lambda: ep.cell_endpoints(r, 30. if strict else 0.),
               summarize, strict=strict)
    seq = mkraw([(100, 0), (200, 0), (400, 0)])
    seq["spike_times"] = np.ma.array(seq["spike_times"], mask=[0, 1, 0])
    reject("masked_middle_supplies_cv", "external_event", lambda: ep.cell_endpoints(seq), summarize)
    raw = mkraw([(100, 0), (200, 0), (400, 0)])
    for dtype in [np.float16, np.float32, np.float64]:
        typed = dict(raw, spike_times=raw["spike_times"].astype(dtype))
        check(ep.cell_endpoints(typed), ep.cell_endpoints(raw))
        log("exact_typed_" + dtype.__name__, "valid", "match", "unchanged integral-ms scores",
            summarize(ep.cell_endpoints(typed)))
    # 0.1 ps jitter is inside the standalone 1e-9 ms absolute tolerance. Report the difference.
    changed = dict(raw, spike_times=[10., 20., 40. + 1e-10])
    values = ep.cell_endpoints(changed, 0., 40.)
    assert values["spike_count"][0] == 3
    log("near_grid_after_stop", "definition", "tolerance", "document snapping or reject if exact",
        dict(stop_ms=40., last_event_ms=40. + 1e-10, accepted_count=int(values["spike_count"][0])))
    reject("well_outside_grid", "external_event",
           lambda: ep.cell_endpoints(dict(raw, spike_times=[10., 20., 40. + 1e-8])), summarize, strict=True)
    for name, gids in {
            "masked_pop": {"A": np.ma.array([0, 1, 2], mask=[1, 0, 0])},
            "boolean_mixture_pop": {"A": [0, True, 2]},
            "integer_pop_label": {17: [0, 1, 2]},
            "overlap": {"A": [0, 1], "B": [1, 2]},
            "hole": {"A": [0, 2]}, "reserved": {"total": [0, 1, 2]}}.items():
        reject(name, "external_roster", lambda: ep.roster(dict(base, population_gids=gids)),
               strict=name in ("overlap", "hole", "reserved"))
    unordered = ep.roster(dict(base, population_gids={"A": [2, 0, 1]}))
    reference = ep.summarize_cells(ep.cell_endpoints(base), ep.roster(base))["A"]
    test = ep.summarize_cells(ep.cell_endpoints(base), unordered)["A"]
    check(test, reference)
    log("unordered_roster_summary", "definition", "order_only",
        "aggregate unchanged, order-sensitive hash must be documented", unordered)
    groups = {"total": np.arange(3)}
    good = np.array([0, 1, 4], dtype=int)
    for name, arr, ids in [
        ("masked_counts", np.ma.array(good, mask=[0, 0, 1]), [0, 1, 2]),
        ("nan_count", np.array([0., 1., np.nan]), [0, 1, 2]),
        ("fractional_count", np.array([0., 1., 4.5]), [0, 1, 2]),
        ("negative_count", np.array([0, 1, -4]), [0, 1, 2]),
        ("duplicate_gid", good, [0, 2, 2]),
        ("negative_gid", good, [-1, 1, 2]),
        ("inf_count", np.array([0., 1., np.inf]), [0, 1, 2]),
        ("out_of_bounds", good, [0, 1, 3])]:
        d = {s: {"spike_count": arr} for s in STATES}
        roster = {"total": np.array(ids)}
        reject(name, "direct_decompose", lambda: ep.decompose_cells(d, roster),
               lambda out: out["total"]["spike_count"]["common"],
               strict=name in ("inf_count", "out_of_bounds"))
    f = {s: ep.cell_endpoints(mkraw([(10, 0), (20, 0), (35, 0)])) for s in STATES}
    f["DU"]["cv2"] = np.ma.array(f["DU"]["cv2"], mask=[1, 0, 0])
    reject("masked_cv2_decompose", "direct_decompose", lambda: ep.decompose_cells(f, groups),
           lambda out: out["total"]["cv2"]["common"])
    reject("masked_cv2_interval_support", "exchange_control",
           lambda: interval_support({("euler", .1): f}, groups), strict=True)
    good_cells = ep.cell_endpoints(mkraw([(10, 0), (20, 0), (35, 0)]))
    bad_cells = dict(good_cells, spike_count=np.array([3., np.nan, 0.]))
    reject("nan_count_summary", "direct_summary", lambda: ep.summarize_cells(bad_cells, groups))
    reject("duplicate_subgroup_summary", "direct_summary",
           lambda: ep.summarize_cells(good_cells, {"total": np.arange(3), "A": np.array([0, 0])}),
           lambda x: x["A"])


def test_eligibility():
    # Actual events, including a two-spike cell that can contribute to pause but never CV2.
    for label, masks in {
        "partial": [(0, 1), (0, 2), (1, 2), (0, 1)],
        "one_shared": [(0, 1), (0, 2), (0, 3), (0, 1)],
        "same_set": [(0, 1)] * 4,
        "empty_ud": [(0, 1), (), (0, 1), (0, 2)],
    }.items():
        cells = {}
        for i, s in enumerate(STATES):
            pairs = [(10, 4), (1090, 4), (21, 5)]
            for gid in masks[i]:
                pairs.extend([(10, gid), (100, gid), (190 + 10*gid + i*10, gid)])
            cells[s] = ep.cell_endpoints(mkraw(pairs, n=7))
        groups = {"total": np.arange(7)}
        out = ep.decompose_cells(cells, groups)
        expected = sorted(set.intersection(*(set(m) for m in masks)))
        cv = out["total"]["cv2"]
        assert cv["common"]["n"] == len(expected)
        assert cv["common"]["gid_sha256"] == gid_hash(expected)
        assert cv["all"]["n"] == dict(zip(STATES, map(len, masks)))
        assert out["total"]["long_pause_fraction"]["common"]["n"] == len(expected)+1
        for m in METRICS[:3]:
            assert out["total"][m]["common"]["n"] == 7
        all_scope = mech.describe_readout(out, "total", "cv2", "all", 7)
        shared_scope = mech.describe_readout(out, "total", "cv2", "common", 7)
        assert all_scope["comparable_as_same_cells"] == (label == "same_set")
        assert shared_scope["comparable_as_same_cells"] == bool(expected)
        if not expected:
            assert math.isnan(cv["common"]["delta_total"])
        if label == "empty_ud":
            assert math.isfinite(cv["all"]["delta_total"]) and math.isnan(cv["all"]["delta_input"])
        log("eligibility_" + label, "valid", "match", dict(shared=expected, included_rate=7),
            dict(n_all=cv["all"]["n"], n_matched=cv["common"]["n"],
                 same_all=all_scope["comparable_as_same_cells"],
                 same_common=shared_scope["comparable_as_same_cells"],
                 all_delta_input=cv["all"]["delta_input"], all_delta_total=cv["all"]["delta_total"],
                 common_delta_total=cv["common"]["delta_total"]))


def synthetic_events(high=31):
    w = witness(high)
    records = {}
    for key in ("dd", "du"):
        events = []
        for j, (k, pair) in enumerate(((high, w[key+"_high"]), (3, w[key+"3"]))):
            t = 10
            gid = int(POPS[LAT][j])
            events.append((t, gid))
            for i in range(k-1):
                t += 50 * pair[i % 2]
                events.append((t, gid))
        assert max(t for t, _ in events) <= 5000
        records[key.upper()] = sorted(events)
    return records, w


def fake_raw(state, events, duration=500., dt=.1, block=.5):
    raw = mkraw(events, n=N, end=round(duration/dt), dt=dt)
    raw["population_gids"] = {p: a.copy() for p, a in POPS.items()}
    raw["spike_count"] = len(events)
    graph = dict(topology_sha256=digest(b"synthetic graph"), effective_synapses_sha256=digest(b"S"),
                 effective_cells_sha256=digest(state.name[1].encode()))
    gate = dict(route="sham", gain_nS_per_pa=0., exposure=None, status="synthetic_offline",
                integrated_peak_sum_nS_per_cell=0., pending_peak_nS_per_cell=0.,
                scheduled_peak_sum_nS_per_cell=0.)
    counts = np.bincount(raw["spike_ids"], minlength=N)
    # Minimal artificial receipts for the real reporting path. Never represented as native evidence.
    raw["receipt"].update(synthetic_test_double=True, condition="D_sham", n_spikes=len(events),
        seed=20261219, duration_ms=duration, exchange_ms=block, manifest_total_cells=N,
        dynamic_backend_cells=N, numerics=dict(membrane_solver="euler", dt_ms=dt),
        terminal_window_ms=[0., duration], graph=graph, spike_sha256=gid_hash(events),
        population_spike_counts={p:int(counts[v].sum()) for p,v in POPS.items()},
        exposure_delivery=gate, tus_route="sham", tus_gain_nS_per_pa=0.,
        external_input_sha256=digest(b"constant command"), waveform_drive=None,
        overrides=dict(pathways={}, intrinsic=state.intrinsic_overrides))
    return raw


def exchange(records, fault=None, metric="cv2", duration=500., block=.5):
    def manufacture(manifest, state, **kw):
        assert manifest is MANIFEST and not kw["record_inputs"] and kw["dt_ms"] == .1
        s = state.name
        r = fake_raw(state, records["D"+s[1]], duration, .1, block)
        if fault == "all_consistent_swap" or (s == "DU" and fault == "one_swap"):
            g = r["population_gids"]
            g[LAT][0], g["PC_L"][-1] = g["PC_L"][-1], g[LAT][0]
        if fault == "unordered_group":
            r["population_gids"][LAT] = r["population_gids"][LAT][::-1]
        if fault == "masked_population" and s == "DU":
            x = r["population_gids"][LAT]
            r["population_gids"][LAT] = np.ma.array(x, mask=np.arange(len(x)) == 0)
        if s == "DU":
            n = len(r["spike_ids"])
            if fault in ("masked_event_id", "masked_event_time"):
                key = "spike_ids" if fault == "masked_event_id" else "spike_times"
                r[key] = np.ma.array(r[key], mask=np.arange(n) == 0)
            if fault == "event_removed":
                for k in ("spike_ids", "spike_times"):
                    r[k] = r[k][1:]
            if fault == "wrong_native_count":
                r["receipt"]["n_spikes"] += 1
            if fault == "wrong_optional_count":
                r["spike_count"] += 1
            if fault == "wrong_population_count":
                r["receipt"]["population_spike_counts"][LAT] += 1
            if fault == "wrong_raw_duration":
                r["duration_ms"] = duration * 2
            if fault == "wrong_grid_rescaled_times":
                r["receipt"]["dt_ms"] = .05
                r["spike_times"] *= .5
            if fault == "wrong_declared_window":
                r["receipt"]["terminal_window_ms"][1] = duration * 2
            if fault == "jitter_inside_standalone_tolerance":
                r["spike_times"][-1] += 1e-10
            if fault == "wrong_graph":
                r["receipt"]["graph"]["topology_sha256"] = digest(b"other")
        return r, {}

    d = mech.NetworkState("D", {}, {})
    u = mech.NetworkState("U", {}, {})
    with patch.object(mech, "_run_state", side_effect=manufacture) as injected:
        result, raws = mech.four_network_exchange_raw(
            MANIFEST, disease_input=d, tus_input=u,
            disease_intrinsic={LAT: {"bias_pA": 185.}}, tus_intrinsic={LAT: {"bias_pA": 190.}},
            dt_ms=.1, duration_ms=duration, exchange_ms=block, record_inputs=False,
            metric=metric, readout_population=LAT)
    assert injected.call_count == 4
    receipt = result.to_dict()
    json.dumps(receipt, allow_nan=False)
    assert receipt["biological_validation"] is False and receipt["animal_count"] == 0
    return receipt


def test_exchange():
    for high in [11, 31]:
        trains, w = synthetic_events(high)
        x = exchange(trains)
        support = x["interval_support"]["populations"][LAT]
        screen = support["screens"]["cv2"]["interaction"]
        levels = {k: v["settings"][0]["cv2"] for k,v in support["levels"].items()}
        assert x["readout_scope"]["comparable_as_same_cells"]
        for left,right in (("DD","UD"),("DU","UU")):
            assert x["state_receipts"][left]["spike_sha256"] == x["state_receipts"][right]["spike_sha256"]
        exact = {}
        for k,row in levels.items():
            if row["DD"] is None:
                exact[k] = None
                continue
            assert row["DD"] == row["UD"] and row["DU"] == row["UU"]
            exact[k] = math.fsum([row["UU"], -row["UD"], -row["DU"], row["DD"]])
            assert exact[k] == 0
        assert x["delta_input"] == 0. and screen["threshold_reversal_in_any_setting"]
        assert screen["has_missing"] == (high == 11)
        assert x["interaction"] == w["signed3"]
        assert levels[str(high)]["interaction"] == w["signed_high"]
        log("public_exchange_zero_input_" + str(high), "valid_arithmetic", "false_reversal",
            dict(interaction=exact, threshold_reversal_in_any_setting=False),
            dict(witness=w, interaction_headline=x["interaction"], levels=levels, screen=screen,
                 denominators={k:v["n_common"] for k,v in support["levels"].items()},
                 closure_error=x["decompositions"][LAT]["cv2"]["common"]["closure_error"]))
        # Reverse the null axis. The current order of arithmetic happens to cancel exactly here.
        y = levels["3"]
        reverse = ep.effects(dict(DD=y["DD"], UD=y["DU"], DU=y["DD"], UU=y["DU"]))
        assert reverse["interaction"] == reverse["delta_intrinsic"] == 0.
        log("reverse_null_" + str(high), "valid", "match", 0., reverse["interaction"])
    for label, values in [("large", (1., 2., 4., 8.)), ("one_ulp", (1., 1., 1., math.nextafter(1., 2.)))]:
        actual = ep.effects(dict(zip(STATES, values)))["interaction"]
        reference = math.fsum([values[3], -values[1], -values[2], values[0]])
        assert actual == reference != 0
        log("true_positive_" + label, "valid", "match", reference, actual)
    pause_events = [(1, int(POPS[LAT][0])), (1001, int(POPS[LAT][0]))]
    x = exchange(dict(DD=pause_events, DU=pause_events), metric="long_pause_fraction", duration=100.1, block=.1)
    scope = x["readout_scope"]
    assert scope["n_common"] == 1 and scope["comparable_as_same_cells"] and x["delta_total"] == 0.
    log("public_exchange_pause_support", "definition", "support_disagreement",
        "geometric support zero, no matched contrast", dict(readouts=x["readouts"], scope=scope))
    for name in ["all_consistent_swap", "one_swap", "unordered_group", "masked_population",
                 "masked_event_id", "masked_event_time", "event_removed", "wrong_native_count",
                 "wrong_optional_count", "wrong_population_count", "wrong_raw_duration",
                 "wrong_grid_rescaled_times", "wrong_declared_window", "wrong_graph",
                 "jitter_inside_standalone_tolerance"]:
        def pick(x):
            return dict(scope=x["readout_scope"], values=x["readouts"], interaction=x["interaction"],
                        declared_window=x["analysis_window_ms"],
                        reported_DU_dt_ms=x["state_receipts"]["DU"]["dt_ms"],
                        reported_DU_spikes=x["state_receipts"]["DU"]["population_spike_counts"][LAT],
                        scored_DU_spikes=x["population_readouts"]["DU"][LAT]["spike_count"])
        reject("exchange_" + name, "injected_after_runner",
               lambda: exchange(trains, fault=name,
                                metric="firing_rate_hz" if name=="wrong_raw_duration" else "cv2"),
               pick, strict=name in ["one_swap", "unordered_group", "event_removed", "wrong_native_count",
                                     "wrong_declared_window", "wrong_graph",
                                     "jitter_inside_standalone_tolerance"])


def archive_stress(data):
    # Post hoc addendum: exact copied states in arbitrary two-cell subsets, not the archived comparison.
    dd, du = data["DD"], data["DU"]
    lower = np.minimum(dd["spike_count"], du["spike_count"])
    heavy = np.flatnonzero(lower >= 31)
    light = np.flatnonzero((lower >= 3) & (lower < 11))
    n = len(heavy) * len(light)
    for m in METRICS:
        x, y = dd[m], du[m]
        ids = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        residuals = [ep.effects(dict(DD=float(x[i]), UD=float(x[i]), DU=float(y[i]), UU=float(y[i])))
                     ["interaction"] for i in ids]
        log("posthoc_single_" + m, "posthoc_identity", "roundoff" if any(residuals) else "match",
            "all interactions exactly zero", dict(n=len(ids), nonzero=sum(bool(r) for r in residuals),
                                                   max_abs=max(map(abs, residuals), default=0.)))
    for m in ("isi_cv", "cv2"):
        def interaction(ids):
            x = float(np.mean(dd[m][ids]))
            y = float(np.mean(du[m][ids]))
            return ep.effects(dict(DD=x, UD=x, DU=y, UU=y))["interaction"]
        failures = []
        for i in heavy:
            high = interaction([i])
            for j in light:
                both = interaction(sorted([i, j]))
                if high * both < 0:
                    failures.append(tuple(sorted((int(i), int(j)))))
        proof = None
        if failures:
            ids = list(sorted(failures)[0])
            pair = {s:{key:arr[ids] for key,arr in data["D"+s[1]].items()} for s in STATES}
            support = interval_support({("euler", .1): pair}, {"total":np.arange(2)})["populations"]["total"]
            screen = support["screens"][m]["interaction"]
            assert screen["threshold_reversal_in_any_setting"] and not screen["has_missing"]
            proof = dict(gids=POPS[LAT][ids], counts={s:data[s]["spike_count"][ids] for s in data},
                         screen=screen, by_threshold={k:v["settings"][0][m] for k,v in support["levels"].items()})
        log("posthoc_pair_" + m, "posthoc_identity", "false_reversal" if failures else "match",
            "no sign reversal on duplicated states", dict(heavy=len(heavy), light=len(light),
                pairs=n, reversal_count=len(failures), first_sorted_pair=proof))


def archive():
    base = Path("research/full_network_rebuild_20261219/cycle_10/late_01")
    index = json.loads((base / "sha256.json").read_text())
    def pinned(member):
        key = "euler_1000/" + member
        path = base / key
        assert digest(path.read_bytes()) == index[key]["sha256"]
        assert path.stat().st_size == index[key]["bytes"]
        return path
    with gzip.open(pinned("exchange.json.gz")) as f:
        old = json.load(f)
    assert old["analysis_window_ms"] == [2000.,5000.]
    local = {"total": np.arange(225)}
    data = {}
    for s in ("DD","DU"):
        r = old["state_receipts"][s]
        assert r["dt_ms"] == .1 and r["duration_ms"] == 5000. and r["seed"] == 202612271
        assert r["numerics"]["membrane_solver"] == "euler"
        with np.load(pinned(s + ".npz"), allow_pickle=False) as z:
            events = z["events"]  # only this member
        assert events.shape == (r["n_spikes"], 2) and gid_hash(events) == r["spike_sha256"]
        t,g = events.T
        assert t.min()>0 and t.max()<=50000 and g.min()>=0 and g.max()<N
        assert np.all((t[1:] > t[:-1]) | ((t[1:] == t[:-1]) & (g[1:] > g[:-1])))
        mask = (g >= POPS[LAT][0]) & (g <= POPS[LAT][-1])
        assert int(mask.sum()) == r["population_spike_counts"][LAT]
        pairs = [(int(tick), int(gid-POPS[LAT][0])) for tick,gid in events[mask]]
        raw = mkraw(pairs, n=225, end=50000)
        values = ep.cell_endpoints(raw, 2000., 5000.)
        data[s] = values
        ref = independent(pairs, 225, 20000, 50000, .1)
        means = ep.summarize_cells(values, local)["total"]
        ref_means = independent_group(ref, local["total"])
        max_err = max(check(values, ref), check(means, ref_means))
        prior = old["population_readouts"][s][LAT]
        archive_err = check(prior, means)
        log("archive_primary_"+s, "archive_original", "match",
            "original (2000,5000] ms and seven independent endpoints", dict(
                seed=r["seed"], dt_ms=r["dt_ms"], original_event_sha256=r["spike_sha256"],
                total_events_verified=len(events), lat_events=len(pairs), summary=means,
                max_scaled_error=max_err, max_archived_scaled_error=archive_err))
        short = ep.cell_endpoints(raw, 2000., 2100.1)
        check(short, independent(pairs, 225, 20000, 21001, .1))
        geo = independent(pairs, 225, 20000, 21001, .1, geometric=True)
        rows = ep.summarize_cells(short, local)["total"]
        physical = independent_group(geo, local["total"])
        assert physical["n_long_pause_fraction"] == 0 and rows["n_long_pause_fraction"] > 0
        log("archive_offline_new_window_"+s, "archive_recut", "support_disagreement",
            "n=0 under strict observability", dict(window=[2000,2100.1], n_peak_pairs_or_more=rows["n_long_pause_fraction"],
                n_time_eligible=rows["n_long_pause_time_fraction"], long_pause_fraction=rows["long_pause_fraction"],
                long_pause_time_fraction=rows["long_pause_time_fraction"], spike_count=rows["spike_count"]))
    duplicated = {s:data["D"+s[1]] for s in STATES}
    support = interval_support({("euler",.1): duplicated}, local)["populations"]["total"]
    values = {k:{m:v["settings"][0][m]["interaction"] for m in ("isi_cv","cv2")}
              for k,v in support["levels"].items()}
    assert all(v == 0 for row in values.values() for v in row.values())
    log("archive_copied_input_full_lat", "archive_identity", "match",
        "DD cloned as UD, DU cloned as UU. Not the original four-state exchange",
        dict(interactions=values, denominators={k:v["n_common"] for k,v in support["levels"].items()}))
    archive_stress(data)


def main():
    def forbidden(*a, **kw):
        raise AssertionError("native simulation forbidden by this audit")
    with (patch.object(neural, "_library", side_effect=forbidden) as lib,
          patch.object(runner.FullNetworkRunner, "__init__", side_effect=forbidden) as init,
          patch.object(runner.FullNetworkRunner, "run_raw", side_effect=forbidden) as run):
        test_calculation()
        test_ingestion()
        test_eligibility()
        test_exchange()
        archive()
        assert lib.call_count == init.call_count == run.call_count == 0
    REPORT.update(cases_count=len(CASES), outcomes=Counter(c["outcome"] for c in CASES),
                  categories=Counter(c["category"] for c in CASES))
    with (OUT/"results.json").open("x") as f:
        json.dump(clean(REPORT), f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    with (OUT/"cases.csv").open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case","category","outcome","expected_json","observed_json"])
        for row in CASES:
            w.writerow([row[k] for k in ("case", "category", "outcome")] +
                       [json.dumps(row[k], sort_keys=True, allow_nan=False) for k in ("expected", "observed")])
    print(json.dumps({k:v for k,v in REPORT.items() if k!="cases"}, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
