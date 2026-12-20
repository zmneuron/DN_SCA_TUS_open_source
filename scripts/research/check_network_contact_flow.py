"""Reconstruct archived projection receipts and cross-read the independent emission ledger."""
import argparse
import csv
import json
import math
from pathlib import Path
import tarfile

import numpy as np

from dn_sca_tus.full_network.terminal import Projection
import network_projection_windows as flow
import network_rescore as audit
from network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from network_spike_support import require, validate_events, write_table

BASE = RESEARCH/"cycle_13"
SHORT = BASE/"route_native_01"
LATE = BASE/"route_delay_01"
GRID = BASE/"route_grid_01"
CHECK = BASE/"route_grid_check_01"
PEER = BASE/"route_delay_peer"
PINS = {SHORT:"b1d883f7cdfa6f583277694f8052cd9eca94d29e6a6aec1d0f8a82c1173c7278",
        LATE:"c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
        GRID:"117e1b92f28ce3595d7f71c428f927a06607e3148981531cc6ab5dcb25b3a5b4",
        CHECK:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9"}
CLOCKS = {"full":(0,21800), "prefix":(0,20000), "delayed":(20000,21800),
          "front":(20000,21205), "suffix":(21205,21800)}
CONTACT = {"source_spikes":"spikes", "generated":"generated", "prewindow_arrivals":"lag_in",
           "current_arrivals":"same_window", "pending":"lag_out", "at_start":"arrived_at_start",
           "at_stop":"lag_out_at_stop", "arrived":"arrived"}
PARTS = {"earlier_arrivals":"before", "carried_in":"lag_in", "generated_here":"same_window"}


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def peer():
    pack = PEER/"delay_ca8acbd4.tar.gz"
    require(hash_file(pack) == "e0be590c904a329a807985ebe98f982842a8537c2594c43b5d762492c82a0e48",
            "peer bundle")
    with tarfile.open(pack) as archive:
        for p in sorted((PEER/"output_01").glob("*")):
            require(archive.extractfile("output_01/"+p.name).read() == p.read_bytes(), "peer "+p.name)
    by_gid = {(r["arm"],r["window"],int(r["gid"])):r for r in read(PEER/"output_01/lat_by_gid.csv")}
    totals = {(r["arm"],r["window"]):r for r in read(PEER/"output_01/lat_summary.csv")}
    require(len(by_gid)==10125 and len(totals)==45, "peer coverage")
    return by_gid, totals


def relative(x, y):
    x, y = float(x), float(y)
    require(x >= 0 and y >= 0 and math.isfinite(x) and math.isfinite(y)
            and (x > 0) == (y > 0), f"zero status {x!r} {y!r}")
    d = abs(x-y)/y if y else 0.
    require(d <= 1.e-10, f"relative error {d} {x} {y}")
    return d


def areas_by_gid(e, outdegree, lag, h, a, b):
    """Independent geometric tail per source. Default tau=1 ms and unit contact weight."""
    times, gid = e.T
    keep = (outdegree[gid] > 0) & (times+lag < b)
    s, g = times[keep], gid[keep]
    t = s+lag
    z = np.longdouble(str(h))
    d = -np.expm1(-z)
    def cumulative(age):
        x = age.astype(np.longdouble)*z
        fac = np.exp(1-x)
        right = z*fac*(x+z/d)*np.exp(-z)/d
        exact = fac*(1+x)
        return np.column_stack((right,exact))
    contribution = cumulative(np.maximum(a-t,0))-cumulative(b-t)
    contribution *= outdegree[g,None]
    parts = {}
    for label, mask in (("earlier_arrivals",t<a), ("carried_in",(t>=a)&(s<=a)),
                        ("generated_here",s>a)):
        split = np.zeros((2576,2),dtype=np.longdouble)
        np.add.at(split, g[mask], contribution[mask])
        parts[label] = split
    return parts


def inspect(e, degrees, step, a, b, lat, m=None, owner=None, name=None, peer_data=None):
    events = e[e[:,0] <= b]
    lag = 3000//step
    fields = flow.contact_window(events,degrees,lag,a,b)
    parts = areas_by_gid(events,degrees,lag,step/1000,a,b)
    counts = {k:int(v[lat].sum()) for k,v in fields.items()}
    errors, peer_errors = [0.], [0.]
    if m is not None:
        require(m["schema"] == "projection-contact-flow/1" and not m["surrogate_delivery"],
                "not an MP receipt")
        for k in ("projecting_spikes","start_pending","generated","prewindow_arrivals","current_arrivals",
                  "arrived","pending","still_in_flight_from_before"):
            require(type(m[k]) is int and m[k] == counts[k], "contact balance "+k)
    metrics = {}
    for label, values in parts.items():
        for j, suffix in enumerate(("right","exact")):
            v = float(values[:,j].sum())
            metrics[PARTS[label]+"_"+suffix] = v
            if m is not None:
                errors.append(relative(m["mp_area"][label]["area_"+suffix+"_nS_ms"],v))
    if peer_data:
        by_gid, all_cells = peer_data
        rec = all_cells.pop((owner,name))
        require((a,b) == (int(rec["start_tick"]),int(rec["stop_tick"])), "peer time")
        for k, label in CONTACT.items():
            require(counts[k] == int(rec[label]), "aggregate count "+label)
        for k,y in metrics.items():
            peer_errors.append(relative(y,rec[k]))
        for gid in lat:
            row = by_gid.pop((owner,name,int(gid)))
            require(int(row["degree"]) == degrees[gid], "out-degree")
            for k, label in CONTACT.items():
                require(fields[k][gid] == int(row[label]), "GID count "+label)
            for label, array in parts.items():
                for j,suffix in enumerate(("right","exact")):
                    peer_errors.append(relative(array[gid,j],row[PARTS[label]+"_"+suffix]))
    return dict(**counts,**metrics,err_receipt=max(errors),err_peer=max(peer_errors))


def rebuild(path, degrees, lat):
    r = json.loads((path/"receipt.json").read_bytes())
    old = r["terminal_projection"]
    require(r["mode"] == "MP" and old["alpha_tau_ms"] == old["contact_peak_nS"] == 1.
            and r["animal_count"] == 0 and not r["biological_validation"], "scope")
    step = int(round(r["dt_ms"]*1000))
    start, stop = (int(round(x*1000/step)) for x in r["terminal_window_ms"])
    with np.load(path/"raw.npz",allow_pickle=False) as z:
        e = z["events"]
    validate_events(e,2576,stop,r["spike_sha256"])
    d = Projection("MP",step/1000,3000//step,1.,1.,old["initial_filter_Hz"],
                   old["rate_filter_tau_ms"],64,tuple(degrees.tolist()),old["projection_edge_sha256"])
    rebuilt = d.evaluate(e,start,stop,r["terminal_dose"],r["terminal_window"])
    added = {k:rebuilt[k].pop("contact_flow") for k in ("full","window")}
    require(rebuilt == old,"prior fields changed")
    require(json.dumps(rebuilt,sort_keys=True)==json.dumps(old,sort_keys=True), "prior type or numeric drift")
    return e, step, start, stop, added, r["numerics"]["membrane_solver"]


def main(out):
    files = {f.name:audit.verify_inputs(f,h) for f,h in PINS.items()}
    _, groups, links, _, _ = audit.read_graph()
    degrees = np.bincount(links[:,0], minlength=2576)
    lat = groups["Lat_E_L"]
    peers = peer()
    grid = {(x["solver"],int(x["step_us"]),x["arm"],x["window"]):x
            for x in read(CHECK/"projection.csv")}
    require(len(grid)==36,"grid input")
    rows, cross, receipts = [], [], {}
    for folder in (SHORT, LATE, GRID):
        for item in sorted(folder.glob("*/raw.npz")):
            tag = item.parent.name
            e, step, start, stop, flows, solver = rebuild(item.parent,degrees,lat)
            arm = tag.split("_",1)[-1] if folder != GRID else tag.rsplit("_",1)[-1]
            receipts[folder.name+"/"+tag] = flows
            for kind, a in (("full",0), ("window",start)):
                r = inspect(e,degrees,step,a,stop,lat,m=flows[kind])
                rows.append(dict(batch=folder.name,tag=tag,kind=kind,start=a,stop=stop,**r))
            if folder == LATE:
                for key, (a,b) in CLOCKS.items():
                    r = inspect(e,degrees,step,a,b,lat,owner=arm,name=key,peer_data=peers)
                    cross.append(dict(arm=arm,window=key,**r))
            if folder == GRID or (folder == LATE and arm in ("sham","direct","mf")):
                for key,a in (("full",2_000_000//step),("suffix",2_120_500//step)):
                    comp = grid.pop((solver,step,arm,key))
                    r = inspect(e,degrees,step,a,stop,lat)
                    for k in ("source_spikes","projecting_spikes","generated","arrived","start_pending",
                              "pending","at_start","at_stop","prewindow_arrivals","current_arrivals"):
                        require(r[k] == int(comp[k]),"grid counts "+k)
                    relative(math.fsum(r[k+"_right"] for k in PARTS.values()),comp["total_area_nS_ms"])
                    relative(r["before_right"],comp["earlier_area_nS_ms"])
            print(folder.name,tag,flush=True)
    require(len(rows)==72 and len(cross)==45 and not any(peers) and
            set(grid)=={("euler",s,"sham",w) for s in (25,50) for w in ("full","suffix")},
            "unread source rows")
    write_table(out/"reconstruction.csv",rows)
    write_table(out/"independent.csv",cross)
    save(out/"new_fields.json",receipts)
    summary = dict(passed=True,old_projections_unchanged=len(receipts),new_fields=len(rows),
                   independent_groups=len(cross),independent_source_rows=10125,grid_windows=32,
                   grid_native_unavailable=4,max_area_relative_error=max(r["err_receipt"] for r in rows),
                   peer_relative_error=max(r["err_peer"] for r in cross),mode="MP",
                   new_simulations=0,scope="Recalculated from archived events, not an independent experiment")
    save(out/"receipt.json",dict(context(__file__,flow.__file__,audit.__file__,BASE/"projection_flow_protocol.md",
         PEER/"SHA256SUMS"),**summary,files=files,pins={p.name:v for p,v in PINS.items()}))
    index(out)
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    main(fresh(p.parse_args().output))
