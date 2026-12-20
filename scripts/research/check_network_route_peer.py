"""Reconcile two independently implemented readers of a fixed 14-run archive."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tarfile

from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import require

BASE = RESEARCH/"cycle_13"
PEER = BASE/"route_native_peer"
PIN = "062564c83d7b722f44ac7344b9873d5525e396c9"
EVIDENCE = {"route_pair_01": "dee75d137f728fb1d4c28161e9f8f82b35c1becf818083e702ec4d87704839ee",
            "route_check_01": "660161b9804785e6be6ad5a941b4d5ed5534449a2f5c2bf52191f3dab6a979a5",
            "route_onset_01": "2e76c52d085281eecf2f15dd83786f04b3a037c16355add414420a33f5407863"}


def read(folder, name):
    with (folder/(name+".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def mapping(folder, name, keys):
    data = read(folder, name)
    rows = {tuple(r[k] for k in keys.split()): r for r in data}
    require(len(data) == len(rows), "duplicate peer rows")
    return rows


def source_check():
    package = PEER/"route_062564c8.tar.gz"
    require(sha256(package.read_bytes()).hexdigest() ==
            "a12214622d705be02eee0d3f325cbcf3dde2142b6e0289020d772bfacbc5a8d1", "peer package")
    manifest = (PEER/"SHA256SUMS").read_bytes()
    require(sha256(manifest).hexdigest() ==
            "561f1f055b017009688f1fe626b0c363928df0ce9009e0bfb2b054662b6f2d10", "peer index")
    items = {k.removeprefix("./"): h for h, k in
             (x.split("  ") for x in manifest.decode().splitlines())}
    items["SHA256SUMS"] = sha256(manifest).hexdigest()
    with tarfile.open(package) as f:
        require(set(f.getnames()) == set(items) and len(f.getmembers()) == len(items), "coverage")
        for name, h in items.items():
            item = f.getmember(name)
            require(item.isfile() and sha256(f.extractfile(item).read()).hexdigest() == h, name)
            if name.startswith("result_02/") or (PEER/name).is_file():
                require(sha256((PEER/name).read_bytes()).hexdigest() == h, name)
    sources = read(PEER/"result_02", "files")
    for r in sources:
        b = subprocess.check_output(["git", "show", PIN+":"+r["path"]], cwd=ROOT)
        require(len(b) == int(r["bytes"]) and sha256(b).hexdigest() == r["sha256"], r["path"])
    return len(items), len(sources)


def main(out):
    for folder, pin in EVIDENCE.items():
        verify_inputs(BASE/folder, pin)
    members, sources = source_check()
    peer = PEER/"result_02"
    single = mapping(peer, "counts", "record window group")
    pairs = mapping(peer, "event_pairs", "left right window group")
    interactions = mapping(peer, "interaction", "window group")
    label = {"full": "full", "suffix": "window"}
    length = len(single)
    for r in read(BASE/"route_onset_01", "readout"):
        if int(r["prefix_ms"]):
            continue
        step = int(r["step_us"])
        other = single.pop((f"{step:03d}_"+r["arm"], label[r["window"]], r["population"]))
        require((other["N"], other["active"], other["spikes"]) == (r["cells"], r["active"], r["spikes"])
                and int(other["silent"]) == int(r["cells"])-int(r["active"]), "counts")
        for kind in ("first", "last"):
            tick = r[kind+"_tick"]
            value = other[kind+"_ms"]
            require((not tick and not value) or
                    (tick and value and abs(float(value)*1000-int(tick)*step) <= 1.e-8), "times")
    require(length == 644 and not single, "arm coverage")
    keys = set()
    order_changes = set()
    numeric = 0
    for r in read(BASE/"route_pair_01", "timing"):
        if int(r["prefix_ms"]):
            continue
        step = f"{int(r['step_us']):03d}_"
        a, b = step+r["left"], step+r["right"]
        for w, field in (("full", "unmatched"), ("window", "unmatched_suffix_only")):
            key = (a, b, w, r["population"])
            reverse = (b, a, *key[2:])
            sign = 1 if key in pairs else -1
            chosen = key if sign == 1 else reverse
            other = pairs[chosen]
            keys.add(chosen)
            if sign < 0:
                order_changes.add(chosen)
            k = {"0": "symmetric_difference", "100": "unmatched_0p1ms",
                 "500": "unmatched_0p5ms"}[r["tolerance_us"]]
            require(int(r[field]) == int(other[k]), "matching difference "+str(chosen))
            numeric += 1
            if int(r["tolerance_us"]) == 0:
                delta = r["delta" if w == "full" else "suffix_delta"]
                changed = r["differing" if w == "full" else "differing_suffix_only"]
                require(int(delta) == sign*int(other["delta"]) and changed == other["changed_gids"]
                        and r["cells"] == other["N"], "signed count comparison")
    # The original native table also includes a pure label swap. It is absent
    # from the two-history table. Do not silently reduce the 18-contrast check.
    additional = 0
    native_keys = set()
    for r in read(BASE/"route_check_01", "paired"):
        stem = f"{int(r['step_us']):03d}_"
        a, b = stem+r["left"], stem+r["right"]
        key = (a, b, label[r["window"]], r["population"])
        rev = key not in pairs
        chosen = (b, a, *key[2:]) if rev else key
        other = pairs[chosen]
        native_keys.add(chosen)
        require(other["left_spikes"] == r["right_events" if rev else "left_events"] and
                other["right_spikes"] == r["left_events" if rev else "right_events"] and
                int(other["delta"]) == (-1 if rev else 1)*int(r["right_minus_left"]) and
                other["changed_gids"] == r["changed_trains"] and
                other["symmetric_difference"] == r["symmetric_difference"], "native counts")
        if chosen not in keys:
            require((a, b) == ("100_io", "100_io_label") and
                    all(int(other[k]) == 0 for k in
                        ("symmetric_difference", "unmatched_0p1ms", "unmatched_0p5ms")),
                    "expected identical label control at every tolerance")
            keys.add(chosen)
            numeric += 3
            additional += 1
    require(native_keys == keys and additional == 46 and len(keys) == 828 and numeric == 2484,
            "comparison coverage")
    for r in read(BASE/"route_check_01", "interactions"):
        other = interactions.pop((label[r["window"]], r["population"]))
        require(r["io_change"] == other["IO_high_low"] and r["cfa_change"] == other["CFA_high_low"]
                and int(r["cfa_minus_io"]) == -int(other["interaction"]), "interaction orientation")
    require(not interactions, "missing interaction")
    cutoff = [r for r in read(peer, "cutoff_sensitivity") if r["registered"] == "True"]
    rank = read(BASE/"route_pair_01", "pc1320")
    for row in cutoff:
        step = Decimal(row["grid_ms"])*1000
        expected = [[g, i, a*1000, b*1000] for g, i, a, b in
                    json.loads(row["crossing_gid_order_A_ms_B_ms"], parse_float=Decimal)]
        actual = [[int(r[k]) for k in ("gid", "ordinal", "left_us", "right_us")]
                  for r in rank if int(r["step_us"]) == step and r["prefix_ms"] == "0"
                  and r["late_left"] != r["late_right"]]
        require(actual == expected, "crossing evidence")
    require(len(cutoff) == 3, "incomplete cutoff test")
    result = dict(verified=True, peer_git=PIN, peer_files=members, peer_sources=sources,
                  readout_rows=length, same_pair_rows=len(keys), reversed_pairs=len(order_changes),
                  unmatched_counts_checked=numeric, additional_label_rows=additional, interactions_normalized=46,
                  convention="(CFA high - low) minus (IO high - low), negative of peer report",
                  registered_cutoffs=len(cutoff), simulations_executed=0, new_biological_data=False,
                  scope="Independent algorithms on shared synthetic records")
    save(out/"receipt.json", {**context(__file__, PEER/"SHA256SUMS", *(BASE/k/"sha256.json" for k in EVIDENCE)),
                            **result})
    index(out)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    main(fresh(parser.parse_args().output))
