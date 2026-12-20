"""Independently verify the frozen cycle_04 route archive at dbb41501.

No simulator, production estimators or prior checker are imported. This is a
retrospective archive check, not a new neural solve or biological validation.
"""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BASE = "dbb4150108a530cdba53fec6e91cdac3d7ac519e"
CYCLE = ROOT / "research/full_network_rebuild_20261219/cycle_04"
HISTORY = CYCLE.parent / "cycle_03/history"
ARCHIVE = CYCLE / "routes_01"
INDEX_SHA = "b19db39808103fe1bbbac6e7ae507c1497965b94a1eaeb596d3b5b52d6911167"
PROTOCOL_SHA = "9fc859c4908da994b23c0ad580abb6d3167547d40019cf88555141700137a632"
SEEDS = range(20261219, 20261224)
WINDOWS = ((2000, 2500), (2500, 3000))
MAIN = ("sham", "direct", "sensory", "off_focus")
# Transcribed from the registered contrast, independently of the producer.
CASES = {
    "sham": ["sham", None, 0., 0., None],
    "direct": ["direct_lcn", "Lat_E_L", 500., 1e-5, 480.],
    "sensory": ["sensory_auditory", "MF_L", 500., 1e-5, 480.],
    "off_focus": ["off_focus", "PC_L", 500., 1e-5, 480.],
    "sensory_io": ["sensory_auditory", "IO_L", 500., 1e-5, 480.],
    "off_focus_io": ["off_focus", "IO_L", 500., 1e-5, 480.],
    "same_product": ["direct_lcn", "Lat_E_L", 250., 2e-5, 480.],
    "carrier_only": ["direct_lcn", "Lat_E_L", 500., 1e-5, 500.],
    "zero_pressure": ["direct_lcn", "Lat_E_L", 0., 1e-5, 480.],
    "zero_gain": ["direct_lcn", "Lat_E_L", 500., 0., 480.],
}
EQUAL = (("direct", "same_product"), ("direct", "carrier_only"),
         ("sensory_io", "off_focus_io"), ("sham", "zero_pressure"), ("sham", "zero_gain"))
ZERO_INPUT_SHA = sha256(bytes(6000 * 29 * 8)).hexdigest()  # 28 inputs and engagement


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    data = {}
    for key, value in pairs:
        require(key not in data, f"duplicate JSON key {key}")
        data[key] = value
    return data


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def digest(raw):
    return sha256(raw).hexdigest()


def frozen(name):
    return subprocess.check_output(["git", "show", f"{BASE}:{name}"], cwd=ROOT)


def exact(actual, expected, key):
    """Check all JSON field names and types, including bool versus int."""
    require(type(actual) is type(expected), f"{key} type")
    if isinstance(expected, dict):
        require(actual.keys() == expected.keys(), f"{key} fields")
        for name, value in expected.items():
            exact(actual[name], value, f"{key}.{name}")
    elif isinstance(expected, list):
        require(len(actual) == len(expected), f"{key} length")
        for i, value in enumerate(expected):
            exact(actual[i], value, f"{key}[{i}]")
    else:
        require(actual == expected, f"{key} expected {expected!r}, received {actual!r}")


def check_files(folder, names, index):
    for name in names:
        data = (folder / name).read_bytes()
        exact(index[name], {"bytes": len(data), "sha256": digest(data)}, name)


