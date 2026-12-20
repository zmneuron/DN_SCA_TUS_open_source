"""Verify six numerical settings of the delayed MP controls from archived event tables."""
import argparse
from hashlib import sha256
import math
from pathlib import Path
import struct

import numpy as np

import check_network_route_history as source
import network_projection_windows as flow
import network_rescore as rescore
from network_artifacts import RESEARCH, context, fresh, index, save
from network_spike_support import gid_digest, require, score_window, validate_events, write_table

BASE = RESEARCH/"cycle_13"
GRID = BASE/"route_grid_01"
PRIOR = BASE/"route_delay_01"
REST = RESEARCH/"cycle_02/lat_v2"
LOCK = {
    GRID: "117e1b92f28ce3595d7f71c428f927a06607e3148981531cc6ab5dcb25b3a5b4",
    PRIOR: "c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
    REST: "2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca",
    source.SOURCE_DATA: source.PIN,
    BASE/"route_pair_01": "dee75d137f728fb1d4c28161e9f8f82b35c1becf818083e702ec4d87704839ee",
}
METHODS = ("euler", "exponential_midpoint")
STEPS = (100, 50, 25)
ARMS = ("sham", "direct", "mf")
LAT = "Lat_E_L"
KINDS = ("isi_cv", "cv2")
WINDOWS = {"full": 2_000_000, "suffix": 2_120_500}
STOP = 2_180_000


