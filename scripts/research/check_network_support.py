"""Decompose engineering CV missingness in the two existing cycle 07 event archives."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.research import network_spike_support as support
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, npz, save
from scripts.research.network_spike_support import STATES, CONTRASTS, require, write_table

OLD = RESEARCH / "cycle_07"
ZIP = OLD / "solver_peer_cache.zip"
EXCHANGE = OLD / "exchange_01"
FIXED = OLD / "integrators_check_01/fixed_rosters.csv"
PROTOCOL = RESEARCH / "cycle_10/archive_protocol.md"
MID = "exponential_midpoint"
SOLVERS = ("euler", MID)
STEPS = (.1, .05, .025, .0125)
ANCHOR = 20261219
N = 2576
WINDOWS = ((0, 100), (0, 500), (100, 200), (100, 300), (100, 400), (100, 500))
PINNED = {
    ZIP.with_suffix(".json"): "84deacde5c80672ca3c4a04dc0ddc529d4aad428a1a3a97e82cd9ec17c9f16db",
    EXCHANGE / "sha256.json": "955fe0413c299c87fe0044a5db829289ad63b222a917a15402daf4a62a26ded8",
    FIXED: "defdcad3e975a205e209b114fc921d0a55ce015674b97d2f83616d53bbec2bdb",
}


def verify_sources(archive):
    for path, digest in PINNED.items():
        require(hash_file(path) == digest, "unexpected reference " + path.name)
    info = json.loads(ZIP.with_suffix(".json").read_text())
    require(hash_file(ZIP) == info["sha256"], "old archive")
    require(len(archive.namelist()) == len(set(archive.namelist())) == len(info["members"]), "archive roster")
    for name, detail in info["members"].items():
        data = archive.read(name)
        require(len(data) == detail["bytes"] and sha256(data).hexdigest() == detail["sha256"], name)
    entries = json.loads((EXCHANGE / "sha256.json").read_text())
    for name, detail in entries.items():
        path = EXCHANGE / name
        require(path.stat().st_size == detail["bytes"] and hash_file(path) == detail["sha256"], name)
    manifest = json.loads((SOURCE / "manifest_v2.json").read_text())
    graph = json.loads(archive.read("graph.json"))
    groups = {}
    k = 0
    for p in manifest["populations"]:
        ids = list(range(k, k + p["count"]))
        require(graph["groups"][p["name"]] == ids, "roster changed")
        groups[p["name"]] = np.array(ids)
        k += p["count"]
    require(k == N and len(groups) == len(graph["groups"]) == 22, "wrong populations")
    groups["total"] = np.arange(N)
    with np.load(io.BytesIO(archive.read("graph.npz")), allow_pickle=False) as raw:
        graph_id = support.gid_digest(raw["edges"][:, [0, 1, 2, 4]])
    require(graph_id == manifest["default_graph_sha256"], "unexpected graph")
    return graph_id, groups


def load_row(archive, method, seed, h, state, graph_id, signatures):
    label = f"{seed}-{round(h*10000)}"
    if method == "euler":
        r = json.loads(archive.read(f"{label}-{state}.json"))
        with np.load(io.BytesIO(archive.read(f"{label}-{state}.npz")), allow_pickle=False) as raw:
            events = np.column_stack((raw["tick"], raw["gid"]))
    else:
        solver = "euler" if method == "guarded_reference" else method
        name = f"{solver}_{seed}_{round(h*10000)}"
        r = json.loads((EXCHANGE / f"{name}.json").read_bytes())["state_receipts"][state]
        require(r["numerics"]["membrane_solver"] == solver, "wrong solver")
        with np.load(EXCHANGE / f"{name}_{state}.npz", allow_pickle=False) as raw:
            events = raw["events"]
    require((r["mode"], r["duration_ms"], r["dt_ms"], r["seed"], r["exchange_ms"]) ==
            ("MP", 500, h, seed, .5) and r["port_observation"]["start_ms"] == 100 and
            r["port_observation"]["stop_ms"] == 500, "clock mismatch")
    require((r["condition"], r["tus_route"], r["disease_status"]) ==
            ("D_sham", "sham", "profiled_hypothesis") and r["tus_active_blocks"] == 0 and
            r["command_clock"]["sampling"] == "constant_zero" and r["waveform_drive"] is None and
            not r["animal_count"] and not r["biological_validation"], "unexpected inputs")
    pc = "purkinje_to_dn_excitatory_glutamatergic"
    ov = r["overrides"]
    require(ov["profile_name"] == state and ov["pathways"] == {pc: 1.1 if state[0]=="D" else .9}
            and ov["intrinsic"] == {"Lat_E_L": {"bias_pA": 185 if state[1]=="D" else 190}}, "axes")
    require(r["n_spikes"] == len(events) and r["graph"]["topology_sha256"] == graph_id, "identity")
    for axis, key in enumerate(("effective_synapses_sha256", "effective_cells_sha256")):
        sig = r["graph"][key]
        require(sig == signatures.setdefault((axis, state[axis]), sig), "unmatched parameter signature")
    support.validate_events(events, N, round(500/h), r["spike_sha256"])
    return events


def window_rows(events, h, groups, base, rows, detail):
    record = support.score_window(events, N, round(100/h), round(500/h), h)
    t, g = events.T
    interval_counts = {}
    for start, stop in WINDOWS:
        a, b = round(start/h), round(stop/h)
        counts = np.bincount(g[(t > a) & (t <= b)].astype(int), minlength=N)
        interval_counts[start, stop] = counts
        if start:
            third = record["third_tick"]
            require(np.array_equal(counts >= 3, (third > a) & (third <= b)), "third tick mismatch")
            if stop > 200:
                require(np.all(counts >= interval_counts[start, stop-100]), "prefix loss")
        else:
            third = support.score_window(events, N, a, b, h)["third_tick"]
        detail[start, stop] = counts
        for pop, ids in groups.items():
            rows.append(dict(**base, start_ms=start, stop_ms=stop, population=pop,
                             **support.support_row(counts, third, h, ids)))
    require(np.array_equal(interval_counts[0, 100] + record["spike_count"], interval_counts[0, 500]),
            "nonadditive event windows")
    return record


def paired_sets(seed, groups, counts, patterns):
    steps = STEPS if seed == ANCHOR else STEPS[:3]
    selections = [("one_grid", (solver,), (h,)) for solver in SOLVERS for h in steps]
    selections.extend(("within_solver", (solver,), steps) for solver in SOLVERS)
    selections.extend(("same_step", SOLVERS, (h,)) for h in steps)
    selections.append(("joint", SOLVERS, steps))
    for start, stop in WINDOWS:
        for scope, methods, intervals in selections:
            mask = np.logical_and.reduce([
                np.stack([counts[m, h, s][start, stop] >= 3 for s in STATES])
                for m in methods for h in intervals])
            for pop, ids in groups.items():
                patterns.append(dict(seed=seed, population=pop, start_ms=start, stop_ms=stop,
                                     scope=scope, methods="+".join(methods), steps_ms="+".join(map(str, intervals)),
                                     **support.overlap(mask, ids)))


def compare_rows(seed, groups, records):
    seen = set()
    differences = []
    steps = STEPS if seed == ANCHOR else STEPS[:3]
    with FIXED.open() as f:
        for row in csv.DictReader(f):
            key = row["metric"]
            if int(row["seed"]) != seed or key not in ("isi_cv", "cv2"):
                continue
            m, dt, pop = row["solver"], float(row["dt_ms"]), row["population"]
            methods = SOLVERS if row["scope"] == "joint" else (m,)
            identifier = (row["scope"], key, pop, m, dt)
            require(identifier not in seen, "duplicate frozen readout")
            seen.add(identifier)
            pool = groups[pop]
            valid = np.logical_and.reduce([records[x, h][s]["spike_count"] >= 3
                                           for x in methods for h in steps for s in STATES])
            ids = pool[valid[pool]]
            require(int(row["n_cells"]) == len(pool) and len(ids) == int(row["n_common"]) and
                    support.gid_digest(ids) == row["gid_sha256"], "common subset mismatch")
            values = support.means_for_group(records[m, dt], key, ids)
            for field, est in zip((*STATES, *CONTRASTS), values+support.contrasts(values)):
                archived = float(row[field]) if row[field] else None
                differences.append(support.compare_optional(archived, est))
    require(len(seen) == 2*2*len(groups)*len(steps)*len(SOLVERS), "incomplete frozen grid")
    return dict(seed=seed, matched_rows=len(seen), values=len(differences), max_scaled_error=max(differences))


def run(out):
    rows, patterns, checks, raw_meta = [], [], [], []
    with ZipFile(ZIP) as archive:
        graph_id, groups = verify_sources(archive)
        for seed in range(ANCHOR, ANCHOR+3):
            records, counts, signatures = {}, {}, {}
            for h in STEPS if seed == ANCHOR else STEPS[:3]:
                for method in SOLVERS:
                    states = {}
                    for s in STATES:
                        ev = load_row(archive, method, seed, h, s, graph_id, signatures)
                        base = dict(seed=seed, solver=method, dt_ms=h, state=s)
                        raw_meta.append(dict(**base, spikes=len(ev), digest=support.gid_digest(ev)))
                        if (seed, h, method) == (ANCHOR, .1, "euler"):
                            ref = load_row(archive, "guarded_reference", seed, h, s, graph_id, signatures)
                            require(np.array_equal(ev, ref), "guarded reference differs")
                            raw_meta.append(dict(seed=seed, solver="guarded_reference", dt_ms=h, state=s,
                                                 spikes=len(ref), digest=support.gid_digest(ref)))
                        detail = counts[method, h, s] = {}
                        states[s] = window_rows(ev, h, groups, base, rows, detail)
                    records[method, h] = states
            paired_sets(seed, groups, counts, patterns)
            checks.append(compare_rows(seed, groups, records))
            keys = list(counts)
            npz(out / f"cells_{seed}.npz",
                score_counts=np.array([[counts[key][window] for window in WINDOWS] for key in keys]),
                third_ticks=np.array([records[m,h][s]["third_tick"] for m,h,s in keys]),
                windows_ms=np.array(WINDOWS), methods=np.array([k[0] for k in keys]),
                dt_ms=np.array([k[1] for k in keys]), states=np.array([k[2] for k in keys]))
    require(len(raw_meta) == 84 and len(rows) == 80*len(groups)*len(WINDOWS), "missing history")
    write_table(out/"archives.csv", raw_meta)
    write_table(out/"counts.csv", rows)
    write_table(out/"patterns.csv", patterns)
    save(out/"receipt.json", dict(context(__file__, support.__file__, PROTOCOL, *PINNED),
         mode="post_hoc_offline_only", simulations_executed=0, topology_sha256=graph_id,
         archived_trains=len(raw_meta), guarded_references_not_pooled=4, rows=len(rows),
         windows_ms=WINDOWS, interval_convention="(start,stop]", patterns=len(patterns),
         mask_digits=STATES, third_ticks_zero="not reached after tick at 100 ms through 500 ms",
         comparisons=checks, arithmetic_checks=True, numerical_convergence_inferred=False))
    index(out)
    print(len(rows), len(patterns), checks)
    for r in patterns:
        if r["population"]=="Lat_E_L" and r["scope"]=="joint":
            print(r["seed"], r["start_ms"], r["stop_ms"], [r["n_"+s] for s in STATES],
                  r["n_common"], r["loss_vs_smallest"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    run(fresh(p.parse_args().output))