def check_archive(folder):
    index = load(folder / "sha256.json")
    names = {"checks.json", "protocol.json", "populations.csv", "pairs.csv"}
    names.update(f"s{seed}.{ext}" for seed in SEEDS for ext in ("json", "npz"))
    require(set(index) == names, "incomplete file index")
    require({x.name for x in folder.iterdir()} == names | {"sha256.json"}, "unindexed file")
    check_files(folder, names, index)
    require(index["protocol.json"]["sha256"] == PROTOCOL_SHA, "unregistered protocol")
    protocol = load(folder / "protocol.json")
    exact(protocol["cases"], CASES, "cases")
    exact(protocol["seeds"], list(SEEDS), "seeds")
    exact(protocol["windows_ms"], [list(w) for w in WINDOWS], "windows")
    exact(protocol["equivalent_pairs"], [list(p) for p in EQUAL], "equivalences")
    sources = protocol["source_sha256"]
    for name, value in sources.items():
        require(digest(frozen(name)) == value, f"{BASE} source mismatch {name}")
    history_file = HISTORY / "sha256.json"
    require(digest(history_file.read_bytes()) == sources[history_file.relative_to(ROOT).as_posix()],
            "history index changed")
    history = load(history_file)
    check_files(HISTORY, [f"s{s}_dt0.1.{ext}" for s in SEEDS for ext in ("npz", "json")], history)
    required = {f"{case}_{field}" for case in CASES
                for field in ("common_history", "background", "addresses", "timing")}
    required.update(("direct_archive", "sham_archive"))
    required.update(f"equivalence_{a}_{b}" for a, b in EQUAL)
    exact(load(folder / "checks.json"),
          dict(checks={str(s): dict.fromkeys(required, True) for s in SEEDS}, passed=True,
               failures=[], biological_validation=False, animal_count=0), "checks")
    # Verify semantics even for a coherent re-indexed fixture. Only the pinned
    # original index can ultimately be accepted by verify().
    return len(sources)


def layout():
    groups = {}
    start = 0
    for item in json.loads(frozen("src/dn_sca_tus/full_network/manifest_v2.json"))["populations"]:
        groups[item["name"]] = slice(start, start + item["count"])
        start += item["count"]
    require(start == 2576 and len(groups) == 22, "unexpected GID layout")
    groups["total"] = slice(0, start)
    return groups


