"""Offline, engine-free rescore of all six frozen long-trajectory four-state cases."""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import numpy as np

from scripts.research import network_spike_support as support, network_rescore as audit
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, index, save, hash_file, npz
from scripts.research.network_spike_support import STATES, CONTRASTS, require, write_table

PLAN = RESEARCH / "cycle_10/late_protocol.md"
SEED = 202612271
SOLVERS = ("euler", "exponential_midpoint")
STEPS = (.1, .05, .025)
GRID = [(m, h) for m in SOLVERS for h in STEPS]
PC = "purkinje_to_dn_excitatory_glutamatergic"
PRIMARY = (2000, 5000)
LAT = "Lat_E_L"
SHORT = ((100, 500), (2000, 2400), (4600, 5000))
SECONDS = ((2000, 3000), (3000, 4000), (4000, 5000))
WINDOWS = sorted({*SHORT, PRIMARY, *SECONDS, *((a, a+400) for a in range(100, 4900, 400)),
                  *((100, end) for end in range(1000, 5001, 1000))})
# Cross-window comparisons below include every setting and state within each window.
SCOPES = {"window": None, "early_and_late_equal": SHORT, "late_equal": SHORT[1:], "late_thirds": SECONDS,
          "fixed_start_length": ((2000, 2400), PRIMARY)}


def check_axes(state, r, signatures):
    require(r["condition"]=="D_sham" and r["disease_status"]=="profiled_hypothesis"
            and r["disease_profile"]=="SCA_unspecified" and r["tus_route"]=="sham"
            and r["tus_gain_nS_per_pa"]==0 and r["tus_active_blocks"]==0 and r["waveform_drive"] is None
            and r["exposure_delivery"]["scheduled_peak_sum_nS_per_cell"]==0, "unexpected stimulus")
    ov = r["overrides"]
    require(ov["profile_name"] == state and ov["pathways"] == {PC:1.1 if state[0]=="D" else .9}
            and ov["intrinsic"]=={LAT:{"bias_pA":185 if state[1]=="D" else 190}}, "axes")
    for i, key in enumerate(("effective_synapses_sha256","effective_cells_sha256")):
        sig = r["graph"][key]
        require(sig == signatures.setdefault((key, state[i]), sig), "axis drift")


def read_case(folder, method, h, graph_id, groups, links, signatures, rows, projections, subset):
    status = json.loads((folder / "status.json").read_bytes())
    require(status["complete"] and status["dt_ms"]==h and status["solver"]==method and
            status["seed"]==SEED, "unexpected setting")
    with gzip.open(folder / "exchange.json.gz") as f:
        rec = json.load(f)
    require(rec["analysis_window_ms"]==list(PRIMARY) and rec["metric"]=="firing_rate_hz" and
            rec["input_comparison"]["both_sham"] and not rec["input_comparison"]["treatment_inference"]
            and rec["input_comparison"]["effective_synapses_changed"] and
            not rec["biological_validation"] and not rec["animal_count"], "unregistered exchange")
    raw = {}
    ids = groups[LAT]
    require(np.array_equal(ids, np.arange(1582,1807)), "Lat IDs")
    for s in STATES:
        r = rec["state_receipts"][s]
        check_axes(s, r, signatures)
        meta = dict(seed=SEED, solver=method, dt_ms=h, state=s)
        with np.load(folder/f"{s}.npz", allow_pickle=False) as data:
            events, stats, arrivals = data["events"], data["stats"], data["arrivals"]
            audit.verify_run(r, events, groups, graph_id, h, *PRIMARY, method, SEED)
            audit.check_ports(r, stats, data["delivered"], arrivals, h, *PRIMARY)
            require(rec["terminal_dose"][s]==r["terminal_window"], "stale terminal payload")
            projections.append(dict(**meta, **audit.verify_projection(r, events, links, h, *PRIMARY, arrivals)))
        raw[s] = audit.complete_scores(events, h, *PRIMARY)
        lat = events[(events[:,1]>=ids[0]) & (events[:,1]<=ids[-1])].copy()
        lat[:,1] -= ids[0]
        for a,b in WINDOWS:
            small = support.score_window(lat, len(ids), round(a/h), round(b/h), h)
            if (a,b)==PRIMARY:
                require(all(np.array_equal(v, raw[s][k][ids], equal_nan=True) for k,v in small.items()),
                        "subset mapping mismatch")
            subset[a,b][method,h][s] = small
            rows.append(dict(**meta, start_ms=a, stop_ms=b, **support.support_row(
                small["spike_count"], small["third_tick"], h, np.arange(len(ids))),
                min_spikes=int(small["spike_count"].min()), n_ge11=int((small["spike_count"]>=11).sum()),
                n_ge31=int((small["spike_count"]>=31).sum())))
    check = dict(seed=SEED, solver=method, dt_ms=h, **audit.check_exchange(rec, groups, raw))
    print(method, h, check, flush=True)
    return raw, check


def direction(values):
    if None in values:
        return "not_estimable"
    a, b = min(values), max(values)
    if a == b == 0:
        return "all_zero"
    if a < 0 < b:
        return "sign_reversal"
    return "touches_zero" if a == 0 or b == 0 else "same_sign_only"


