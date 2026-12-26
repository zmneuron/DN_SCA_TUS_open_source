"""Independent event-file audit for continuous MP trajectories, without loading native code."""
from __future__ import annotations

from fractions import Fraction
import io
from hashlib import sha256
import json
import math
import zipfile

import numpy as np

from scripts.research.network_artifacts import RESEARCH, SOURCE, hash_file
from scripts.research.network_spike_support import (
    STATES, CONTRASTS, compare_optional, gid_digest, require, score_window, validate_events,
)

ARCHIVE = RESEARCH / "cycle_07/solver_peer_cache.zip"
ARCHIVE_DIGEST = "98e260d4c05d47409b15ef2ced3ba2b9b4937c0462db94e9098da97a8c8e2aff"
SPIKES = ("spike_count", "firing_rate_hz", "active_fraction", "isi_cv", "cv2",
          "long_pause_fraction", "long_pause_time_fraction")


def read_graph():
    require(hash_file(ARCHIVE) == ARCHIVE_DIGEST, "changed historical edge file")
    with zipfile.ZipFile(ARCHIVE) as z:
        meta = json.loads(z.read("graph.json"))
        with np.load(io.BytesIO(z.read("graph.npz")), allow_pickle=False) as raw:
            edges = raw["edges"]
            params = raw["params"]
    manifest = json.loads((SOURCE/"manifest_v2.json").read_bytes())
    graph_id = gid_digest(edges[:, [0, 1, 2, 4]])
    require(graph_id == manifest["default_graph_sha256"] and edges.shape == (70876, 5), "graph mismatch")
    groups = {name: np.array(gids, dtype=int) for name, gids in meta["groups"].items()}
    require(len(groups) == 22 and len(meta["pathways"]) == 50, "unexpected grouping")
    total = np.arange(2576)
    require(np.array_equal(np.sort(np.concatenate(list(groups.values()))), total), "not a partition")
    offset = 0
    for pop in manifest["populations"]:
        require(np.array_equal(groups[pop["name"]], np.arange(offset, offset+pop["count"])), "GID drift")
        offset += pop["count"]
    groups["total"] = total
    row, = (p for p in meta["pathways"] if p["receptor"] == "LATIN")
    require(row["name"] == "Lat_to_VL" and row["delay_ms"] == 3 and row["peak_nS"] == 1.
            and not row["tau_rec_ms"] and np.all(params[groups["VL_R"], 7] == 1), "unexpected Lat projection")
    links = edges[edges[:, 2] == row["path_id"]]
    require(len(links) == 768 and np.all(links[:, 4] == 3) and
            np.all(np.isin(links[:, 0], groups["Lat_E_L"])) and
            np.all(np.isin(links[:, 1], groups["VL_R"])), "incorrect Lat endpoints")
    return graph_id, groups, links[:, :2], edges, meta["pathways"]


def verify_inputs(source, expected):
    require(hash_file(source/"sha256.json") == expected, "unexpected input fingerprint")
    rows = json.loads((source/"sha256.json").read_text())
    files = {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}
    require(files == set(rows) | {"sha256.json"}, "missing or additional input")
    for name, entry in rows.items():
        p = source/name
        require(not p.is_symlink() and p.stat().st_size == entry["bytes"] and
                hash_file(p) == entry["sha256"], name)
    return len(rows)


def verify_run(r, events, groups, graph_id, h, start_ms, stop_ms, solver, seed):
    start, stop = round(start_ms/h), round(stop_ms/h)
    require((r["mode"], r["dt_ms"], r["duration_ms"], r["seed"], r["exchange_ms"]) ==
            ("MP", h, stop_ms, seed, .5) and r["terminal_window_ms"] == [start_ms, stop_ms], "run clock")
    require(r["animal_count"] == 0 and r["biological_validation"] is False and
            r["behavior"]["incomplete"] is True and r["behavior"]["valid_steps"] == 0, "evidence status")
    require(r["dynamic_backend_cells"] == 2576 and r["dynamic_backend_pathways"] == 50 and
            r["dynamic_backend_edges"] == 70876 and r["registered_backend_edges"] == 46540 and
            r["graph"]["verified"] and r["graph"]["topology_sha256"] == graph_id, "network mismatch")
    require(r["numerics"]["membrane_solver"] == solver and r["numerics"]["dt_ms"] == h and
            r["numerics"]["euler_guard"] == (solver == "euler"), "solver mismatch")
    if solver == "euler":
        require(r["numerics"]["max_hG_over_C"] <= 1. and not r["numerics"]["updates_over_one"], "Euler")
    clock = r["command_clock"]
    require(clock["sampling"] == "constant_zero" and clock["native_start_window_tick"] == start and
            clock["native_end_tick"] == stop and clock["native_events_verified"] == len(events) and
            clock["expanded_sha256"] == sha256(bytes(29*8*stop)).hexdigest(), "clock or command")
    validate_events(events, 2576, stop, r["spike_sha256"])
    counts = np.bincount(events[:, 1], minlength=2576)
    require(len(events) == r["n_spikes"] and
            r["population_spike_counts"] == {p:int(counts[ids].sum()) for p, ids in groups.items()
                                               if p!="total"}, "population total")