def delivery(case, groups):
    route, target, pressure, gain, carrier = CASES[case]
    gate = case != "sham"
    active = pressure * gain > 0
    gids = np.arange(2576, dtype="<i4")[groups[target]].tobytes() if active else b""
    # The 500 envelope periods each cover five full steps. Delivery is at
    # the right endpoint, into EX, with a reference duration of 0.5 ms.
    ticks = [t for t in range(20001, 25001) if (t - 20001) % 10 < 5] if active else []
    peaks = b"".join(struct.pack("<qd", t, .001) for t in ticks)
    header = struct.pack("<dq", .1, len(gids) // 4) + gids
    exposure = dict(route=route, pressure_pa=pressure, carrier_frequency_khz=carrier,
                    pulse_repetition_hz=1000., duty_cycle=.5, target_population=target,
                    onset_ms=2000., stop_ms=2500.) if gate else None
    return dict(route=route, target_population=target, scheduled_target_count=len(gids) // 4,
                scheduled_gids_sha256=digest(gids), tick_peak_sha256=digest(peaks),
                scheduled_spatial_tick_peak_sha256=digest(header + sha256(peaks).digest()),
                exposure=exposure, pressure_calibrated=False, carrier_resolved=False,
                biological_validation=False, reference_ms=.5, gain_nS_per_pa=gain,
                status=("synthetic_excitatory_conductance" if active else
                        "synthetic_zero_drive" if gate else "sham"),
                on_ms=250. if gate else 0., active_blocks=500 if gate else 0,
                effective_blocks=500. if gate else 0., active_time_fraction=1/12 if gate else 0.,
                arrival_convention="right_edge_first_response_next_step",
                first_arrival_tick=ticks[0] if active else None,
                last_arrival_tick=ticks[-1] if active else None,
                scheduled_events_per_cell=len(ticks), pending_events_per_cell=0,
                pending_peak_nS_per_cell=0., scheduled_peak_sum_nS_per_cell=len(ticks) * .001,
                integrated_peak_sum_nS_per_cell=len(ticks) * .001)


def terminal_degrees():
    """Reconstruct only the fixed Lat_E_L to VL_R degrees needed for impulse sums."""
    rng = np.random.default_rng(np.random.SeedSequence(20261219, spawn_key=(1,)))
    candidates = np.sort(rng.choice(225, 64, replace=False))
    # Consume the Ia and Skin draws for MF and IPN which precede Lat_to_VL.
    for targets in (100, 12):
        for pool, degree in ((8, 4), (4, 2)):
            for _ in range(targets):
                rng.choice(pool, degree, replace=False)
    presynaptic = np.concatenate([rng.choice(candidates, 12, replace=False) for _ in range(64)])
    return np.bincount(presynaptic, minlength=225)


def terminal(raster, source, degrees):
    x = raster[(raster[:, 1] >= source.start) & (raster[:, 1] < source.stop)]
    # A 3 ms delay followed by left-edge consumption. An arrival at 30000
    # is in the queue, outside the final [29999,30000) integration interval.
    arrivals = np.bincount(x[:, 0] + 30, weights=degrees[x[:, 1] - source.start],
                           minlength=30000)[:30000]
    rise = conductance = area = 0.
    decay = math.exp(-.1)  # VL_R tau_ex=1 ms
    for peak in arrivals.tolist():
        rise += math.e * peak
        conductance = decay * conductance + (.1 * decay) * rise
        rise *= decay
        area += .1 * conductance
    return dict(native_arrived_peak_sum_nS=float(arrivals.sum()),
                delivered_peak_sum_nS=float(arrivals.sum()), delivered_alpha_area_nS_ms=area)


def isolated_ex_budget(groups):
    """Superpose the scheduled pulses alone. No recurrent activity or membrane current."""
    parameters = json.loads(frozen("src/dn_sca_tus/full_network/backend/neural_parameters.json"))
    result = {}
    for case in ("direct", "sensory", "off_focus", "sensory_io"):
        target = CASES[case][1]
        size = groups[target].stop - groups[target].start
        tau = parameters["populations"][target][8]
        u = .1 / tau
        # A peak w entering at tick t contributes w*e*k*u*exp(-k*u) at
        # sample t+k, k>=1. Sum the closed-form tail over retained samples.
        decay = math.exp(-u)
        def tail(n):
            return (decay**(n+1))*(1 + n*(1-decay))/(1-decay)**2

        starts = [tick for tick in range(20001, 25001) if (tick - 20001) % 10 < 5]
        def area(start):
            terms = (tail(max(0, start-t)) - tail(30000-t) for t in starts)
            return math.fsum(terms)*.001*math.e*u*.1

        result[case] = dict(target=target, cells=size, tau_ex_ms=tau,
                            population_peak_sum_nS=size*len(starts)*.001,
                            isolated_area_nS_ms_per_cell=area(20000),
                            isolated_post_gate_area_nS_ms_per_cell=area(25000),
                            isolated_population_area_nS_ms=size*area(20000))
    return result


def validate_raster(events, pre):
    require(events.dtype == np.dtype("<i4") and events.ndim == 2 and events.shape[1] == 2,
            "invalid raster dtype or shape")
    t, gid = events.T
    require(np.all((t > 0) & (t <= 30000) & (gid >= 0) & (gid < 2576)), "raster bounds")
    require(np.all(np.diff(t.astype(np.int64) * 2576 + gid) > 0), "duplicate or unsorted event")
    require(np.array_equal(events[t <= 20001], pre), "history through first arrival")


def expected_receipt(seed, case, events, graph, groups, degrees):
    d = delivery(case, groups)
    counts = np.bincount(events[:, 1], minlength=2576)
    return dict(model_id="sca_lcn_tus_full_network", condition="D_sham" if case == "sham" else "D_TUS",
                seed=seed, duration_ms=3000., manifest_total_cells=2576, dynamic_backend_cells=2576,
                dynamic_backend_edges=70876, dynamic_backend_pathways=50, registered_backend_edges=46540,
                backend_status="canonical", disease_profile="SCA_unspecified",
                disease_status="unparameterized_neutral", tus_route=d["route"],
                tus_gain_nS_per_pa=d["gain_nS_per_pa"], n_spikes=len(events),
                terminal_dose=terminal(events, groups["Lat_E_L"], degrees),
                terminal_readout="Lat_E_L_to_VL_R_conductance_not_acoustic_dose",
                behavior=dict(beam_time_s=None, speed_cm_s=None, slips=0, pauses=0, drags=0,
                              falls=0, refused=False, incomplete=True, valid_steps=0),
                tus_active_blocks=d["active_blocks"], tus_active_time_fraction=d["active_time_fraction"],
                # The legacy outer field is a count of equivalent blocks, NOT a fraction.
                tus_active_fraction=d["effective_blocks"], evidence_label="engineering_unparameterized_disease",
                graph=graph, spike_sha256=digest(events.tobytes()), dt_ms=.1, exchange_ms=.5, mode="MP",
                exposure_delivery=d, external_input_sha256=ZERO_INPUT_SHA, port_observation=None,
                waveform_drive=None, biological_validation=False, animal_count=0,
                population_spike_counts={g: int(counts[s].sum()) for g, s in groups.items() if g != "total"},
                overrides=dict(pathways={}, intrinsic={}, profile_name=None, source=None))


def check_receipt(row, expected, key):
    name = "delivered_alpha_area_nS_ms"
    actual = row["terminal_dose"][name]
    require(type(actual) is float, f"{key} terminal area type")
    error = abs(actual - expected["terminal_dose"][name])
    require(error <= 1e-10, f"{key} terminal area")
    exact(row, {**expected, "terminal_dose": {**expected["terminal_dose"], name: actual}}, key)
    return error


def summarize(events, start, stop, groups):
    segment = events[(events[:, 0] > 10 * start) & (events[:, 0] <= 10 * stop)]
    counts = np.bincount(segment[:, 1], minlength=2576)
    ordered = segment[np.argsort(segment[:, 1], kind="stable"), 0]
    trains = np.split(ordered, counts.cumsum()[:-1])
    values = np.full((2576, 4), np.nan)
    for gid, train in enumerate(trains):
        if len(train) < 2:
            continue
        gaps = np.diff(train).tolist()
        n, span = len(gaps), sum(gaps)
        if n >= 2:
            # Integer moments avoid subtracting nearly equal floating-point sums.
            squares = sum(v*v for v in gaps)
            values[gid, 0] = math.sqrt(n*(n*squares - span*span)/(n-1)) / span
            values[gid, 1] = math.fsum(2*abs(a-b)/(a+b) for a, b in zip(gaps, gaps[1:])) / (n-1)
        pauses = [v for v in gaps if v > 1000]
        values[gid, 2:] = len(pauses)/n, sum(pauses)/span
    summaries = {}
    for name, s in groups.items():
        part = segment[(segment[:, 1] >= s.start) & (segment[:, 1] < s.stop)]
        count = len(part)
        n = s.stop - s.start
        active = int(np.count_nonzero(counts[s]))
        row = dict(n_cells=n, spike_count=count, n_spike_count=n,
                   firing_rate_hz=count*1000/(n*(stop-start)), n_firing_rate_hz=n,
                   active_fraction=active/n, n_active_fraction=n, n_active=active,
                   n_silent=n-active, event_sha256=digest(part.tobytes()))
        for j, key in enumerate(("isi_cv", "cv2", "long_pause_fraction", "long_pause_time_fraction")):
            v = values[s, j]
            finite = v[np.isfinite(v)]
            row[key] = math.fsum(finite)/len(finite) if len(finite) else None
            row["n_" + key] = len(finite)
        summaries[name] = row
    return summaries, values[:, 0]


def common_cv(left, right, first_gid, available):
    x, y = np.isfinite(left), np.isfinite(right)
    both = x & y
    ids = (np.flatnonzero(both) + first_gid).astype("<i4")
    delta = math.fsum(right[both] - left[both])/len(ids) if len(ids) else None
    flip = (delta is not None and available is not None and delta*available < 0 and
            min(abs(available), abs(delta)) > 1e-10)
    return dict(n_common=len(ids), n_only_left=int(sum(x & ~y)), n_only_right=int(sum(y & ~x)),
                common_gid_sha256=digest(ids.tobytes()), delta_cv_common=delta, sign_flip=int(flip))


def compare_row(row, expected, key):
    require(row.keys() == expected.keys(), f"{key} columns")
    errors = []
    for field, value in expected.items():
        raw = row[field]
        if value is None or isinstance(value, str):
            ok = raw == ("" if value is None else value)
        elif type(value) is int:
            number = Decimal(raw)
            ok = number.is_finite() and number == value
        else:
            errors.append(abs(float(raw) - value))
            ok = errors[-1] <= 1e-10
        require(ok, f"{key}.{field} expected {value!r}, received {raw!r}")
    return errors


def compare_csv(path, expected, keys):
    seen = set()
    errors = []
    with path.open(newline="") as fp:
        reader = csv.DictReader(fp, strict=True)
        require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)),
                f"{path.name} duplicate columns")
        for row in reader:
            key = tuple(row[k] for k in keys)
            require(key in expected and key not in seen, f"{path.name} duplicate or unexpected {key}")
            seen.add(key)
            errors.extend(compare_row(row, expected[key], key))
    require(seen == expected.keys(), f"{path.name} omitted rows")
    return {"rows": len(seen), "continuous_values": len(errors), "max_error": max(errors, default=0.)}


