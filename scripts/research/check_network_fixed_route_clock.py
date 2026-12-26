"""Reconstruct fixed-bin EX calls, paired event changes and denominators offline."""
import argparse
import csv
from fractions import Fraction
from hashlib import sha256
import itertools
from pathlib import Path
import struct

import numpy as np

import check_network_contact_flow as flow
import check_network_route_grid as grid
import network_rescore as rescore
from network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from network_spike_support import gid_digest, require, score_window, validate_events, write_table

BASE = RESEARCH/"cycle_13"
RUNS = BASE/"fixed_clock_01"
TABLE = BASE/"route_grid_check_01"
PINS = {**grid.LOCK,
        TABLE:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
        RUNS:"0b7230ea8261858466fb1e5fe78a58d4720ea3837ca8152e0bb344a2ec6238ac"}
read = grid.source.read
CELLS = 2576
LAT = grid.LAT
PAIRS = tuple(itertools.product(grid.METHODS, grid.STEPS))
ACTIVE = ("direct", "mf")
LABELS = ("neural", "fixed100")


def csv_records(name):
    with (TABLE/(name+".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def check_configuration():
    batch, design = read(RUNS/"receipt.json"), read(RUNS/"design.json")
    require(batch["unchanged"] and batch["collection_passed"] and batch["new_complete"] == 8
            and batch["existing"] == 10 and batch["historical_only"] == 2
            and batch["source_sha256"] == design["source_sha256"], "collection status")
    require((design["gate"], design["seed"], design["exchange_ms"], design["event_step_ms"],
             design["prefix_ms"], design["stop_ms"], design["mode"]) ==
            ("A", 20261219, .5, .1, 2000., 2180., "MP"), "experiment changed")
    for path, digest in design["source_sha256"].items():
        require(hash_file(ROOT/path) == digest, "collection sources changed: "+path)
    sources = csv_records("sources")
    old = {(r["solver"], int(r["step_us"]), r["arm"]): r for r in sources}
    rows = {(r["solver"], r["step_us"], r["arm"]): r for r in design["arms"]}
    keys = list(itertools.product(grid.METHODS, grid.STEPS, grid.ARMS))
    require(len(sources) == len(design["arms"]) == 18 and set(old) == set(rows) == set(keys), "design")
    for key in keys:
        solver, us, arm = key
        row = rows[key]
        require(row["reference"] == old[key]["path"] and row["coarse"] == old[solver,100,arm]["path"]
                and row["tag"] == f"{solver}_{us:03d}_{arm}"
                and row["simulate"] == (arm in ACTIVE and us != 100)
                and row["historical_only"] == (solver == "euler" and us != 100 and arm == "sham")
                and row["pre_sha256"] == old[key]["pre_sha256"] == row["sham_pre_sha256"], "pairing")
    return rows, old, batch


def check_drive(rec, raw, us, arm, groups, taus):
    """One reference clock in integer microseconds, including shared coarse records."""
    route, target, _, _ = grid.source.ARMS[arm]
    ids = np.array(groups[target], dtype="<i4")
    n = len(ids)
    times = np.r_[2020100:2080001:100, 2100100:2160001:100].astype(np.int64)
    ticks = times//us
    total = len(times)*n
    gate = rec["exposure_delivery"]
    ex = gate["exposure"]
    require(len(times) == 1200 and n == (225 if arm == "direct" else 100)
            and np.array_equal(times, ticks*us) and sum(times >= 2120500) == 396, "clock coverage")
    require(rec["condition"] == "D_TUS" and rec["tus_route"] == gate["route"] == ex["route"] == route
            and gate["target_population"] == ex["target_population"] == target
            and gate["native_queue_verified"] and gate["native_injection_count"] == total
            and gate["scheduled_target_count"] == n and not gate["pending_events_per_cell"]
            and not gate["pressure_calibrated"] and not gate["carrier_resolved"]
            and not gate["biological_validation"] and rec["waveform_drive"] is None, "scope")
    require((ex["pulse_repetition_hz"], ex["duty_cycle"], ex["carrier_frequency_khz"], ex["onset_ms"],
             ex["stop_ms"], gate["on_ms"], gate["continuous_time_centroid_ms"], gate["gate_onsets"]) ==
            (12.5, .75, 480., 2020., 2160., 120., 2090., 2), "synthetic pulses")
    require(gate["first_arrival_tick"] == ticks[0] and gate["last_arrival_tick"] == ticks[-1]
            and gate["scheduled_events_per_cell"] == 1200, "first/last arrival")
    require(all(raw[k].shape == (total,) for k in
                ("call_tick","call_peak","call_serial","call_gid","call_port")), "injection shape")
    require(np.array_equal(raw["call_serial"], np.arange(1,total+1))
            and not raw["call_port"].any() and np.array_equal(raw["call_gid"], np.tile(ids,len(ticks)))
            and np.array_equal(raw["call_tick"], np.repeat(ticks,n))
            and np.all(raw["call_peak"] == .001), "nonidentical native command")
    physical = sha256(b"physical-ex-events/1\0"+struct.pack("<iQ",0,n)+ids.tobytes())
    clock = sha256()
    for arrival, tick in zip(times.tolist(), ticks.tolist()):
        t = Fraction(arrival, 1000)
        physical.update(f"{t.numerator}/{t.denominator}\n".encode("ascii"))
        physical.update(struct.pack("<d", .001))
        clock.update(struct.pack("<qd", tick, .001))
    spatial = sha256(struct.pack("<dq", us/1000, n)+ids.tobytes()+clock.digest())
    require(gate["tick_peak_sha256"] == clock.hexdigest()
            and gate["scheduled_spatial_tick_peak_sha256"] == spatial.hexdigest(), "grid digests")
    if us < 100:
        require(gate["event_clock"] == dict(schema="physical-ex-events/1", mode="explicit", step_ms=.1,
                neural_steps_per_bin=100//us, physical_event_sha256=physical.hexdigest()), "physical digest")
    centroid = float(times.mean()/1000)
    grid.source.near(gate["scheduled_peak_centroid_ms"], centroid, "centroid")
    grid.source.near(gate["scheduled_peak_sum_nS_per_cell"], 1.2, "peak sum")
    vector = np.zeros(180000//us)
    offset = 2000000//us
    vector[ticks-offset] = .001
    future = raw["delivered"].copy()
    future[1,ids,0,3] -= offset
    state = grid.source.inspect_ex(us, arm, ids, vector, taus[target], future, raw["arrivals"])
    require(state["window_bins"] == 396 and state["all_calls"] == total, "observation counts")
    return dict(physical_sha256=physical.hexdigest(), first_us=int(times[0]), last_us=int(times[-1]),
                mean_ms=centroid, window_peak_per_gid_nS=.396, **state)


def load_events(graph):
    rows, old, batch = check_configuration()
    ident, groups, links, taus, masks = graph
    degrees = np.bincount(links[:,0], minlength=CELLS)
    reference = read(grid.PRIOR/"100_sham/receipt.json")
    runs, old_events, metadata, commands, contacts = {}, {}, [], [], []
    for method, us in PAIRS:
        for arm in grid.ARMS:
            key = method, us, arm
            label = dict(solver=method, step_us=us, arm=arm)
            row = rows[key]
            tag = row["tag"]
            source = RESEARCH/row["reference"]
            prior = None
            if row["historical_only"]:
                previous, path = grid.historical(us, reference)
                require(source == path, "legacy event path")
            else:
                prior = read(source/"receipt.json")
                with np.load(source/"raw.npz",allow_pickle=False) as f:
                    previous = f["events"]
            validate_events(previous, CELLS, grid.STOP//us, old[key]["spike_sha256"])
            old_events[key] = previous
            err = None
            native = prior
            events = previous
            path = source
            if row["simulate"]:
                path = RUNS/tag
                native = read(path/"receipt.json")
                raw = grid.source.unpack(path/"raw.npz")
                events = raw["events"]
                require(native["exposure_delivery"]["exposure"] == prior["exposure_delivery"]["exposure"]
                        and not native["numerics"]["updates_over_one"]
                        and native["overrides"] == prior["overrides"], "new uncontrolled inputs")
                grid.same_parameters(native,reference)
                rescore.verify_run(native, events, groups, ident, us/1000, 2120.5, 2180, method, 20261219)
                rescore.check_ports(native, raw["stats"], raw["delivered"], raw["arrivals"],
                                    us/1000, 2120.5, 2180, sham=False)
                proj = rescore.verify_projection(native,events,links,us/1000,2120.5,2180,raw["arrivals"])
                err = proj["max_scaled_error"]
                require(err <= 1e-10, "projection error")
                for part, start in (("full",0),("window",2120500//us)):
                    m = native["terminal_projection"][part]["contact_flow"]
                    account = flow.inspect(events,degrees,us,start,grid.STOP//us,groups[LAT],m=m)
                    contacts.append(dict(**label,part=part,start_tick=start,stop_tick=grid.STOP//us,**account))
            elif arm in ACTIVE:
                raw = grid.source.unpack(path/"raw.npz")
            prefix = events[events[:,0] <= 2020000//us]
            require(gid_digest(prefix) == row["pre_sha256"] and
                    np.array_equal(prefix,previous[previous[:,0] <= 2020000//us]), "different prehistory")
            if arm in ACTIVE:
                sham = runs[method,us,"sham"][0]
                t0 = 2020100//us
                require(np.array_equal(events[events[:,0] <= t0],sham[sham[:,0] <= t0]), "pre-response")
                mask = masks[grid.source.ARMS[arm][1]]
                require(np.array_equal(events[~mask[events[:,1]]], sham[~mask[sham[:,1]]]), "unreachable spikes")
                exp = check_drive(native,raw,us,arm,groups,taus)
                commands.append(dict(**label,**exp))
                require(batch["event_identities"][arm] == [exp["physical_sha256"]], "coarse/fine identity")
                if row["simulate"]:
                    actual = dict(complete=True,events=len(events),spike_sha256=gid_digest(events),
                                  prefix=len(prefix),calls=exp["all_calls"],physical_event_sha256=exp["physical_sha256"])
                    require(actual == read(RUNS/(tag+".json")) == batch["results"][tag], "run summary")
            metadata.append(dict(**label,path=str(path.relative_to(RESEARCH)),reused=not row["simulate"],
                         historical_only=row["historical_only"],events=len(events),spike_sha256=gid_digest(events),
                         pre_spikes=len(prefix),pre_sha256=gid_digest(prefix),new_projection_error=err))
            runs[key] = events, native
            print(tag,len(events),"shared" if not row["simulate"] else "new",flush=True)
    return runs, old_events, metadata, commands, contacts


def event_pairs(events, cut, us, ids=None):
    e = events[events[:,0] > cut//us]
    if ids is not None:
        e = e[np.isin(e[:,1],ids)]
    result = set(e[:,0].astype(np.int64)*CELLS+e[:,1])
    require(len(result) == len(e), "duplicate event")
    return result


def compare(runs, previous, scores, account, lat, groups):
    old_ledger = {(r["solver"],int(r["step_us"]),r["arm"],r["window"]):r
                  for r in csv_records("projection")}
    old_lat = {(r["solver"],int(r["step_us"]),r["arm"],r["window"]):r for r in csv_records("lat")}
    old_scores = scores.copy()
    for key, e in previous.items():
        method, us, arm = key
        if arm in ACTIVE and us != 100:
            for w, start in grid.WINDOWS.items():
                old_scores[method,us,arm,w] = score_window(e,CELLS,start//us,grid.STOP//us,us/1000)
    changes, support, paired, lists = [], [], [], {}
    versions = dict(zip(LABELS,(old_scores,scores)))
    for arm in ACTIVE:
        shared = {}
        for clock, values in versions.items():
            for method, us in PAIRS:
                use = groups[LAT]
                for a, w in itertools.product(("sham",arm),grid.WINDOWS):
                    use = use[values[method,us,a,w]["spike_count"][use] >= 3]
                shared[clock,method,us] = use
        all_ids = sorted(set.intersection(*(set(x.tolist()) for x in shared.values())))
        everyone = np.array(all_ids,dtype=int)
        lists[arm] = {"both":all_ids}
        for clock, values in versions.items():
            cross = set.intersection(*(set(shared[clock,m,h].tolist()) for m,h in PAIRS))
            cross = np.array(sorted(cross),dtype=int)
            lists[arm][clock] = dict(across=cross.tolist(),within={})
            for method,us in PAIRS:
                ids = shared[clock,method,us]
                tag = f"{method}_{us:03d}"
                lists[arm][clock]["within"][tag] = ids.tolist()
                support.append(dict(arm=arm,clock=clock,solver=method,step_us=us,
                                    within_n=len(ids),within_sha256=gid_digest(ids),
                                    across_n=len(cross),across_sha256=gid_digest(cross),
                                    both_n=len(everyone),both_sha256=gid_digest(everyone)))
                for w in grid.WINDOWS:
                    key = method,us,arm,w
                    left,right = values[method,us,"sham",w],values[key]
                    row = (lat if clock == "fixed100" else old_lat)[key]
                    out = dict(solver=method,step_us=us,arm=arm,window=w,clock=clock)
                    for scope, keep in (("fixed",ids),("across",cross),("both",everyone)):
                        out[scope+"_n"] = len(keep)
                        if scope != "both":
                            require(len(keep)==int(row[scope+"_n"]),"support count")
                        for metric in grid.KINDS:
                            name = scope+"_"+metric
                            out[name] = grid.avg(left[metric],right[metric],keep)
                            if scope != "both":
                                recorded = row[name]
                                recorded = None if recorded in (None,"") else float(recorded)
                                require(out[name] == recorded,"contrast or membership drift")
                    paired.append(out)
        for method,us in PAIRS:
            for w,cut in grid.WINDOWS.items():
                key = method,us,arm,w
                meta = dict(arm=arm,solver=method,step_us=us,window=w)
                before = previous[method,us,arm]
                after = runs[method,us,arm][0]
                for loc, chosen in (("all",None),("lat",groups[LAT]),("vl",groups["VL_R"])):
                    x, y = [event_pairs(e,cut,us,chosen) for e in (before,after)]
                    meta.update({loc+"_old":len(x),loc+"_fixed":len(y),loc+"_added":len(y-x),
                                 loc+"_removed":len(x-y),loc+"_symmetric":len(x^y),loc+"_diff":len(y)-len(x)})
                for name in ("arrived","generated","pending","start_pending","projecting_spikes"):
                    x, y = int(old_ledger[key][name]),account[key][name]
                    meta.update({name+"_old":x,name+"_fixed":y,name+"_diff":y-x})
                for val, prop in (("lat","source_spikes"),("vl","VL_spikes")):
                    require(meta[val+"_old"] == int(old_ledger[key][prop])
                            and meta[val+"_fixed"] == account[key][prop], "emission totals")
                require(meta["arrived_diff"] == meta["generated_diff"]+meta["start_pending_diff"]
                        -meta["pending_diff"], "contact stock difference")
                if us == 100:
                    require(not meta["all_symmetric"] and not meta["arrived_diff"], "shared controls changed")
                changes.append(meta)
    return changes, support, paired, lists


def tally(values):
    return dict(n_supported=values.count(True),n_undefined=values.count(None),
                stable=False if False in values else None if None in values else True,observed=values)


def main(out):
    sources = (__file__,grid.__file__,grid.source.__file__,grid.flow.__file__,rescore.__file__,flow.__file__,
               Path(__file__).with_name("network_spike_support.py"),BASE/"fixed_route_clock_protocol.md")
    env = context(*sources)
    files = {d.name:rescore.verify_inputs(d,pin) for d,pin in PINS.items()}
    graph = grid.source.graph_check()
    _,groups,links,_,_ = graph
    runs, previous, meta, commands, contacts = load_events(graph)
    scores, account, single = grid.measure(runs,groups,links)
    pairs, entries, lat = grid.differences(scores,account,groups)
    tests, changes = grid.assess(lat)
    differences, supports, comparisons, lists = compare(runs,previous,scores,account,lat,groups)
    patterns = {k:tally([r[k] for r in tests])
                for k in ("direct_pattern","mf_fixed_pattern","mf_across_pattern")}
    common = {(r["clock"],r["solver"],r["step_us"],r["window"]):r["both_isi_cv"]
              for r in comparisons if r["arm"] == "mf"}
    for clock in LABELS:
        name = "mf_both_"+clock
        for r in tests:
            a,b = [common[clock,r["solver"],r["step_us"],w] for w in grid.WINDOWS]
            r[name+"_full"],r[name+"_suffix"] = a,b
            r[name] = None if None in (a,b) else a > 0 and b < 0
        patterns[name] = tally([r[name] for r in tests])
    require(len(meta)==18 and len(single)==828 and len(account)==36 and len(pairs)==552
            and len(tests)==6 and len(entries)==24 and len(changes)==96 and len(contacts)==16
            and len(differences)==len(supports)==24 and len(comparisons)==48
            and len(commands)==12, "coverage")
    for name,rows in (("sources",meta),("calls",commands),("flow",contacts),("populations",single),
                      ("projection",list(account.values())),("paired",pairs),("lat",entries),
                      ("patterns",tests),("grid_changes",changes),("event_changes",differences),
                      ("support",supports),("clock_contrasts",comparisons)):
        write_table(out/(name+".csv"),rows)
    save(out/"lat_gids.json",lists)
    new = [r for r in differences if r["step_us"]!=100 and r["window"]=="full"]
    summary = dict(verification_passed=True,settings=6,historical_euler_sham_controls=2,
             new_checks=8,reused=10,simulations_in_check=0,patterns=patterns,
             both_support={k:len(v["both"]) for k,v in lists.items()},
             checked_native_calls=sum(r["all_calls"] for r in commands),
             new_native_calls=sum(r["all_calls"] for r in commands if r["step_us"]!=100),
             largest_flow_error=max(r["err_receipt"] for r in contacts),
             largest_projection_error=max(r["new_projection_error"] or 0. for r in meta),
             changed_out_of_eight={k:sum(bool(r[k+"_symmetric"]) for r in new) for k in ("all","lat","vl")},
             old_grid_previously_seen=True,numerical_convergence=False,biological_prediction=False)
    require(context(*sources)==env,"changed during check")
    save(out/"receipt.json",dict(env,**summary,source_files=files,pins={d.name:p for d,p in PINS.items()}))
    index(out)
    print(summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    main(fresh(parser.parse_args().output))
