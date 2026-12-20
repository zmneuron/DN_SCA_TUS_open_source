"""Check peer tables including sample versus population SD, common GIDs and sign counts."""
from __future__ import annotations

import argparse
import csv
from functools import lru_cache
import math
from pathlib import Path

import numpy as np

from scripts.research import network_rescore as original
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_13"
MINE, PEER = BASE/"mf_grid_check_01", BASE/"mf_grid_peer"
LOCK = "fd3280f4464be066d167ad7b6a6033f8016f59d84d7c49cc272fff043314257c"
PEER_LOCK = "d3d230573403f3c726d64da1e9524c18984e2d673499b27a412a6d453601fe0e"


def rows(path):
    with path.open(newline="") as f:
        yield from csv.DictReader(f, delimiter="\t" if path.suffix==".tsv" else ",")


def idx(r):
    return f'{r["seed"]}_{r["solver"]}_{round(float(r["dt_ms"])*10000)}'


def indexed(path, key):
    d = {}
    for r in rows(path):
        k = key(r)
        require(k not in d, "duplicate " + str(k))
        d[k] = r
    return d


@lru_cache(maxsize=16)
def cell_data(setting, second):
    with np.load(MINE/f"{setting}_{second}.npz", allow_pickle=False) as z:
        return {k:z[k] for k in z.files}