def partition(values):
    classes = {}
    for case, value in values.items():
        classes.setdefault(value, []).append(case)
    return list(classes.values())


def verify_seed(folder, seed, groups, degrees, summaries, pairs, common):
    history = load(HISTORY / f"s{seed}_dt0.1.json")["D_sham"]
    with np.load(HISTORY / f"s{seed}_dt0.1.npz", allow_pickle=False) as z:
        baseline, direct = z["D_sham"], z["D_TUS"]
    pre = baseline[baseline[:, 0] <= 20001]
    receipts = load(folder / f"s{seed}.json")
    with np.load(folder / f"s{seed}.npz", allow_pickle=False) as z:
        require(set(z.files) == set(receipts) == set(CASES) and len(z.files) == len(CASES),
                f"{seed} case roster")
        events = {c: z[c] for c in CASES}
    require(np.array_equal(baseline, events["sham"]) and np.array_equal(direct, events["direct"]),
            "archive mismatch")
    drive, raster, terminals, cvs = {}, {}, {}, {}
    errors, first = [], {}
    for case, x in events.items():
        validate_raster(x, pre)
        expected = expected_receipt(seed, case, x, history["graph"], groups, degrees)
        errors.append(check_receipt(receipts[case], expected, f"{seed}.{case}"))
        drive[case] = expected["exposure_delivery"]["scheduled_spatial_tick_peak_sha256"]
        raster[case] = expected["spike_sha256"]
        terminals[case] = tuple(sorted(receipts[case]["terminal_dose"].items()))
        if case in MAIN[1:]:
            # Lexicographic comparison is valid after the strict tick/GID check.
            n = min(len(baseline), len(x))
            diff = np.flatnonzero(np.any(x[:n] != baseline[:n], axis=1))
            i = int(diff[0]) if len(diff) else n
            mismatch = [tuple(map(int, y[i])) for y in (x, baseline) if i < len(y)]
            first[case] = min(mismatch) if mismatch else None
        for start, stop in WINDOWS:
            part, cvs[case, start] = summarize(x, start, stop, groups)
            route, target = CASES[case][:2]
            for pop, data in part.items():
                summaries[str(seed), case, str(start), pop] = dict(
                    seed=seed, case=case, route=route, target=target, start=start, stop=stop,
                    population=pop, **data)
    for a, b in combinations(CASES, 2):
        identical = np.array_equal(events[a], events[b])
        if (a, b) in EQUAL or drive[a] == drive[b]:
            require(identical and terminals[a] == terminals[b] and drive[a] == drive[b],
                    f"{seed} failed equality {a} {b}")
        for start, stop in WINDOWS:
            for pop, s in groups.items():
                left, right = [summaries[str(seed), c, str(start), pop] for c in (a, b)]
                delta = None
                if left["isi_cv"] is not None and right["isi_cv"] is not None:
                    delta = right["isi_cv"] - left["isi_cv"]
                row = dict(seed=seed, left=a, right=b, start=start, stop=stop, population=pop,
                           same_drive=int(drive[a] == drive[b]), same_entire_raster=int(identical),
                           same_terminal=int(terminals[a] == terminals[b]),
                           same_count=int(left["spike_count"] == right["spike_count"]),
                           same_window_events=int(left["event_sha256"] == right["event_sha256"]),
                           delta_spikes=right["spike_count"] - left["spike_count"],
                           delta_hz=right["firing_rate_hz"] - left["firing_rate_hz"],
                           delta_cv=delta, n_cv_left=left["n_isi_cv"], n_cv_right=right["n_isi_cv"])
                pairs[str(seed), a, b, str(start), pop] = row
                if a in MAIN and b in MAIN:
                    matched = common_cv(cvs[a, start][s], cvs[b, start][s], s.start, delta)
                    common.append({**row, **matched})
    return dict(seed=seed, n_receipts=len(receipts), terminal_max_error=max(errors),
                first_difference_from_sham_tick_gid=first, scheduled_input_classes=partition(drive),
                raster_classes=partition(raster), terminal_classes=partition(terminals))


