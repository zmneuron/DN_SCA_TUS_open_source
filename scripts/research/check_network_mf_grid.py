"""Rescore the locked four relay states from events, with no calls to the neural backend."""
from __future__ import annotations

import argparse
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path

import numpy as np

from scripts.research import network_path_activity as pathaudit, network_rescore as archive
from scripts.research import network_spike_support as support
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, index, npz, save
from scripts.research.network_spike_support import gid_digest, require, write_table

U = RESEARCH/"cycle_13"
OLD = RESEARCH/"cycle_12/mf_01"
NEW = U/"mf_grid_01"
PINS = {OLD:"86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5",
        NEW:"d54f2819f534fbe51a22e4aba932c5f159651c9b5e511438c3a569212aeba9b1"}
CONTRASTS = {"E":("1110","1010"), "I":("1101","1001")}
STATES = sum(CONTRASTS.values(), ())
SOLVERS = ("euler", "exponential_midpoint")
LEVELS = (1000, 500, 250)
SETTINGS = [(20261219, *s) for s in product(SOLVERS, LEVELS)]
SETTINGS.extend([(20261220, "euler", 1000), (20261221, "euler", 1000)])


def load(p):
    return json.loads(p.read_bytes())


@lru_cache(maxsize=3)
def clocks(code):
    block, expanded = sha256(), sha256()
    for k in range(4000):
        phase = 2*np.pi*((k%200)/200+np.arange(4)/4)
        wave = .5+.45*np.sin(phase[:,None]+np.arange(4))
        v = np.r_[phase, wave.ravel(), .5+.4*np.cos(phase), .5*np.sin(phase), .85]
        block.update(v.astype("<f8").tobytes())
        expanded.update(v.astype("<f8").tobytes()*(5000//code))
    return block.hexdigest(), expanded.hexdigest()


def initial(seed, groups, params):
    """Rebuild the float table in a single stream, preserving unused draws for phase encoders."""
    rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(1)[0])
    spread = params["bias_relative_spread"]
    rows = []
    for name in sorted(set(groups)-{"total"}, key=lambda k:groups[k][0]):
        count, c, gl, el, th, reset, ref, bias, te, ti, tm, gain = params["populations"][name]
        require(count == len(groups[name]), "parameter order")
        width = 3 if name in ("Ia", "Skin") else 2
        draws = rng.random((count, width))
        lo = min(el, reset)
        init = lo+(th-lo)*draws[:, 1]
        values = bias*(1.+(-spread+2.*spread*draws[:, 0]))
        if name == "MN":
            values = bias+(3.5-np.arange(count)%8)*params["mn_rheobase_spread_pA"]/3.5
        if width == 3:
            params_io = params["afferent_encoder"][name]
            values.fill(params_io["baseline_Hz"])
            gain, init = params_io["slope_Hz_per_normalized_unit"], draws[:, 2]
        content = np.tile([c,gl,el,th,reset,ref,0.,te,ti,tm,0.,gain,params["phase_offset_rad"]], (count,1))
        content[:,6], content[:,10] = values, init
        rows.append(content)
    return sha256(np.vstack(rows).astype("<f8").tobytes()).hexdigest()


def command_record(r, settings, state, paths, initial_digest):
    seed, solver, code = settings
    h = code/10000
    expected = {paths[i]["name"]:0. for k, ids in enumerate(((0,), (43,), (45,), (48,49)))
                if state[k]=="0" for i in ids}
    require(r["overrides"] == {"source":"named_hypothesis", "profile_name":"mf_switches_"+state,
            "pathways":expected, "intrinsic":{}}, "different intervention")
    require((r["seed"], r["numerics"]["membrane_solver"], r["dt_ms"], r["exchange_ms"],
            r["duration_ms"], r["terminal_window_ms"], r["tus_route"], r["condition"]) ==
            (seed, solver, h, .5, 2000, [1000,2000], "sham", "D_sham"), "condition")
    timing = r["command_clock"]
    require((r["external_input_sha256"], timing["expanded_sha256"]) == clocks(code)
            and timing["sampling"] == "exchange_hold" and timing["provider_calls"] == 4000
            and not timing["generated_feedback"] and timing["ticks"] == round(2000/h)
            and timing["held_steps"] == round(.5/h), "driving command")
    require(r["disease_profile"] == "SCA_unspecified" and r["disease_status"] == "profiled_hypothesis"
            and not r["tus_active_blocks"] and r["waveform_drive"] is None
            and r["graph"]["effective_cells_sha256"] == initial_digest
            and r["graph"]["native_initial_state_verified"] and r["terminal_projection"]["checked_from_spikes"]
            and r["numerics"]["updates_over_one"] == 0 and 0 < r["numerics"]["max_hG_over_C"] <= 1,
            "initial state, default scope or numerical guard")


def port_check(events, groups, edges, paths, r, arr, base):
    """Reconstruct every PC afferent. Spikes at (0, stop], consumption at [start, stop)."""
    h = r["dt_ms"]
    start, stop = round(1000/h), round(2000/h)
    po = r["port_observation"]["source_split"]
    require((po["start_tick"], po["stop_tick"]) == (start,stop)
            and not po["injected_positive_calls"] and not arr[1].any(), "source window or extra input")
    pc = groups["PC_L"]
    target = arr[0, pc]
    tally = np.zeros_like(target)
    rows = []
    times = events[events[:,1].argsort(kind="stable"), 0]
    trains = np.split(times, np.cumsum(np.bincount(events[:,1], minlength=2576))[:-1])
    pids = [p["path_id"] for p in paths if p["target"] == "PC_L"]
    require(pids == [0,6,45,48,49], "unreviewed PC afferent")
    for pid in pids:
        p = paths[pid]
        pre, post = edges[edges[:,2]==pid, :2].T
        ids = groups[p["source"]]
        lag = round(p["delay_ms"]/h)
        receiver = {"EX":0, "IN":1}[p["receptor"]]
        source = np.zeros((2576,2))
        if p["tau_rec_ms"]:
            for gid in ids:
                spikes = trains[gid]
                gains = pathaudit.release_train(spikes, p, h)
                arrived = spikes+lag
                pulses = gains[(arrived >= start) & (arrived < stop) & (gains > 0)]
                source[gid] = len(pulses), math.fsum(pulses)
        elif p["peak_nS"]:
            tick, gid = events.T
            counts = np.bincount(gid[(tick+lag >= start)&(tick+lag < stop)], minlength=2576)
            source[ids] = counts[ids,None]*np.array([1., p["peak_nS"]])
        require(np.isin(pre,ids).all() and np.isin(post,pc).all(), "incorrect afferent edges")
        np.add.at(tally[:,receiver], post-pc[0], source[pre])
        rows.append(dict(**base, path=pid, source=p["source"], receptor=p["receptor"],
                         effective_peak_nS=p["peak_nS"], contacts=int(source[pre,0].sum()),
                         sum_peaks_nS=math.fsum(source[pre,1])))
    drift = np.abs(tally[...,1]-target[...,1])/np.maximum(1., np.abs(target[...,1]))
    require(np.array_equal(tally[...,0],target[...,0]) and np.array_equal(tally>0,target>0)
            and drift.max() <= 1e-10, "PC arrivals or peak sums")
    return rows, float(drift.max())


def batches(out):
    checked = {str(path.relative_to(RESEARCH)):archive.verify_inputs(path, pin)
               for path, pin in PINS.items()}
    design, receipt = (load(NEW/name) for name in ("design.json", "receipt.json"))
    require(receipt["new_success"] == 28 and receipt["unchanged"] and design["prior_digest"] == PINS[OLD],
            "incomplete batch")
    graph, groups, _, edges, paths = archive.read_graph()
    del groups["total"]
    params = pathaudit.parameters()
    initial_bytes = {seed:initial(seed, groups, params) for seed, _, _ in set(SETTINGS)}
    pending = {r["key"]:r for r in design["rows"]}
    require(len(pending) == 32 and len(design["rows"]) == 32, "unique assignments")
    runs, packets, contacts, all_cells, effects, signatures = [], {}, [], [], [], []
    for settings in SETTINGS:
        seed, solver, code = settings
        history = settings == SETTINGS[0]
        step = code/10000
        base = dict(seed=seed, solver=solver, dt_ms=step, historical=history)
        control = {}
        for state in STATES:
            key = f"{seed}_{solver}_{code}_{state}"
            item = pending.pop(key)
            previous = OLD/("driven_"+state)
            expected = str(previous.relative_to(RESEARCH)) if history else None
            require(item["prior"] == expected and (item["seed"],item["solver"],item["dt_ms"],item["bits"]) ==
                    (seed,solver,step,state), "mislabeled reference")
            folder = previous if history else NEW/key
            status, r = (load(folder/name) for name in ("status.json", "record.json"))
            require(status["complete"] and item["paths"] == r["overrides"]["pathways"], "missing or failed run")
            command_record(r, settings, state, paths, initial_bytes[seed])
            effective = pathaudit.checked_paths(paths, r)
            with np.load(folder/"ports.npz", allow_pickle=False) as z:
                events, arr = z["events"], z["arrivals"]
                po = r["port_observation"]
                for name in ("arrivals", "delivered", "stats"):
                    src = po if name == "stats" else po["source_split"]
                    data = z[name]
                    require(sha256(data.tobytes()).hexdigest() == src[name+"_sha256"] and
                            np.isfinite(data).all() and np.min(data) >= 0, "array bytes or non-finite values")
            stop = pathaudit.verify_events(r, events, graph, groups)
            heading = dict(**base, state=state)
            pc_rows, diff = port_check(events, groups, edges, effective, r, arr, heading)
            contacts.extend(pc_rows)
            runs.append(dict(**heading, spikes=len(events), graph_contacts=int(arr[0,:,:,0].sum()),
                peak_hG_C=r["numerics"]["max_hG_over_C"], scaled_pc_error=diff,
                initial_sha256=initial_bytes[seed], spikes_sha256=gid_digest(events),
                synapses_sha256=r["graph"]["effective_synapses_sha256"],
                expanded_input_sha256=r["command_clock"]["expanded_sha256"]))
            for group in ("MF_L","Golgi_L","Ia","Skin","Granule_L","Basket_L","Stellate_L"):
                ids = groups[group]
                train = events[(events[:,1] >= ids[0]) & (events[:,1] <= ids[-1])]
                token = gid_digest(train)
                driver = group in ("MF_L","Golgi_L","Ia","Skin")
                tag = group, None if driver else state[1]
                require(control.setdefault(tag,token)==token, "control spikes changed")
                signatures.append(dict(**heading, population=group, n=len(train), sha256=token))
            for second in (0, 1):
                start = second*(stop//2)
                packet = support.score_window(events, 2576, start, start+stop//2, step)
                packets[second,state] = packet
                for group, ids in groups.items():
                    stats = support.support_row(packet["spike_count"], packet["third_tick"], step, ids)
                    eligible = ids[packet["spike_count"][ids] >= 3]
                    all_cells.append(dict(**heading, start_ms=second*1000, population=group,
                        **stats, mean_Hz=stats["spikes"]/len(ids), eligible_sha256=gid_digest(eligible),
                        **{k:average(packet[k],eligible) for k in ("isi_cv","cv2")}))
        for second in (0,1):
            counts = np.stack([packets[second,state]["spike_count"] for state in STATES])
            mask = counts >= 3
            npz(out/f"{seed}_{solver}_{code}_{second}.npz", states=np.array(STATES), counts=counts,
                isi_cv=np.stack([packets[second,state]["isi_cv"] for state in STATES]),
                cv2=np.stack([packets[second,state]["cv2"] for state in STATES]))
            for group, ids in groups.items():
                quad = ids[mask[:,ids].all(axis=0)]
                deltas = []
                metrics = {}
                for i,(label,(on,off)) in enumerate(CONTRASTS.items()):
                    on_count, off_count = counts[2*i:2*i+2,ids].sum(axis=1)
                    common = ids[mask[2*i:2*i+2,ids].all(axis=0)]
                    delta = int(on_count)-int(off_count)
                    deltas.append(delta)
                    metrics.update({label+"_n":len(common), label+"_sha256":gid_digest(common)})
                    first, last = packets[second,on], packets[second,off]
                    for k in ("isi_cv","cv2"):
                        for selection, chosen in (("pair",common),("four",quad)):
                            gap = average(first[k]-last[k], chosen)
                            metrics[f"{label}_{selection}_{k}"] = gap
                e, i = deltas
                effects.append(dict(**base, start_ms=1000*second, population=group, n=len(ids),
                    E_spikes=e, I_spikes=i, E_minus_I_spikes=e-i, E_Hz=e/len(ids), I_Hz=i/len(ids),
                    E_minus_I_Hz=(e-i)/len(ids), four_n=len(quad), four_sha256=gid_digest(quad), **metrics))
    require(not pending and len(runs)==32 and len(all_cells)==32*22*2 and len(effects)==8*22*2,
            "case coverage")
    write_table(out/"runs.csv", runs)
    write_table(out/"controls.csv", signatures)
    write_table(out/"afferents.csv", contacts)
    write_table(out/"population_windows.csv", all_cells)
    write_table(out/"effects.csv", effects)
    return checked, runs, effects


def average(values, gids):
    if not len(gids):
        return None
    require(np.isfinite(values[gids]).all(), "invalid complete-interval support")
    return math.fsum(values[gids])/len(gids)


def grid(rows):
    data = {(r["solver"],round(r["dt_ms"]*10000)):r for r in rows if r["seed"]==20261219}
    for k in ("E_spikes","I_spikes","E_minus_I_spikes"):
        for solver in SOLVERS:
            x,y,z = [data[solver,code][k] for code in LEVELS]
            yield dict(metric=k, comparison=solver, coarse=x, medium=y, fine=z,
                       first_change=abs(y-x), second_change=abs(z-y),
                       change_strictly_smaller=abs(z-y) < abs(y-x),
                       different_version_at_coarse=solver=="euler")
        a,b = SOLVERS
        x,y,z = [data[a,code][k]-data[b,code][k] for code in LEVELS]
        yield dict(metric=k, comparison="Euler_minus_midpoint", coarse=x, medium=y, fine=z,
                   first_change=abs(y-x), second_change=abs(z-y), change_strictly_smaller=abs(z-y)<abs(y-x),
                   different_version_at_coarse=True)


def directions(rows):
    require(len(rows)>0, "empty settings")
    return dict(n=len(rows), E_positive=sum(r["E_spikes"]>0 for r in rows),
                I_negative=sum(r["I_spikes"]<0 for r in rows),
                E_above_I=sum(r["E_minus_I_spikes"]>0 for r in rows))


def run(folder):
    checked, runs, effects = batches(folder)
    selected = [r for r in effects if r["population"]=="PC_L" and r["start_ms"]==1000]
    new = [r for r in selected if not r["historical"]]
    require(len(selected)==8 and len(new)==7 and [selected[0][k] for k in ("E_spikes","I_spikes")] ==
            [526,-154], "exploratory case differs")
    write_table(folder/"pc_primary.csv", selected)
    write_table(folder/"grid.csv", list(grid(selected)))
    diagnostics = dict(inputs=checked, input_pins={str(k.relative_to(RESEARCH)):v for k,v in PINS.items()},
        all_settings=directions(selected), new_only=directions(new), simulations_executed=0, old_trajectory_count=4,
        new_trajectory_count=28, pc_receiver_windows=len(runs)*360, pc_paths_per_case=5,
        total_spikes=sum(r["spikes"] for r in runs), max_scaled_pc_error=max(r["scaled_pc_error"] for r in runs),
        hG_C_max=max(r["peak_hG_C"] for r in runs), version_and_step_confounded_for_historical_case=True,
        cross_grid_convergence_verified=False, recalculation_scope="spikes, contacts and peak sums only",
        voltage_and_conductance_area_recalculated=False, full_seed_cross=False, primary_window_ms=[1000,2000])
    save(folder/"receipt.json", dict(context(__file__, U/"mf_grid_protocol.md", archive.__file__,
        pathaudit.__file__, support.__file__, archive.ARCHIVE, OLD/"sha256.json", NEW/"sha256.json"), **diagnostics))
    index(folder)
    for r in selected:
        print(*(r[k] for k in ("seed", "solver", "dt_ms", "historical", "E_spikes","I_spikes","E_minus_I_spikes")))
    print(diagnostics)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    run(fresh(p.parse_args().output))
