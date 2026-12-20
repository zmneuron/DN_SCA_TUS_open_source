"""Post hoc timing and denominator decomposition of 23 archived synthetic route runs."""
import argparse
import csv
import json
from math import isfinite
from pathlib import Path

import numpy as np

from scripts.research import network_rescore as raw, network_window_pairs as win
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import gid_digest, require, validate_events, write_table

BASE = RESEARCH/"cycle_13"
ORIGINAL = BASE/"route_native_01"
DELAYED = BASE/"route_delay_01"
TABLE = BASE/"route_onset_01"
PINS = {
    ORIGINAL: "b1d883f7cdfa6f583277694f8052cd9eca94d29e6a6aec1d0f8a82c1173c7278",
    DELAYED: "c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
    TABLE: "2e76c52d085281eecf2f15dd83786f04b3a037c16355add414420a33f5407863",
}
WINDOWS = ("full", "suffix")
LIMITS = (0, 100, 500)
COLUMNS = ("isi_cv", "cv2")


def load_csv(filename, keys):
    with (TABLE/filename).open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    table = {tuple(row[k] for k in keys): row for row in rows}
    require(len(rows) == len(table), "duplicate archived keys")
    return table


def load_arm(prefix, step, arm):
    folder = (DELAYED if prefix else ORIGINAL)/f"{step:03d}_{arm}"
    with np.load(folder/"raw.npz", allow_pickle=False) as z:
        events = z["events"]
    r = json.loads((folder/"receipt.json").read_text())
    start = prefix*1000//step
    validate_events(events, 2576, start+win.END//step, r["spike_sha256"])
    require(r["dt_ms"] == step/1000 and r["animal_count"] == 0 and
            r["disease_status"] == "unparameterized_neutral" and r["behavior"]["incomplete"]
            and r["behavior"]["valid_steps"] == 0 and not r["biological_validation"],
            "wrong arm type")
    trains = [[] for _ in range(2576)]
    for tick, gid in events[events[:, 0] > start].tolist():
        trains[gid].append((tick-start)*step)
    return trains


def check(row, **expected):
    for key, v in expected.items():
        if type(v) is float:
            require(isfinite(v) and row[key] and abs(float(row[key])-v) <= 1.e-12,
                    f"metric mismatch {key} {row} {v}")
        else:
            require(row[key] == ("" if v is None else str(v)), f"mismatch {key} {row} {v}")


def score(prefix, step, arm, trains, groups, reference):
    arms = {}
    for window in WINDOWS:
        start = 0 if window == "full" else win.CUT
        selected = [[t for t in train if t > start] for train in trains]
        arms[window] = [win.train_stats(train) for train in selected]
        for pop, ids in groups.items():
            ticks = [(t+prefix*1000)//step for g in ids for t in selected[g]]
            counts = [len(selected[g]) for g in ids]
            check(reference.pop((str(prefix), str(step), arm, window, pop)),
                  cells=len(ids), spikes=len(ticks), active=sum(n > 0 for n in counts),
                  eligible=sum(n >= 3 for n in counts), first_tick=min(ticks, default=None),
                  last_tick=max(ticks, default=None))
    return arms


def pair_counts(a, b, limit):
    data = [win.decompose(x, y, limit) for x, y in zip(a, b)]
    keys = tuple(data[0])
    matrix = np.array([tuple(r.values()) for r in data], dtype=np.int64)
    return keys, matrix


def compare_windows(tag, window, aa, bb, ids, matched, rows, reference):
    x, y = aa[window], bb[window]
    active = [g for g in ids if min(x[g][0], y[g][0]) >= 3]
    deltas = [y[g][0]-x[g][0] for g in ids]
    values = [win.delta_on(x, y, active, m)[0] for m in (1, 2)]
    key = (str(tag["prefix_ms"]), str(tag["step_us"]), window, tag["population"],
           tag["left"], tag["right"])
    check(reference.pop(key), cells=len(ids), right_minus_left=sum(deltas),
          higher=sum(d > 0 for d in deltas), lower=sum(d < 0 for d in deltas),
          changed_trains=rows, symmetric_difference=matched, common_eligible=len(active),
          common_sha256=gid_digest(active), isi_cv_difference=values[0], cv2_difference=values[1])
    return active


def support(tag, aa, bb, full, late, all_both, metrics, effects):
    common = sorted(set(full) & set(late))
    require(common == late and set(all_both) <= set(late), "nested support failed")
    for m, metric in enumerate(COLUMNS, 1):
        d = {}
        for w, original in zip(WINDOWS, (full, late)):
            for label, ids in (("pair", original), ("pair_both", common), ("all_arms_both", all_both)):
                delta, na, nb, weighted = win.delta_on(aa[w], bb[w], ids, m)
                metrics.append(dict(**tag, window=w, metric=metric, support=label, cells=len(ids),
                                    gid_sha256=gid_digest(ids), right_minus_left=delta,
                                    units="gaps" if m == 1 else "adjacent_gap_pairs",
                                    left_units=na, right_units=nb, weighted_difference=weighted))
                d[w, label] = delta
        parts = win.separate(d["full", "pair"], d["full", "pair_both"],
                             d["suffix", "pair_both"], d["suffix", "pair"])
        effects.append(dict(**tag, metric=metric, full_n=len(full), suffix_n=len(late),
                            paired_both_n=len(common), all_both_n=len(all_both),
                            full=d["full", "pair"], suffix=d["suffix", "pair"],
                            fixed_full=d["full", "pair_both"], fixed_suffix=d["suffix", "pair_both"],
                            all_full=d["full", "all_arms_both"], all_suffix=d["suffix", "all_arms_both"],
                            **parts))


def main(out):
    inputs = {f.name: raw.verify_inputs(f, pin) for f, pin in PINS.items()}
    _, groups, _, _, _ = raw.read_graph()
    groups = {k: v.tolist() for k, v in groups.items()}
    single = load_csv("readout.csv", ("prefix_ms", "step_us", "arm", "window", "population"))
    pairs = load_csv("paired.csv", ("prefix_ms", "step_us", "window", "population", "left", "right"))
    require(len(single) == 1058 and len(pairs) == 1426, "incomplete comparison tables")
    counts, metrics, effects, rank, details = [], [], [], [], []
    arms = contrasts = 0
    for prefix, step in ((0, 100), (0, 50), (0, 25), (2000, 100)):
        key = str(prefix), str(step)
        names = sorted({k[2] for k in single if k[:2] == key})
        comparisons = sorted({k[4:] for k in pairs if k[:2] == key})
        arms += len(names)
        contrasts += len(comparisons)
        trains = {k: load_arm(prefix, step, k) for k in names}
        stats = {k: score(prefix, step, k, train, groups, single) for k, train in trains.items()}
        eligible = {g for g in range(2576)
                    if all(s[w][g][0] >= 3 for s in stats.values() for w in WINDOWS)}
        for a, b in comparisons:
            tag = dict(prefix_ms=prefix, step_us=step, left=a, right=b)
            print(tag, flush=True)
            if (a, b) == ("io", "io_b"):
                la, lb = trains[a][1320], trains[b][1320]
                for idx in range(max(len(la), len(lb))):
                    t = la[idx] if idx < len(la) else None
                    u = lb[idx] if idx < len(lb) else None
                    rank.append(dict(**tag, gid=1320, ordinal=idx+1, left_us=t, right_us=u,
                                     late_left=None if t is None else int(t>win.CUT),
                                     late_right=None if u is None else int(u>win.CUT)))
            prev = None
            for limit in LIMITS:
                keys, matrix = pair_counts(trains[a], trains[b], limit)
                mismatch = matrix[:, [keys.index("unmatched"), keys.index("unmatched_suffix_only")]]
                if prev is not None:
                    require(np.all(mismatch <= prev), "nonmonotone matching")
                prev = mismatch
                for pop, ids in groups.items():
                    row = dict(zip(keys, matrix[ids].sum(axis=0).tolist()))
                    changed = (mismatch[ids] > 0).sum(axis=0).tolist()
                    meta = dict(**tag, population=pop)
                    row["left_spikes"] = row.pop("left")
                    row["right_spikes"] = row.pop("right")
                    counts.append(dict(**meta, tolerance_us=limit, cells=len(ids), **row,
                                       differing=changed[0], differing_suffix_only=changed[1]))
                    if limit == 0:
                        rosters = [compare_windows(meta, w, stats[a], stats[b], ids, row[f], changed[i], pairs)
                                   for i, (w, f) in enumerate(zip(WINDOWS, ("unmatched", "unmatched_suffix_only")))]
                        support(meta, stats[a], stats[b], *rosters, [g for g in ids if g in eligible], metrics, effects)
                show = [keys.index(name) for name in ("crossing_forward", "crossing_backward", "multiple_left",
                                                      "multiple_right", "rank_forward", "rank_backward")]
                for gid in np.flatnonzero(matrix[:, show].any(axis=1)).tolist():
                    details.append(dict(**tag, gid=gid, tolerance_us=limit, **{
                        keys[i]: int(matrix[gid, i]) for i in show},
                        left_us=" ".join(map(str, trains[a][gid])), right_us=" ".join(map(str, trains[b][gid]))))
    require(not single and not pairs and arms == 23 and contrasts == 31 and len(counts) == 2139,
            "unread inputs or missing outputs")
    for name, data in (("timing", counts), ("support", metrics), ("decomposition", effects),
                       ("pc1320", rank), ("crossings_or_ambiguous", details)):
        write_table(out/(name+".csv"), data)
    full = [x for x in counts if x["population"] == "total"]
    summary = dict(verified=True, source_files=inputs, arms=arms, contrasts=contrasts, animal_count=0,
                   recomputed_readouts=1058, recomputed_pairs=1426, timing_rows=len(counts),
                   support_rows=len(metrics), decomposition_rows=len(effects), crossing_or_tie_rows=len(details),
                   cases_with_candidate_ties=sum(bool(r["multiple_left"]+r["multiple_right"]) for r in full),
                   cases_with_net_ambiguity=sum(r["multiple_net"] > 0 for r in full),
                   simulations_executed=0, post_hoc=True, biological_validation=False)
    evidence = context(__file__, raw.__file__, win.__file__, Path(__file__).with_name("network_spike_support.py"),
                       BASE/"route_pairing_protocol.md")
    evidence.update(summary)
    evidence.update(pins={f.name: pin for f, pin in PINS.items()}, source_graph=raw.ARCHIVE_DIGEST,
                    scope="Archived GIDs and synthetic windows, no independent animal observations.")
    save(out/"receipt.json", evidence)
    index(out)
    print(summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    main(fresh(p.parse_args().output))