def pooling(rows):
    return dict(n_pairs=len(rows), same_events=sum(r["same_window_events"] for r in rows),
                same_count_different_events=sum(r["same_count"] and not r["same_window_events"] for r in rows),
                common_estimable=sum(r["n_common"] > 0 for r in rows),
                changed_membership=sum(r["n_only_left"] + r["n_only_right"] > 0 for r in rows),
                changed_equal_denominators=sum(r["n_only_left"] == r["n_only_right"] > 0 for r in rows),
                cv_sign_flips=sum(r["sign_flip"] for r in rows))


def verify(folder):
    sources = check_archive(folder)
    groups, degrees = layout(), terminal_degrees()
    summaries, pairs, common = {}, {}, []
    seeds = [verify_seed(folder, seed, groups, degrees, summaries, pairs, common) for seed in SEEDS]
    populations = compare_csv(folder / "populations.csv", summaries, ("seed", "case", "start", "population"))
    contrasts = compare_csv(folder / "pairs.csv", pairs, ("seed", "left", "right", "start", "population"))
    require(digest((folder / "sha256.json").read_bytes()) == INDEX_SHA, "re-indexed archive")
    stats = {g: {str(start): pooling([r for r in common if r["population"] == g
                                       and (start == "all" or r["start"] == start)])
                 for start in (2000, 2500, "all")} for g in groups}
    result = dict(archive_commit=BASE, archive_index_sha256=INDEX_SHA, checked_source_files=sources,
                  n_receipts=sum(s["n_receipts"] for s in seeds), populations=populations,
                  pairs=contrasts, seeds=seeds, n_main_pair_rows=len(common), main_pair_stats=stats,
                  terminal_degree_sha256=digest(degrees.astype("<i4").tobytes()),
                  terminal_max_error=max(s["terminal_max_error"] for s in seeds),
                  historical_tus_active_fraction_unit="equivalent_exchange_blocks",
                  active_fixture_timing=dict(outer_gate_ms=[2000, 2500], outer_gate_fraction_of_run=1/6,
                                             envelope_on_ms=250., envelope_on_fraction_of_run=1/12),
                  scheduled_ex_only=isolated_ex_budget(groups),
                  first_possible_response_tick=20002, event_windows="(start_ms,stop_ms]",
                  cv_flip_min_abs=1e-10, engineering_checks=True, evidence_label="engineering",
                  biological_validation=False, animal_count=0, pressure_calibrated=False,
                  limitation="Archive consistency only. Scheduled EX inputs do not establish a biological route.")
    return result, common


def run(folder, output):
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(verifier_sha256=digest(Path(__file__).read_bytes()), numpy=np.__version__,
                    command=sys.argv, python=sys.version.split()[0])
    try:
        result, rows = verify(folder)
    except Exception as exc:
        failure = dict(**metadata, engineering_checks=False, biological_validation=False,
                       animal_count=0, error=f"{type(exc).__name__} {exc}")
        (output / "failure.json").write_text(json.dumps(failure, indent=2) + "\n")
        raise
    with (output / "main_pair_cv.csv").open("x", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    result.update(metadata, main_pair_cv_sha256=digest((output / "main_pair_cv.csv").read_bytes()))
    (output / "receipt.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("verified", result["n_receipts"], "receipts", result["populations"], result["pairs"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.input, args.output)