def check_drive(packet, arrays, step, name, groups, taus):
    route, target, _, recipe = source.ARMS[name]
    h = step/1000
    offset = 2_000_000//step
    rec = packet["exposure_delivery"]
    ids = groups[target].astype("<i4") if target else np.empty(0, dtype="<i4")
    n = len(ids)
    tick = source.ticks(step, recipe)+offset
    count = len(tick)*n
    require(packet["tus_route"] == route and packet["condition"] == ("D_TUS" if n else "D_sham")
            and rec["target_population"] == target and rec["route"] == route
            and not rec["pending_events_per_cell"] and rec["native_queue_verified"]
            and rec["native_injection_count"] == count and rec["scheduled_target_count"] == n
            and not rec["pressure_calibrated"] and not rec["carrier_resolved"], "drive settings")
    require(np.array_equal(arrays["call_gid"], np.tile(ids, len(tick)))
            and np.array_equal(arrays["call_tick"], np.repeat(tick, n))
            and np.array_equal(arrays["call_serial"], np.arange(1, count+1))
            and arrays["call_port"].shape == (count,) and not arrays["call_port"].any(),
            "call address or time")
    peaks = arrays["call_peak"]
    require(peaks.shape == (count,) and np.all(peaks > 0), "peak array")
    source.near(peaks, .01*h, "peak size")
    levels = peaks[::n] if n else peaks
    require(np.array_equal(peaks, np.repeat(levels, n)), "nonuniform drive")
    future = arrays["delivered"].copy()
    if n:
        future[1, ids, 0, 3] -= offset
        ex = rec["exposure"]
        require((ex["pulse_repetition_hz"], ex["duty_cycle"], ex["carrier_frequency_khz"],
                 ex["onset_ms"], ex["stop_ms"], rec["on_ms"], rec["continuous_time_centroid_ms"]) ==
                (12.5, .75, 480., 2020., 2160., 120., 2090.), "pulse schedule")
        source.near(rec["scheduled_peak_sum_nS_per_cell"], 1.2, "area")
        source.near(rec["scheduled_peak_centroid_ms"], 2090+h/2, "centroid")
    else:
        require(rec["exposure"] is None and rec["on_ms"] == 0, "unexpected gate")
    digest = sha256(b"".join(struct.pack("<qd", int(t), p) for t, p in zip(tick, levels)))
    spatial = sha256(struct.pack("<dq", h, n)+ids.tobytes()+digest.digest())
    require(rec["tick_peak_sha256"] == digest.hexdigest() and
            rec["scheduled_spatial_tick_peak_sha256"] == spatial.hexdigest(), "actual time digests")
    vector = np.zeros(180000//step)
    vector[tick-offset] = levels
    return source.inspect_ex(step, name, ids, vector, taus.get(target, 1.), future, arrays["arrivals"])


def historical(step, reference):
    path = REST/f"intact_rest_20261219_{step/1000}_5000.npz"
    meta = source.read(path.with_suffix(".json"))
    rec = meta["receipt"]
    require(not meta["driven"] and meta["key"] == "intact" and
            rec["external_input_sha256"] == sha256(bytes(10000*29*8)).hexdigest() and
            (rec["mode"], rec["exchange_ms"], rec["duration_ms"], rec["seed"], rec["dt_ms"],
             rec["condition"], rec["tus_route"]) == ("MP", .5, 5000, 20261219, step/1000, "D_sham", "sham")
            and not rec["overrides"]["intrinsic"] and not rec["overrides"]["pathways"], "legacy scope")
    with np.load(path, allow_pickle=False) as f:
        events = f["events"]
    validate_events(events, 2576, 5000000//step, rec["spike_sha256"])
    same_parameters(rec, reference)
    return events[events[:, 0] <= STOP//step], path


def same_parameters(rec, reference):
    require(rec["disease_profile"] == "SCA_unspecified" and rec["disease_status"] == "unparameterized_neutral"
            and rec["animal_count"] == 0 and rec["behavior"]["incomplete"] and
            not rec["biological_validation"] and rec["behavior"]["valid_steps"] == 0, "unexpected evidence")
    for key in ("structure_seed", "topology_sha256", "effective_synapses_sha256", "effective_cells_sha256"):
        require(rec["graph"][key] == reference["graph"][key], "different parameter table "+key)


def read_runs(graph):
    ident, groups, links, taus, masks = graph
    index_rows = source.read(GRID/"design.json")["rows"]
    design = {(r["solver"], r["step_us"], r["arm"]):r for r in index_rows}
    require(len(design) == len(index_rows) == 18 and source.read(GRID/"receipt.json")["unchanged"], "batch")
    reference = source.read(PRIOR/"100_sham/receipt.json")
    meta = []
    data = {}
    for method in METHODS:
        for step in STEPS:
            for arm in ARMS:
                key = method, step, arm
                mark = design[key]
                tag = f"{method}_{step:03d}_{arm}"
                msg = dict(solver=method, step_us=step, arm=arm)
                require(mark["tag"] == tag, "invalid key")
                prior = method == "euler" and step == 100
                old = method == "euler" and arm == "sham" and not prior
                native = None
                calls = 0
                amp = history = window_error = None
                if old:
                    e, f = historical(step, reference)
                    src = "cycle_02_truncated"
                else:
                    f = PRIOR/("100_"+arm) if prior else GRID/tag
                    src = "cycle_13_prior" if prior else "cycle_13_new"
                    native = source.read(f/"receipt.json")
                    arrays = source.unpack(f/"raw.npz")
                    e = arrays["events"]
                    same_parameters(native, reference)
                    rescore.verify_run(native, e, groups, ident, step/1000, 2120.5, 2180, method, 20261219)
                    rescore.check_ports(native, arrays["stats"], arrays["delivered"], arrays["arrivals"],
                                        step/1000, 2120.5, 2180, sham=arm == "sham")
                    proj = rescore.verify_projection(native, e, links, step/1000, 2120.5, 2180, arrays["arrivals"])
                    window_error = proj["max_scaled_error"]
                    require(window_error <= 1e-10, "terminal projection error")
                    drive = check_drive(native, arrays, step, arm, groups, taus)
                    calls, amp = drive["all_calls"], drive["peak_per_cell_nS"]
                    history = drive["normalized_early_contribution_ms"]
                    require(native["waveform_drive"] is None and
                            native["numerics"]["updates_over_one"] == 0, "solver guard")
                require(mark["source"] == (str(f.relative_to(RESEARCH)) if old or prior else None), "prior source")
                sham = data[(method, step, "sham")][0] if arm != "sham" else e
                before = e[e[:, 0] <= 2020000//step]
                require(np.array_equal(before, sham[sham[:, 0] <= 2020000//step]), "pre-exposure history")
                if prior and arm == "sham":
                    require(np.array_equal(e, historical(100, reference)[0]), "legacy clock check")
                if arm != "sham":
                    reachable = masks[source.ARMS[arm][1]]
                    require(np.array_equal(e[~reachable[e[:, 1]]], sham[~reachable[sham[:, 1]]]),
                            "events outside reachable GIDs")
                data[key] = e, native
                meta.append(dict(**msg, source=src, path=str(f.relative_to(RESEARCH)), events=len(e),
                    pre_spikes=len(before), pre_sha256=gid_digest(before), spike_sha256=gid_digest(e),
                    native_checked=native is not None, calls=calls, per_cell_peak_nS=amp,
                    prior_normalized_ms=history, terminal_error=window_error))
                print(tag, src, len(before), calls, flush=True)
    return data, meta


def measure(data, groups, links):
    degrees = np.bincount(links[:, 0], minlength=2576)
    scores, account, single = {}, {}, []
    for (method, step, arm), (e, native) in data.items():
        for w, cut in WINDOWS.items():
            key = method, step, arm, w
            a, b = cut//step, STOP//step
            s = score_window(e, 2576, a, b, step/1000)
            scores[key] = s
            projected = flow.contact_window(e, degrees, 3000//step, a, b)
            require(np.array_equal(s["spike_count"], projected["source_spikes"]), "source count")
            counts = {k:int(v[groups[LAT]].sum()) for k, v in projected.items()}
            _, targets, history = rescore.projection(e, links, step/1000, cut/1000, STOP/1000)
            require(counts["arrived"] == targets["native_arrived_peak_sum_nS"], "projection count")
            if native:
                require(counts["at_stop"] == native["terminal_projection"]["pending_at_stop"] and
                        counts["pending"] == native["terminal_projection"]["pending_contacts"], "pending")
                if w == "suffix":
                    require(counts["arrived"] == native["terminal_window"]["native_arrived_peak_sum_nS"],
                            "window counts")
            account[key] = dict(solver=method, step_us=step, arm=arm, window=w, **counts,
                                total_area_nS_ms=targets["delivered_alpha_area_nS_ms"],
                                earlier_area_nS_ms=history,
                                VL_spikes=int(s["spike_count"][groups["VL_R"]].sum()))
            for pop, ids in groups.items():
                x = s["spike_count"][ids]
                single.append(dict(solver=method, step_us=step, arm=arm, population=pop, window=w,
                                   cells=len(ids), spikes=int(x.sum()), silent=int((x == 0).sum()),
                                   active=int((x > 0).sum()), eligible=int((x >= 3).sum())))
    return scores, account, single


def avg(a, b, ids):
    return math.fsum(b[ids]-a[ids])/len(ids) if len(ids) else None


def differences(scores, account, groups):
    masks, pooled = {}, {}
    for arm in ARMS[1:]:
        for pop, ids in groups.items():
            shared = np.ones(2576, dtype=bool)
            for method in METHODS:
                for step in STEPS:
                    for w in WINDOWS:
                        use = (scores[method, step, arm, w]["spike_count"] >= 3) & (
                               scores[method, step, "sham", w]["spike_count"] >= 3)
                        masks[method, step, arm, w, pop] = ids[use[ids]]
                        shared &= use
            pooled[arm, pop] = ids[shared[ids]]
    all_pairs, lat, entries = [], {}, []
    for (method, step, arm, w, pop), ids in masks.items():
        left, right = scores[method, step, "sham", w], scores[method, step, arm, w]
        fixed = masks[method, step, arm, "suffix", pop]
        common = pooled[arm, pop]
        require(set(common) <= set(fixed) <= set(ids), "support nesting")
        d = right["spike_count"][groups[pop]]-left["spike_count"][groups[pop]]
        r = dict(solver=method, step_us=step, arm=arm, window=w, population=pop, cells=len(d),
                 spikes=int(d.sum()), higher=int((d > 0).sum()), lower=int((d < 0).sum()))
        for scope, selected in (("pair", ids), ("fixed", fixed), ("across", common)):
            r[scope+"_n"] = len(selected)
            r[scope+"_sha256"] = gid_digest(selected)
            for k in KINDS:
                r[scope+"_"+k] = avg(left[k], right[k], selected)
        all_pairs.append(r)
        if pop == LAT:
            sl = account[method, step, "sham", w]
            sr = account[method, step, arm, w]
            entry = {k:v for k, v in r.items() if not k.endswith("sha256")}
            entry.update({k:sr[k]-sl[k] for k in ("projecting_spikes", "start_pending", "generated", "pending",
                "arrived", "at_start", "at_stop", "total_area_nS_ms", "earlier_area_nS_ms", "VL_spikes")})
            require(entry["arrived"] == entry["generated"]+entry["start_pending"]-entry["pending"],
                    "paired contact inventory")
            entries.append(entry)
            lat[method, step, arm, w] = entry
    return all_pairs, entries, lat


def assess(lat):
    tests, changes = [], []
    for method in METHODS:
        for step in STEPS:
            f, s = [lat[method, step, "direct", w] for w in WINDOWS]
            r = dict(solver=method, step_us=step, direct_full=f["spikes"],
                     direct_suffix=s["spikes"], direct_arrivals=s["arrived"],
                     direct_pattern=f["spikes"] > 0 and s["spikes"] < 0 and s["arrived"] > 0)
            f, s = [lat[method, step, "mf", w] for w in WINDOWS]
            for name in ("fixed", "across"):
                a, b = f[name+"_isi_cv"], s[name+"_isi_cv"]
                r.update({"mf_"+name+"_n": f[name+"_n"], "mf_"+name+"_full": a,
                          "mf_"+name+"_suffix": b,
                          "mf_"+name+"_pattern": None if a is None or b is None else a > 0 and b < 0})
            tests.append(r)
    for arm in ARMS[1:]:
        for w in WINDOWS:
            for measure in ("spikes", "arrived", "VL_spikes", "fixed_isi_cv", "across_isi_cv",
                            "fixed_cv2", "across_cv2", "total_area_nS_ms"):
                for name in (*METHODS, "midpoint_minus_euler"):
                    def delta(step):
                        if name in METHODS:
                            return lat[name, step, arm, w][measure]
                        a, b = [lat[m, step, arm, w][measure] for m in METHODS]
                        return b-a if a is not None and b is not None else None
                    a, b, c = map(delta, STEPS)
                    x = abs(a-b) if None not in (a, b) else None
                    y = abs(b-c) if None not in (b, c) else None
                    changes.append(dict(series=name, arm=arm, window=w, measure=measure, at_100=a, at_50=b,
                                        at_25=c, coarse_change=x, fine_change=y,
                                        strictly_smaller=y < x if None not in (x, y) else None))
    return tests, changes


def main(out):
    files = {p.name: rescore.verify_inputs(p, h) for p, h in LOCK.items()}
    graph = source.graph_check()
    _, groups, links, _, _ = graph
    data, meta = read_runs(graph)
    scores, account, single = measure(data, groups, links)
    all_pairs, entries, lat = differences(scores, account, groups)
    tests, changes = assess(lat)
    for name, rows in (("sources", meta), ("populations", single), ("projection", list(account.values())),
                       ("paired", all_pairs), ("lat", entries), ("patterns", tests), ("grid_changes", changes)):
        write_table(out/(name+".csv"), rows)
    require(len(meta) == 18 and len(single) == 828 and len(account) == 36 and len(all_pairs) == 552
            and len(tests) == 6 and len(entries) == 24 and len(changes) == 96, "incomplete grid")
    patterns = {}
    for k in ("direct_pattern", "mf_fixed_pattern", "mf_across_pattern"):
        values = [r[k] for r in tests]
        patterns[k] = dict(observed=values, n_supported=values.count(True), n_undefined=values.count(None),
                           stable=False if False in values else None if None in values else True)
    summary = dict(verification_passed=True, patterns=patterns, native_runs=sum(m["native_checked"] for m in meta),
                   historical_euler_sham_controls=2, checked_calls=sum(r["calls"] for r in meta),
                   events=sum(r["events"] for r in meta), settings=6, new_simulations_in_check=0,
                   post_hoc=True, convergence_claim=False, biological_prediction=False)
    save(out/"receipt.json", dict(context(__file__, source.__file__, flow.__file__, rescore.__file__,
         Path(__file__).with_name("network_spike_support.py"), BASE/"route_grid_protocol.md"),
         **summary, source_files=files, pins={p.name:v for p,v in LOCK.items()}))
    index(out)
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    main(fresh(parser.parse_args().output))