def fixed(grid, select, gids, fields, detail, signs, roster_ids=None):
    # For subset arrays index with local ordinal; hash the actual GID to check identity.
    n = len(gids)
    digest = support.gid_digest(gids if roster_ids is None else roster_ids[gids])
    common = dict(**fields, n_common=n, gid_sha256=digest)
    metric = fields["metric"]
    trajectory = {key:[] for key in CONTRASTS}
    for method in SOLVERS:
        last = None
        for h in STEPS:
            if metric == "spike_count" and n:
                raw = tuple(int(grid[method,h][s][metric][gids].sum()) for s in STATES)
            else:
                raw = support.means_for_group(grid[method,h], metric, gids)
            effects = support.contrasts(raw)
            item = dict(**common, solver=method, dt_ms=h, **dict(zip(STATES, raw)), **dict(zip(CONTRASTS, effects)))
            for i, key in enumerate(CONTRASTS):
                trajectory[key].append(effects[i])
                item[key+"_abs_step_change"] = None if not n or last is None else abs(effects[i]-last[i])
            last = effects
            detail.append(item)
    for label, values in trajectory.items():
        signs.append(dict(**common, contrast=label, screen=direction(values),
                          minimum=min(values) if n else None, maximum=max(values) if n else None,
                          fine_grid_solver_gap=abs(values[2]-values[5]) if n else None))


def compare_windows(subset, group):
    rows, screens = [], []
    for scope, times in SCOPES.items():
        for a,b in times or WINDOWS:
            for threshold in (0,3,11,31):
                selected = np.logical_and.reduce([
                    subset[window][setting][s]["spike_count"]>=threshold
                    for window in times or [(a,b)] for setting in GRID for s in STATES])
                chosen = np.flatnonzero(selected)
                metrics = ("firing_rate_hz",) if threshold == 0 else ("isi_cv","cv2")
                for metric in metrics:
                    prefix = dict(seed=SEED, start_ms=a, stop_ms=b, roster=scope, population=LAT,
                                  metric=metric, min_spikes=threshold, n_cells=len(group))
                    fixed(subset[a,b], chosen, prefix, rows, screens, group)
    return rows, screens


def primary_grid(data, groups):
    rows, screens = [], []
    for metric in audit.SPIKES:
        eligible = np.logical_and.reduce([np.isfinite(data[setting][s][metric])
                                          for setting in GRID for s in STATES])
        for pop, ids in groups.items():
            prefix = dict(seed=SEED, start_ms=PRIMARY[0], stop_ms=PRIMARY[1], population=pop,
                          metric=metric, n_cells=len(ids))
            fixed(data, ids[eligible[ids]], prefix, rows, screens)
    return rows, screens


def run(source, expected_digest, out):
    nfiles = audit.verify_inputs(source, expected_digest)
    certificate = json.loads((source/"receipt.json").read_text())
    require(certificate["code_unchanged"] and certificate["all_computed"] and
            not certificate["biological_validation"] and not certificate["animal_count"] and
            certificate["source_sha256"][PLAN.relative_to(ROOT).as_posix()] == hash_file(PLAN), "input status")
    graph_id, groups, links, _, _ = audit.read_graph()
    support_rows, projections, checks, data, signatures = [], [], [], {}, {}
    subset = {w:{k:{} for k in GRID} for w in WINDOWS}
    for method,h in GRID:
        folder = source / f"{method}_{round(h*10000)}"
        case, result = read_case(folder, method, h, graph_id, groups, links, signatures,
                                 support_rows, projections, subset)
        data[method,h] = case
        checks.append(result)
    require(len(set(signatures.values()))==4, "axes are not distinct")
    detail, screen = primary_grid(data, groups)
    late, sensitivity = compare_windows(subset, groups[LAT])
    for r in late:
        if r["roster"]=="window" and (r["start_ms"],r["stop_ms"])==PRIMARY and r["min_spikes"] in (0,3):
            match, = (item for item in detail if all(item[k]==r[k] for k in ("population","metric","solver","dt_ms")))
            require(all(v==r[k] for k,v in match.items()), "primary readout differs with local indexing")
    npz(out/"lat_counts.npz", windows_ms=np.array(WINDOWS), gids=groups[LAT],
        methods=np.array([m for m,h in GRID]), dt_ms=np.array([h for m,h in GRID]),
        states=np.array(STATES), **{key:np.array([[[subset[w][g][s][key] for s in STATES]
                                    for g in GRID] for w in WINDOWS])
                                    for key in ("spike_count","isi_cv","cv2","third_tick")})
    for name, rows in [("support",support_rows), ("projection",projections), ("fixed",detail),
                       ("signs",screen), ("lat_windows",late), ("lat_sensitivity",sensitivity)]:
        write_table(out/f"{name}.csv", rows)
    save(out/"receipt.json", dict(context(__file__, audit.__file__, support.__file__, PLAN, source/"sha256.json"),
         source_digest=expected_digest, source_files=nfiles, archived_graph_sha256=audit.ARCHIVE_DIGEST,
         source_commit=certificate["git_base"], seed=SEED, topology=graph_id, simulations_executed=0,
         trajectories=len(projections), primary_ms=PRIMARY, windows_ms=WINDOWS, per_grid=checks,
         checks=sum(r["checks"] for r in checks),
         maximum_scaled_error=max(r["max_scaled_error"] for r in checks),
         maximum_projection_error=max(r["max_scaled_error"] for r in projections),
         arithmetic_checks=True, independent_engineering_rescore=True,
         threshold_eligibility="all four states, all steps, both methods, all selected windows",
         numerical_convergence_certified=False, physiological_prediction_certified=False,
         actual_animal_recordings=0, reserved_animal_outcomes_opened=0))
    index(out)
    for r in sensitivity:
        if (r["roster"]=="window" and r["min_spikes"]==3 and r["metric"]=="isi_cv" and
                (r["start_ms"],r["stop_ms"]) in (*SHORT,PRIMARY)):
            print(r["start_ms"],r["stop_ms"],r["n_common"],r["contrast"],r["screen"],r["minimum"],r["maximum"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    run(args.source, args.sha256, fresh(args.output))