def check_ports(record, stats, delivered, arrivals, h, start_ms, stop_ms, sham=True):
    obs = record["port_observation"]
    split = obs["source_split"]
    require(obs["start_ms"] == start_ms and obs["stop_ms"] == stop_ms and
            split["start_tick"] == round(start_ms/h) and split["stop_tick"] == round(stop_ms/h),
            "observation interval")
    for v, shape, digest in [(stats, (2576,3,7), obs["stats_sha256"]),
                             (delivered, (3,2576,3,7), split["delivered_sha256"]),
                             (arrivals, (2,2576,4,2), split["arrivals_sha256"])]:
        require(v.shape == shape and v.dtype.kind == "f" and np.isfinite(v).all() and
                np.all(v >= 0) and sha256(v.astype("<f8").tobytes()).hexdigest() == digest,
                "observation shape, type, finite data or digest")
    require(not delivered[2].any(), "MP must not use a surrogate")
    if sham:
        require(not arrivals[1].any() and not delivered[1].any() and
                np.array_equal(stats, delivered[0]), "sham has additional delivered input")
    require(int(arrivals[0, :, :, 0].sum()) == split["graph_positive_contacts"]
            and int(arrivals[1, :, :, 0].sum()) == split["injected_positive_calls"], "contact totals")
    for i in (0, 1):
        a = arrivals[i, :, :3].copy()
        a[:, 0] += arrivals[i, :, 3]
        require(np.allclose(a[:,:,1], delivered[i,:,:,1], rtol=1e-10, atol=1e-10), "port peak mismatch")
        require(np.all(a[:,:,0] >= delivered[i,:,:,0]), "more bins than positive contacts")
    require(np.allclose(delivered[:, :, :, 1:3].sum(axis=0), stats[:, :, 1:3],
                        rtol=1e-10, atol=1e-10), "non-additive merged inputs")


def projection(events, links, h, start_ms, stop_ms, arrivals=None):
    """Geometric tails of alpha(kh)=kh exp(1-kh). Account for every presynaptic GID."""
    start, stop = round(start_ms/h), round(stop_ms/h)
    t, gids = events.T
    weight = np.bincount(links[:, 0], minlength=2576)
    arrival = t.astype(np.int64) + round(3/h)
    retain = (arrival < stop) & (weight[gids] > 0)
    a, g = arrival[retain], gids[retain]
    strength = weight[g]
    own = a >= start
    if arrivals is not None:
        per_source = np.bincount(g[own], minlength=2576)
        targets = np.bincount(links[:,1], weights=per_source[links[:,0]], minlength=2576)
        require(np.array_equal(targets, arrivals[0,:,3,0]) and
                np.array_equal(targets, arrivals[0,:,3,1]), "per-target projection")
    d = -math.expm1(-h)
    def tail(k):
        # sum_{j>=k} j*exp(-hj) = exp(-kh)*(k + exp(-h)/(1-exp(-h)))/(1-exp(-h))
        return h*h*math.e*np.exp(-h*k)*(k+math.exp(-h)/d)/d
    end_tail = tail(stop-a+1)
    current_area = strength*(tail(np.maximum(1, start-a+1))-end_tail)
    all_area = strength*(tail(np.ones_like(a))-end_tail)
    def report(amount, area):
        return dict(native_arrived_peak_sum_nS=int(amount), delivered_peak_sum_nS=int(amount),
                    delivered_alpha_area_nS_ms=math.fsum(area))
    return report(strength.sum(), all_area), report(strength[own].sum(), current_area), math.fsum(current_area[~own])