def run(out):
    original.verify_inputs(MINE, LOCK)
    require(hash_file(PEER/"SHA256SUMS")==PEER_LOCK, "peer snapshot")
    manifest = {file:d for d,file in (s.split("  ") for s in (PEER/"SHA256SUMS").read_text().splitlines())}
    require({p.name:hash_file(p) for p in PEER.iterdir() if p.name!="SHA256SUMS"} == manifest, "peer files")
    _, groups, *_ = original.read_graph()
    high = 0.
    missing = compared = 0
    def compare(a, b):
        nonlocal high, missing, compared
        def absent(x):
            return x=="" or (isinstance(x,(float,np.floating)) and math.isnan(x))
        if absent(a) or absent(b):
            require(absent(a) and absent(b), "missing support")
            missing += 1
        else:
            delta = abs(float(a)-float(b))/max(1.,abs(float(a)))
            require(delta <= 1e-10, "metric difference")
            high = max(high, delta)
            compared += 1
    effects = indexed(MINE/"effects.csv", lambda r:(idx(r),int(r["start_ms"])//1000,r["population"]))
    windows = indexed(MINE/"population_windows.csv",
                      lambda r:(idx(r),int(r["start_ms"])//1000,r["population"],r["state"]))
    require(len(effects)==352 and len(windows)==1408, "expected eight complete settings")
    for r in rows(PEER/"cell_summary.tsv"):
        setting, second, group, state = r["setting"], int(r["window"]), r["pop"], r["bits"]
        a = windows.pop((setting,second,group,state))
        require([a[k] for k in ("n","spikes","n_zero","n_cv_cv2")] ==
                [r[k] for k in ("n_all","spikes","silent","n_3plus")], "group eligibility")
        for k,l in (("isi_cv","cv_sample"),("cv2","cv2"),("mean_Hz","Hz")):
            compare(a[k],r[l])
    require(not windows, "unmatched groups")
    expected = {(s,t,p,state,int(gid)) for s,t,p in effects if p in ("PC_L","Lat_E_L")
                for state in ("1110","1010","1101","1001") for gid in groups[p]}
    n = len(expected)
    require(n==37440, "GID denominator")
    for r in rows(PEER/"by_gid_pc_lat.tsv"):
        s, t, p, state, gid = r["setting"], int(r["window"]), r["pop"], r["bits"], int(r["gid"])
        expected.remove((s,t,p,state,gid))
        arrays = cell_data(s,t)
        j = arrays["states"].tolist().index(state)
        counts = arrays["counts"][:,gid]
        require(counts[j]==int(r["spikes"]) and (counts.min()>=3)==int(r["four"]), "cell spike count")
        compare(arrays["isi_cv"][j,gid],r["cv_sample"])
        compare(arrays["cv2"][j,gid],r["cv2"])
    require(not expected, "missing cell records")
    remaining = {(s,t,p,d) for s,t,p in effects for d in ("E","I")}
    matched = []
    for r in rows(PEER/"matched.tsv"):
        k = r["setting"], int(r["window"]), r["pop"]
        state = r["direction"]
        remaining.remove((*k,state))
        a = effects[k]
        require(a[state+"_spikes"]==r["delta"] and a[state+"_n"]==r["n_pair"]
                and a[state+"_sha256"]==r["pair_gid_sha"] and a["four_n"]==r["n_four"]
                and a["four_sha256"]==r["four_gid_sha"], "paired GID or count")
        for field in ("pair","four"):
            for prop,key in (("isi_cv","cv_sample"),("cv2","cv2")):
                compare(a[state+"_"+field+"_"+prop],r[field+"_"+key])
        arrays = cell_data(*k[:2])
        c0,c1 = (arrays["counts"][arrays["states"].tolist().index(r[x]),groups[k[-1]]] for x in ("on","off"))
        gap = c0-c1
        counts = [int(test.sum()) for test in (gap>0,gap==0,gap<0)]
        require(counts == [int(r[f]) for f in ("up","flat","down")] and int(gap.sum())==int(r["delta"])
                and sum(counts)==len(groups[k[-1]]), "direction")
        matched.append(dict(setting=k[0], second=k[1], population=k[-1], route=state, n=len(gap),
                            up=counts[0], flat=counts[1], down=counts[2], delta=int(gap.sum())))
    require(not remaining, "incomplete contrasts")
    controls = indexed(MINE/"controls.csv", lambda r:(idx(r),r["population"],r["state"]))
    ctrl = indexed(PEER/"controls.tsv", lambda r:(r["setting"],r["pop"],r["arm_a"],r["arm_b"]))
    require(len(ctrl)==240, "missing historical comparisons")
    for c in ctrl.values():
        require(c["exact"]=="True" and c["sha_a"]==c["sha_b"], "control changed")
        for side in "ab":
            rec = controls[c["setting"],c["pop"],c["arm_"+side]]
            require(rec["sha256"] == c["sha_"+side] and rec["n"]==c["events_"+side], "control count")
    by_port = indexed(PEER/"ports.tsv",lambda r:(r["setting"],r["bits"],r["pop"]))
    afferents = list(rows(MINE/"afferents.csv"))
    totals = {}
    for a in afferents:
        totals.setdefault((idx(a),a["state"],a["receptor"].lower()),[]).append(a)
    require(len(afferents)==160 and len(totals)==64, "wrong path rows")
    for (s,b,port),sources in totals.items():
        checks = by_port[s,b,"PC_L"]
        require(sum(int(r["contacts"]) for r in sources)==float(checks[port+"_contacts"]), "contacts")
        compare(math.fsum(float(r["sum_peaks_nS"]) for r in sources),checks[port+"_peak_nS"])
    write_table(out/"direction.csv", matched)
    receipt = dict(context(__file__, original.__file__, PEER/"SHA256SUMS", MINE/"sha256.json", BASE/"mf_compare.md"),
        controls=len(ctrl), paired_effects=len(matched), windows=1408, pc_lat_cell_windows=n, pc_ports=len(totals),
        numeric_differences_compared=compared, max_scaled_error=high, paired_unavailable=missing,
        checks_passed=True, simulations_executed=0, cv_ddof=1, experimental_validation=False)
    save(out/"receipt.json", receipt)
    index(out)
    print("matched",len(matched),"cells",n,"paired missing",missing,"numeric",compared,"max scaled error",high)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    run(fresh(p.parse_args().output))
