"""Reconcile independent tabular IO signatures and matrix calculations against frozen events."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb, expm1, fsum, prod
from pathlib import Path

import numpy as np

from scripts.research import infer_network_io_sources as inputs
from scripts.research import network_rescore as archive
from scripts.research.network_artifacts import context, fresh, hash_file, index, save, RESEARCH
from scripts.research.network_spike_support import gid_digest, require, validate_events, write_table

BASE = RESEARCH/"cycle_13"
PEER = BASE/"io_degree_peer"
LOCKS = dict(io_switch_01="d25b12a8607b5b7409acfbbfebff0ddeb916fcd1586ad3162eb592ee8e81c131",
             io_bridge_01="1fd3100168ffbeb95519613ff52b3d6865a6debf6fa89da9d818750612c7d1b0",
             io_other_01="d8f94a08f25dc31ce5bc7125573d41cf827f0d1b14009a141f8e79bf0ad9f8b2",
             io_score_01="0b3339e6f3b6650d2a34b85ed2236175be78d83d2c7dba2bcb8ca8b8ce340234",
             io_transfer_01="f4fc56fbdc63c70aaf949d5a0787d681b230c8766014a850abf46cd2d4cd0075")
PEER_HASH = "a8dfce67844314e1aabfe0609fcdfca1832e009245084855a47b7cb429894ca4"
PC, IO = 1222, 1956
A, B = 1967, 2025
P, Q = 1222, 1224
SOURCES = range(IO, IO+112)


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t" if path.suffix == ".tsv" else ","))


def one_per(rows, key):
    result = {key(row): row for row in rows}
    require(len(result) == len(rows), "duplicate row")
    return result


def inputs_verified():
    digest = PEER/"SHA256SUMS"
    require(hash_file(digest) == PEER_HASH, "peer fingerprint")
    expected = {name: code for code, name in (line.split("  ") for line in digest.read_text().splitlines())}
    require({p.name: hash_file(p) for p in PEER.iterdir() if p != digest} == expected, "peer archive")
    files = {name: archive.verify_inputs(BASE/name, lock) for name, lock in LOCKS.items()}
    for folder, lock in inputs.LOCKS.items():
        files[str(folder.relative_to(RESEARCH))] = archive.verify_inputs(folder, lock)
    return dict(files, io_degree_peer=len(expected))


def check_graph(edges, other, example, peer):
    require(edges.shape == other.shape == (70876, 5), "edge dimensions")
    require(np.count_nonzero(edges != other) == 2, "must change two targets")
    for col in range(2):
        require(np.array_equal(np.bincount(edges[:, col]), np.bincount(other[:, col])), "degree changed")
    for data, prefix, key in ((edges, "original", "topology_sha256"),
                              (other, "alternative", "swapped_topology_sha256")):
        require(sha256(data.tobytes()).hexdigest() == example[prefix+"_edge_array_sha256"], prefix+" bytes")
        require(gid_digest(data[:, [0, 1, 2, 4]]) == peer[key], key)
    require(peer["topology_sha256"] != peer["swapped_topology_sha256"], "changed topology undetected")


def altered_edges(edges):
    altered = edges.copy()
    for source, old, new in ((A, P, Q), (B, Q, P)):
        match = ((edges[:, 2] == 6) & (edges[:, 0] == source) & (edges[:, 1] == old))
        require(match.sum() == 1, "witness not registered")
        altered[match, 1] = new
    return altered


def released(ticks, h):
    """Lost rather than available fraction. No release on the first spike."""
    if not ticks:
        return {}
    lag = round(4/h)
    result = {ticks[0]+lag: 0.}
    depleted = 1.
    for last, tick in zip(ticks, ticks[1:]):
        restored = -expm1(-h*(tick-last)/100.)
        available = (1.-depleted) + depleted*restored
        result[tick+lag] = 27*available
        depleted = 1. - .1*available
    return result


def scaled(value, ref):
    diff = abs(float(value)-ref)/max(1., abs(ref))
    require(diff <= 1e-10, "peak or sum outside tolerance")
    return diff


def compare_bins(rows, expected):
    bins = one_per(rows, lambda r: (r["run"], int(r["pc"]), int(r["arrival_tick"])))
    require(bins.keys() == expected.keys(), "unpaired, missing or extra delivery")
    worst = 0.
    for key, (old, new, h, left) in expected.items():
        row = bins[key]
        tick = key[-1]
        require(float(row["dt_ms"]) == h and float(row["arrival_ms"]) == round(h*tick, 6)
                and int(row["in_recorded_port_window"]) == int(tick >= left), "wrong clock or window")
        worst = max(worst, scaled(row["original_nS"], old), scaled(row["swapped_nS"], new),
                    scaled(row["delta_nS"], new-old))
    return worst


def verify_pair(r, i, j, owners, spike, full, consumed, quiet, alt, positive):
    a, b = int(owners[i]), int(owners[j])
    require([int(r[k]) for k in ("pc_a", "pc_b", "io_a", "io_b")] ==
            [PC+i, PC+j, a, b], "pair identity")
    same = a == b
    sufficient = not same and quiet[a] and quiet[b]
    spike_eq = spike[a] == spike[b]
    full_eq = full[a] == full[b]
    used_eq = consumed[a] == consumed[b]
    actual = [int(r[k]) for k in ("distinct", "spikes_equal", "emissions_equal",
                                  "consumed_equal", "sufficient_rule")]
    require(actual == [not same, spike_eq, full_eq, used_eq, sufficient], "pair classification flags")
    require(alt[i, j] == alt[j, i] == sufficient and
            positive[i, j] == positive[j, i] == (not same and full_eq), "matrix certificate")
    if same:
        label = "same_source_no_change"
    elif sufficient:
        n = int(any(spike[a])) + int(any(spike[b]))
        label = ("both_silent", "one_silent", "both_spiked")[n]
    elif full_eq:
        label = "equal_nonempty_emissions"
    elif used_eq:
        label = "equal_only_before_stop"
    else:
        label = "different_deliveries"
    require(label == r["classification"], "unexpected peer class")
    return label


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError as exc:
        return str(exc)
    raise ValueError("fault not detected")

def window_counts(row, prefix, x, y, lo, hi, h):
    xa = {tick: w for tick, w in x.items() if lo <= tick < hi}
    ya = {tick: w for tick, w in y.items() if lo <= tick < hi}
    ticks = sorted(t for t in xa.keys() | ya.keys() if xa.get(t) != ya.get(t))
    require([int(row[prefix+"_"+k]) for k in ("n_a", "n_b", "diff_ticks", "diff_pc_ticks")] ==
            [len(xa), len(ya), len(ticks), len(ticks)*2], "witness count")
    require(row[prefix+"_first_tick"] == (str(ticks[0]) if ticks else ""), "first changed tick")
    if ticks:
        require(float(row[prefix+"_first_ms"]) == round(h*ticks[0], 6), "first ms")
    scaled(row[prefix+"_L1_nS"], 2*fsum(abs(xa.get(t, 0)-ya.get(t, 0)) for t in ticks))
    for side, times in (("a", xa), ("b", ya)):
        scaled(row[prefix+"_sums_"+side+"_nS"], fsum(times.values()))
    return ticks


def run(out):
    pins = inputs_verified()
    score = BASE/"io_score_01"
    report = json.loads((PEER/"summary.json").read_text())
    detail = report["mf"]
    example = json.loads((score/"receipt.json").read_text())["example"]
    with np.load(inputs.GRAPH/"backend.npz", allow_pickle=False) as snap:
        edges = snap["edges"]
    check_graph(edges, altered_edges(edges), example, detail)
    raw = edges[edges[:, 2] == 6]
    require(np.array_equal(np.sort(raw[:, 1]), np.arange(PC, PC+360)), "one source per target")
    owners = raw[np.argsort(raw[:, 1]), 0]
    degree = Counter(owners.tolist())
    with np.load(score/"swap_sets.npz", allow_pickle=False) as z:
        require(np.array_equal(z["sources"]+IO, owners), "inconsistent sources")
        alt, positive, accepted = z["swap_inactive"], z["swap_full_history"], z["swap_accepted"]
    primary = one_per([*table(score/"witness.csv"), *table(BASE/"io_transfer_01/witness.csv")],
                      lambda row: row["case"])
    def by_run(name):
        return one_per(table(PEER/name), lambda r: r["run"])
    witness, records = by_run("witness.tsv"), by_run("archives.tsv")
    all_counts = one_per(table(PEER/"source_counts.tsv"), lambda r: (r["run"], int(r["io"])))
    emissions = one_per(table(PEER/"all_io_emissions.tsv"),
                        lambda r: (r["run"], int(r["io"]), int(r["emit_tick"])))
    require(len(primary) == len(witness) == len(records) == 52 and records.keys() == witness.keys(), "batch")
    by_spike, by_release, by_delivery = (defaultdict(list) for _ in range(3))
    changed, rows = {}, []
    pending, n_io, worst = 0, 0, 0.
    for stage in ("switch", "bridge", "other"):
        with np.load(BASE/("io_"+stage+"_01")/"sets.npz", allow_pickle=False) as z:
            names = z["case_names"].tolist()
            arrivals, calls, recorded, nuisance = (z[name] for name in
                ("io_observations", "io_spike_counts", "measured", "non_io_totals"))
        for slug, _, _, _, path in inputs.archives(stage):
            name = str(path.relative_to(RESEARCH))
            evidence, record, check = witness[name], records[name], primary.pop(slug)
            ix = names.index(slug)
            h, start, stop = float(record["dt_ms"]), int(record["observe_start"]), int(record["stop"])
            require(h in {.1, .05, .025} and int(record["delay_ticks"])*h == 4 and
                    (start*h, stop*h) == ((2000, 5000) if stage == "other" else (1000, 2000)),
                    "clock or terminal window")
            with np.load(path, allow_pickle=False) as original:
                events = original["events"]
                obs = original["arrivals"][0, PC:PC+360, 0]
            validate_events(events, 2576, stop, record["spike_sha256"])
            require(np.array_equal(obs, recorded[ix]) and record["topology_sha256"] == detail["topology_sha256"],
                    "receivers or topology changed")
            sources = defaultdict(list)
            for tick, g in events[(events[:, 1] >= IO) & (events[:, 1] < IO+112)].tolist():
                sources[g].append(tick)
            release, observed = {}, []
            n_this = 0
            for j, g in enumerate(SOURCES):
                train = sources[g]
                n_this += len(train)
                all_spikes = released(train, h)
                pos = {v: w for v, w in all_spikes.items() if w > 0}
                release[g] = stream = {v: w for v, w in pos.items() if v < stop}
                count = all_counts.pop((name, g))
                require([int(count[s]) for s in ("outdegree", "spikes", "potential_positive_emissions",
                        "potential_positive_consumed", "positive_pending_on_edges")] ==
                        [degree[g], len(train), len(pos), len(stream), degree[g]*(len(pos)-len(stream))]
                        and len(train) == calls[ix, j] and len(pos) == max(0, len(train)-1), "source count")
                pending += degree[g]*(len(pos)-len(stream))
                for tick, (arrive, strength) in zip(train, all_spikes.items(), strict=True):
                    event = emissions.pop((name, g, tick))
                    require([int(event[k]) for k in ("arrival_tick", "potential_positive", "actual_positive_contacts",
                             "before_stop", "observed")] == [arrive, strength > 0, (strength > 0)*degree[g],
                             arrive < stop, start <= arrive < stop], "emission timing")
                    worst = max(worst, scaled(event["potential_per_edge_peak_nS"], strength))
                amps = [w for v, w in stream.items() if v >= start]
                require(arrivals[ix, j, 0, 0] == len(amps), "observer count")
                worst = max(worst, scaled(arrivals[ix, j, 0, 1], fsum(amps)))
                observed.append((len(amps), fsum(amps)))
                if stage == "switch":
                    by_spike[g].append(tuple(train))
                    by_release[g].append(tuple(pos.items()))
                    by_delivery[g].append(tuple(stream.items()))
            expected = np.array(observed)[owners-IO] + nuisance[ix]
            require(np.array_equal(expected[:, 0], obs[:, 0]), "total excitatory contact count")
            diff = max(scaled(x, y) for x, y in zip(expected[:, 1], obs[:, 1], strict=True))
            require(n_this == int(record["io_spikes"]), "IO count")
            n_io += n_this
            x, y = release[A], release[B]
            require([int(evidence[k]) for k in ("io_a", "io_b", "pc_a", "pc_b")] == [A, B, P, Q],
                    "fixed witness")
            for side, g in (("a", A), ("b", B)):
                require(evidence[side+"_spike_ticks"] == ",".join(map(str, sources[g])) and
                        int(check["source_"+side+"_spikes"]) == len(sources[g]) and
                        int(check["positive_arrivals_"+side]) == len(release[g]), "wrong witness stream")
            first = window_counts(evidence, "full", x, y, 0, stop, h)
            early = window_counts(evidence, "before_2s", x, y, 0, round(2000/h), h)
            window = window_counts(evidence, "observed", x, y, start, stop, h)
            require(check["first_arrival_difference_tick"] == (str(first[0]) if first else "") and
                    int(check["unequal_arrival_ticks"]) == len(first), "witness primary")
            for tick in first:
                old, new = x.get(tick, 0.), y.get(tick, 0.)
                changed[name, P, tick] = old, new, h, start
                changed[name, Q, tick] = new, old, h, start
            rows.append(dict(case=slug, stage=stage, dt_ms=h, io_spikes=n_this, max_scaled_port_error=diff,
                             full=len(first), before_2s=len(early), observed=len(window),
                             first_ms=round(first[0]*h, 6) if first else None))
    require(not primary and not emissions and not all_counts and len(rows) == 52, "excess cases")
    bins = table(PEER/"witness_changed_bins.tsv")
    drift = compare_bins(bins, changed)
    quiet = {s: not any(by_release[s]) for s in SOURCES}
    rows2 = table(PEER/"pairs.tsv")
    args = (owners, by_spike, by_release, by_delivery, quiet, alt, positive)
    classes = Counter(verify_pair(r, i, j, *args) for r, (i, j) in
                      zip(rows2, combinations(range(360), 2), strict=True))
    require(classes == detail["classes"] and not (alt & ~accepted).any(), "enumeration")
    remaining = sum(degree[x] for x in SOURCES if quiet[x])
    # Count labeled targets for each successive source without factorials.
    cells = remaining
    slots = []
    for s in SOURCES:
        if quiet[s]:
            slots.append(comb(remaining, degree[s]))
            remaining -= degree[s]
    require(str(prod(slots)) == detail["distinct_assignments_including_original"] and cells == detail["quiet_pcs"],
            "different reorder count")
    defects = dict(
        label=reject(verify_pair, dict(rows2[0], io_a=str(B)), 0, 1, *args),
        missing=reject(compare_bins, bins[1:], changed),
        duplicate=reject(compare_bins, [*bins, bins[0]], changed),
        peak=reject(compare_bins, [dict(bins[0], swapped_nS="42.1"), *bins[1:]], changed),
        tick=reject(compare_bins, [dict(bins[0], arrival_tick=str(int(bins[0]["arrival_tick"])+1)),
                                   *bins[1:]], changed),
        unchanged=reject(check_graph, edges, edges.copy(), example, detail))
    write_table(out/"windows.csv", rows)
    result = dict(context(__file__, inputs.__file__, archive.__file__, BASE/"io_cross_protocol.md"),
                  peers_sha256=PEER_HASH, locks=LOCKS, inputs_verified=pins,
                  paired_rows=len(rows2), classes=classes, cases=len(rows), target_windows=360*len(rows),
                  input_source_windows=112*len(rows), source_spikes=n_io, max_scaled_peak_error=worst,
                  all_pending_positive_contacts=pending, changed_target_ticks=len(changed),
                  max_scaled_target_delta_error=drift, max_scaled_port_error=max(r["max_scaled_port_error"] for r in rows),
                  compatible_assignments_including_original=str(prod(slots)), failures_injected_and_rejected=defects,
                  graph_changed=True, observed_same_physical_preparation=None, simulations_executed=0,
                  historical_source_discrepancies=report["checks"]["source_hash_disagreements"],
                  measured_against_archived_other_afferents=True, area_recomputed=False,
                  whole_network_counterfactual_executed=False, independent_experimental_replication=False)
    save(out/"receipt.json", result)
    index(out)
    print("PC pairs", len(rows2), dict(classes), "over 24 short records")
    print(n_io, "IO spikes;", 360*len(rows), "targets;", pending, "pending positive contacts")
    print(len(changed), "witness target ticks;", len(defects), "defects rejected")
    print("max scaled differences", worst, drift, result["max_scaled_port_error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    run(fresh(parser.parse_args().output))