def verify_projection(r, events, links, h, start_ms, stop_ms, arrivals):
    full, window, history = projection(events, links, h, start_ms, stop_ms, arrivals)
    errors = []
    for name, targets in [("terminal_dose", full), ("terminal_window", window)]:
        for metric, value in targets.items():
            if "peak_sum" in metric:
                require(r[name][metric] == value, "peak count mismatch")
            errors.append(compare_optional(r[name][metric], value))
    return dict(full_peak_nS=full["native_arrived_peak_sum_nS"], full_area_nS_ms=full["delivered_alpha_area_nS_ms"],
                window_peak_nS=window["native_arrived_peak_sum_nS"],
                window_area_nS_ms=window["delivered_alpha_area_nS_ms"],
                from_before_nS_ms=history, max_scaled_error=max(errors))


def complete_scores(events, h, start_ms, stop_ms, n=2576):
    a, b = round(start_ms/h), round(stop_ms/h)
    table = score_window(events, n, a, b, h)
    table["active_fraction"] = (table["spike_count"] > 0).astype(float)
    table["long_pause_fraction"] = pf = np.full(n, np.nan)
    table["long_pause_time_fraction"] = pt = np.full(n, np.nan)
    step = Fraction(str(h))
    limit = int(Fraction(100) // step)
    if (b - (a + 1)) * step > 100:
        t, gids = events.T
        keep = (t > a) & (t <= b)
        prev = np.full(n, -1, dtype=int)
        long = np.zeros(n, dtype=int)
        duration = np.zeros(n, dtype=int)
        span = np.zeros(n, dtype=int)
        for tick, gid in events[keep].tolist():
            if prev[gid] >= 0:
                gap = tick - prev[gid]
                span[gid] += gap
                if gap > limit:
                    long[gid] += 1
                    duration[gid] += gap
            prev[gid] = tick
        valid = span > 0
        pf[valid] = long[valid] / (table["spike_count"][valid] - 1)
        pt[valid] = duration[valid] / span[valid]
    return table


def contrast_values(values):
    pairs = ((1,0), (2,0), (3,0))
    effects = [None if values[i] is None or values[j] is None else values[i]-values[j] for i,j in pairs]
    dd, ud, du, uu = values
    effects.append(None if None in values else math.fsum((uu, dd, -ud, -du)))
    return effects


def check_exchange(exchange, groups, data, fields=SPIKES):
    errors = []
    for pop, ids in groups.items():
        for metric in fields:
            per = [data[s][metric] for s in STATES]
            defined = [ids[np.isfinite(v[ids])] for v in per]
            common = ids[np.all([np.isfinite(v[ids]) for v in per], axis=0)]
            pairs = exchange["decompositions"][pop][metric]
            for kind, sets in (("all", defined), ("common", [common]*4)):
                target = pairs[kind]
                if kind == "common":
                    require(target["gid_sha256"] == gid_digest(common) and target["n"] == len(common),
                            "subset hash or denominator")
                else:
                    require(target["n"] == dict(zip(STATES, map(len,sets))), "state-specific denominators")
                values = []
                for s, v, selected in zip(STATES, per, sets):
                    estimate = None
                    if len(selected):
                        estimate = math.fsum(v[selected]) / (1 if metric == "spike_count" else len(selected))
                    if metric == "spike_count":
                        require(estimate == target["readouts"][s], "count mismatch")
                    errors.append(compare_optional(target["readouts"][s], estimate))
                    if pop != "total" and kind == "all":
                        r = exchange["population_readouts"][s][pop]
                        require(r["n_"+metric] == len(selected), "population denominator")
                        errors.append(compare_optional(r[metric], estimate))
                    values.append(estimate)
                effects = contrast_values(values)
                for name, expected in zip(CONTRASTS, effects):
                    errors.append(compare_optional(target[name], expected))
                errors.append(compare_optional(target["closure_error"], None if None in values else 0.))
                if metric == exchange["metric"] and pop == "total" and kind == "all":
                    for s, v in zip(STATES, values):
                        errors.append(compare_optional(exchange["readouts"][s], v))
                    for name, expected in zip(CONTRASTS, effects):
                        errors.append(compare_optional(exchange[name], expected))
    return dict(checks=len(errors), max_scaled_error=max(errors))
